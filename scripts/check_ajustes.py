#!/usr/bin/env python3
"""Correcciones y devoluciones en PostgreSQL aislado; fixtures ficticias y carreras reales."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import logging
import os
import sys
from threading import Barrier
import unittest
import uuid
from unittest.mock import patch
from test_db_guard import test_configuration, verify_destination
from ciclo_test_helpers import finish,finish_payload,cancel


def main():
    test_configuration()
    os.environ['DJANGO_SETTINGS_MODULE']='config.settings_test'
    import django
    django.setup()
    from django.contrib.auth.models import User, Group, Permission
    from django.db import connection, connections, transaction, IntegrityError
    from django.db.models import Sum
    from django.test import override_settings
    from django.utils import timezone
    from rest_framework.test import APIClient
    from psycopg import sql
    from taller.models import (Clientes,Vehiculos,Ordenestrabajo,Categoriasrefacciones,Refacciones,
        Servicios,Detalleorden,Refaccionesorden,Detallecompra,Proveedores,Compras,Diagnosticos,
        Presupuestos,PartidasPresupuesto,DecisionesPresupuesto,EventosPresupuesto,AplicacionesRefaccion,EjecucionesOrden,Pagos,AjustesEjecucion,AjustesCargo,MovimientosInventarioAjuste)
    from taller.presupuesto_service import lock_budgets
    from taller.ejecucion_service import lock_execution
    from taller.models import Mecanicos
    logging.disable(logging.CRITICAL)

    def signature(tables):
        verify_destination(connection)
        result={}
        for table in tables:
            with connection.cursor() as c:
                c.execute(sql.SQL("SELECT count(*),md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text)::text,'[]')) FROM {} t").format(sql.Identifier(table)))
                result[table]=c.fetchone()
        return result

    untouched=['ordenestrabajo','detalleorden','refaccionesorden','detallecompra','pagos','ubicacionesvehiculo','movimientosvehiculo']
    all_tables=untouched+['clientes','vehiculos','refacciones','servicios','categoriasrefacciones','proveedores','compras',
        'diagnosticos','presupuestos','partidaspresupuesto','decisionespresupuesto','eventospresupuesto',
        'ajustesejecucion','ajustescargo','movimientosinventarioajuste','ejecucionesorden','aplicacionesrefaccion','auth_user','auth_user_groups','auth_user_user_permissions','django_session','recepciones','fotosrecepcion']

    def fixtures():
        verify_destination(connection)
        nonce=uuid.uuid4().hex[:9]
        actor=User.objects.create_user(username='pres_fict_'+nonce,password=None)
        actor.groups.add(Group.objects.get(name='Recepción'))
        customer=Clientes.objects.create(nombre='Cliente Ficticio Presupuesto',telefono='5550000000')
        car=Vehiculos.objects.create(id_cliente=customer,placas='P'+nonce,marca='Marca Ficticia',modelo='Modelo Demo',anio=2020)
        mechanic=Mecanicos.objects.create(nombre='Mecánico Ficticio Regresión',telefono='5550000001',especialidad='Pruebas')
        orders=[Ordenestrabajo.objects.create(id_vehiculo=car,id_mecanico=mechanic,fecha=timezone.localdate(),estado='Pendiente',motivo='Prueba ficticia') for _ in range(2)]
        category=Categoriasrefacciones.objects.create(nombre='Presupuesto Ficticio '+nonce)
        part=Refacciones.objects.create(id_categoria=category,nombre='Refacción Ficticia',codigo='P-'+nonce,precio_venta='10.00',stock_minimo=0,clasificacion='universal')
        service=Servicios.objects.create(descripcion='Servicio Ficticio',costo_base='25.00')
        provider=Proveedores.objects.create(nombre='Proveedor Ficticio',telefono='5550000000',rfc='P'+nonce.upper())
        purchase=Compras.objects.create(id_proveedor=provider,fecha=timezone.localdate(),referencia='Ficticia '+nonce)
        entry=Detallecompra.objects.create(id_compra=purchase,id_refaccion=part,cantidad=10,costo_unitario='1.00')
        Detalleorden.objects.create(id_orden=orders[0],id_servicio=service,cantidad=2,precio_unitario='5.00')
        Refaccionesorden.objects.create(id_orden=orders[0],id_refaccion=part,cantidad=1,precio_unitario='7.00')
        return actor,customer,car,orders,category,part,service,provider,purchase,entry

    def auth_budget(client,order,part,service=None,**extra):
        lines=[{'tipo':'refaccion','id_refaccion':part.pk,'cantidad':3,'precio_unitario':'20.00','descripcion':'Pieza autorizada ficticia',**extra}]
        if service:lines.append({'tipo':'servicio','id_servicio':service.pk,'cantidad':3,'precio_unitario':'30.00','descripcion':'Servicio autorizado ficticio'})
        result=client.post('/api/presupuestos/',{'id_orden':order.pk,'partidas':lines},format='json')
        assert result.status_code==201
        budget=result.json()
        result=client.post(f"/api/presupuestos/{budget['id_presupuesto']}/emitir/",{'revision':budget['revision']},format='json');assert result.status_code==200;budget=result.json()
        result=client.post(f"/api/presupuestos/{budget['id_presupuesto']}/decision/",{'revision':budget['revision'],'decision':'Autorizado','persona':'Persona Ficticia','medio':'telefono'},format='json');assert result.status_code==200
        return result.json()

    def perform(client,order,line,quantity=3):
        result=client.post('/api/ejecuciones/',{'id_orden':order.pk,'id_partida':line['id_partida'],'cantidad':quantity,'clave_operacion':str(uuid.uuid4())},format='json')
        assert result.status_code==201
        return result.json()['ejecucion']

    class AdjustmentTests(unittest.TestCase):
        def setUp(self):
            verify_destination(connection)
            self.atomic=transaction.atomic();self.atomic.__enter__();self.addCleanup(self.rollback)
            (self.actor,self.customer,self.car,self.orders,self.category,self.part,self.service,self.provider,self.purchase,self.entry)=fixtures()
            self.client=APIClient(HTTP_HOST='localhost');self.client.force_authenticate(user=self.actor)
            self.budget=auth_budget(self.client,self.orders[0],self.part,self.service)
            self.part_execution=perform(self.client,self.orders[0],self.budget['partidas'][0])
            self.service_execution=perform(self.client,self.orders[0],self.budget['partidas'][1])

        def rollback(self):
            transaction.set_rollback(True);self.atomic.__exit__(None,None,None)

        def req(self,method,url,data=None):
            verify_destination(connection)
            return getattr(self.client,method)(url,data,format='json')

        def payload(self,execution=None,**extra):
            return {'id_orden':self.orders[0].pk,'id_ejecucion':(execution or self.part_execution)['id_ejecucion'],
                'clave_operacion':str(uuid.uuid4()),'tipo':'devolucion_fisica','cantidad':1,'motivo':'Motivo ficticio','condicion':'apta',**extra}

        def adjust(self,execution=None,**extra):return self.req('post','/api/ajustes-ejecucion/',self.payload(execution,**extra))

        def summary(self):return self.req('get',f'/api/ordenestrabajo/{self.orders[0].pk}/resumen/').json()
        def stock(self):return next(r for r in self.req('get','/api/refacciones/inventario/').json() if r['id_refaccion']==self.part.pk)
        def state(self):return self.req('get',f'/api/ejecuciones/?id_orden={self.orders[0].pk}').json()

        def test_servicio_parcial_total_preserva_ejecucion_y_cargo_no_mueve_stock(self):
            original=signature(['ejecucionesorden','detalleorden','refaccionesorden','pagos','detallecompra'])
            stock=self.stock()['disponible']
            for quantity in [1,2]:
                response=self.adjust(self.service_execution,tipo='correccion_servicio',condicion='',cantidad=quantity)
                self.assertEqual(response.status_code,201)
                self.assertEqual(response.json()['ajuste']['importe'],f'{quantity*30}.00')
                self.assertIsNone(response.json()['ajuste']['movimiento_inventario'])
            self.assertEqual(self.summary()['total_orden'],'77.00')
            self.assertEqual(self.stock()['disponible'],stock)
            self.assertEqual(signature(['ejecucionesorden','detalleorden','refaccionesorden','pagos','detallecompra']),original)
            self.assertEqual(self.adjust(self.service_execution,tipo='correccion_servicio',condicion='').status_code,409)
            cargo=self.req('get',f"/api/detalleorden/{self.service_execution['id_cargo']}/").json()
            self.assertEqual((cargo['cantidad'],cargo['cantidad_revertida'],cargo['cantidad_neta']),(3,3,0))
            self.assertEqual((cargo['subtotal'],cargo['importe_ajustado'],cargo['subtotal_neto']),('90.00','90.00','0.00'))

        def test_pieza_no_usada_exige_confirmacion_y_reintegra_cargo_y_consumo(self):
            data={'tipo':'correccion_pieza','condicion':''}
            self.assertEqual(self.adjust(**data).status_code,400)
            response=self.adjust(**data,confirmar_no_utilizada=True,cantidad=2)
            self.assertEqual(response.status_code,201);a=response.json()['ajuste']
            self.assertEqual((a['importe'],a['precio_unitario']),('40.00','20.00'))
            self.assertEqual(a['movimiento_inventario']['tipo'],'correccion_consumo')
            self.assertEqual(a['movimiento_inventario']['cantidad_disponible'],2)
            self.assertEqual(self.stock()['disponible'],8);self.assertEqual(self.summary()['total_orden'],'127.00')

        def test_devolucion_apta_aumenta_disponibilidad_una_vez_y_resta_cargo(self):
            response=self.adjust();self.assertEqual(response.status_code,201)
            self.assertEqual(response.json()['ajuste']['movimiento_inventario']['tipo'],'devolucion_fisica')
            row=self.stock();self.assertEqual((row['entradas_compras'],row['unidades_asignadas'],row['unidades_reintegradas'],row['disponible']),(10,4,1,7))
            self.assertEqual(self.summary()['total_orden'],'147.00')
            self.assertEqual(self.req('get',f'/api/refacciones/para-orden/?id_orden={self.orders[0].pk}').json()['refacciones'][-1]['compatibilidad']['estado'] in ['compatible','por_verificar','incompatible'],True)
            from taller.presupuesto_service import availability
            self.assertEqual(availability([self.part.pk])[self.part.pk],7)

        def test_devolucion_danada_y_no_reutilizable_no_aumentan_disponibilidad(self):
            for condition in ['danada','no_reutilizable']:
                result=self.adjust(condicion=condition);self.assertEqual(result.status_code,201)
                movement=result.json()['ajuste']['movimiento_inventario']
                self.assertEqual((movement['cantidad'],movement['cantidad_disponible'],movement['destino']),(1,0,'no_reutilizable'))
            row=self.stock();self.assertEqual((row['disponible'],row['unidades_reintegradas'],row['unidades_no_reutilizables']),(6,0,2))
            self.assertEqual(self.summary()['total_orden'],'127.00')

        def test_limite_compartido_entre_correcciones_y_devoluciones_sin_reabrir_autorizacion(self):
            self.assertEqual(self.adjust(tipo='correccion_pieza',condicion='',confirmar_no_utilizada=True).status_code,201)
            self.assertEqual(self.adjust().status_code,201)
            self.assertEqual(self.adjust(condicion='danada').status_code,201)
            self.assertEqual(self.adjust().status_code,409)
            self.assertEqual(self.adjust(tipo='correccion_pieza',condicion='',confirmar_no_utilizada=True).status_code,409)
            data=self.state();line=next(p for p in data['versiones'][0]['partidas'] if p['tipo']=='refaccion')
            self.assertEqual((line['ejecutada'],line['revertida'],line['ejecutada_neta'],line['pendiente']),(3,3,0,0))
            new={'id_orden':self.orders[0].pk,'id_partida':line['id_partida'],'cantidad':1,'clave_operacion':str(uuid.uuid4())}
            self.assertEqual(self.req('post','/api/ejecuciones/',new).status_code,409)
            self.assertEqual(self.stock()['disponible'],8)
            self.assertEqual(self.req('patch',f'/api/ordenestrabajo/{self.orders[0].pk}/',{'estado':'Cancelada'}).status_code,400)

        def test_pendiente_autorizado_se_calcula_con_ejecutada_historica(self):
            b=auth_budget(self.client,self.orders[1],self.part,self.service)
            e=perform(self.client,self.orders[1],b['partidas'][1],quantity=1)
            result=self.adjust(e,id_orden=self.orders[1].pk,tipo='correccion_servicio',condicion='');self.assertEqual(result.status_code,201)
            state=self.req('get',f'/api/ejecuciones/?id_orden={self.orders[1].pk}').json()
            line=next(p for p in state['versiones'][0]['partidas'] if p['tipo']=='servicio')
            self.assertEqual((line['ejecutada'],line['revertida'],line['ejecutada_neta'],line['pendiente']),(1,1,0,2))

        def test_saldo_a_favor_pendiente_sin_editar_pagos_o_crear_reembolso(self):
            Pagos.objects.create(id_orden=self.orders[0],fecha=timezone.localdate(),monto='167.00',metodo='Efectivo')
            payments=signature(['pagos'])
            self.assertEqual(self.adjust(self.service_execution,tipo='correccion_servicio',condicion='').status_code,201)
            summary=self.summary()
            self.assertEqual((summary['total_bruto'],summary['total_ajustes'],summary['total_orden']),('167.00','30.00','137.00'))
            self.assertEqual((summary['pagos_recibidos'],summary['saldo_pendiente'],summary['saldo_a_favor']),('167.00','0.00','30.00'))
            self.assertTrue(summary['saldo_favor_pendiente_resolver']);self.assertEqual(signature(['pagos']),payments)

        def test_reintento_tras_terminar_devuelve_mismo_ajuste_sin_doble_efecto(self):
            payload=self.payload();first=self.req('post','/api/ajustes-ejecucion/',payload);self.assertEqual(first.status_code,201)
            self.assertEqual(finish(self.client,self.orders[0].pk).status_code,201)
            repeat=self.req('post','/api/ajustes-ejecucion/',payload);self.assertEqual(repeat.status_code,200)
            self.assertEqual(repeat.json()['ajuste'],first.json()['ajuste']);self.assertTrue(repeat.json()['repetida'])
            self.assertEqual(self.adjust().status_code,409)
            self.assertEqual(AjustesCargo.objects.filter(id_orden__in=self.orders).count(),1);self.assertEqual(MovimientosInventarioAjuste.objects.filter(ajuste__id_orden__in=self.orders).count(),1)
            replay={'id_orden':self.orders[0].pk,'id_partida':self.part_execution['id_partida'],'cantidad':3,'clave_operacion':self.part_execution['clave_operacion']}
            execution=self.req('post','/api/ejecuciones/',replay)
            self.assertEqual(execution.status_code,200);self.assertEqual(execution.json()['ejecucion'],self.part_execution)

        def test_clave_no_reutilizable_entre_cuerpos_usuarios_o_tipos_operacion(self):
            payload=self.payload();self.assertEqual(self.req('post','/api/ajustes-ejecucion/',payload).status_code,201)
            self.assertEqual(self.req('post','/api/ajustes-ejecucion/',{**payload,'motivo':'Otro motivo'}).status_code,409)
            other=User.objects.create_user(username='otro_ajuste_'+str(self.actor.pk),password=None);other.groups.add(Group.objects.get(name='Recepción'))
            self.client.force_authenticate(user=other);self.assertEqual(self.req('post','/api/ajustes-ejecucion/',payload).status_code,409)
            self.client.force_authenticate(user=self.actor)
            self.assertEqual(self.adjust(clave_operacion=self.part_execution['clave_operacion']).status_code,409)
            self.assertEqual(self.req('post','/api/ejecuciones/',{'id_orden':self.orders[0].pk,'id_partida':self.part_execution['id_partida'],'cantidad':1,'clave_operacion':payload['clave_operacion']}).status_code,409)

        def test_campos_condiciones_confirmaciones_y_tipos_invalidos_sin_registros(self):
            for extra in [{'cantidad':0},{'cantidad':-1},{'cantidad':1.5},{'cantidad':4},{'motivo':' '},{'motivo':'x'*1001},
                {'condicion':''},{'condicion':'otra'},{'tipo':'correccion_pieza','condicion':'apta','confirmar_no_utilizada':True},
                {'confirmar_no_utilizada':True},{'precio_unitario':'0.01'},{'usuario':0},{'cantidad_disponible':99},
                {'clave_operacion':str(uuid.uuid1())}]:
                result=self.adjust(**extra);self.assertIn(result.status_code,[400,409])
            self.assertEqual(AjustesEjecucion.objects.filter(id_orden__in=self.orders).count(),0)
            self.assertEqual(self.adjust(self.service_execution).status_code,400)
            self.assertEqual(self.adjust(tipo='correccion_servicio',condicion='').status_code,400)

        def test_orden_ajena_cancelada_y_historico_sin_vinculo(self):
            self.assertEqual(self.adjust(id_orden=self.orders[1].pk).status_code,400)
            self.assertEqual(cancel(self.client,self.orders[1].pk).status_code,201)
            self.assertEqual(self.adjust(id_orden=self.orders[1].pk).status_code,409)
            self.assertEqual(self.adjust(id_ejecucion=2147483647).status_code,404)
            self.assertEqual(self.adjust(id_cargo_historico=1).status_code,400)
            legacy=self.req('get',f'/api/refaccionesorden/?id_orden={self.orders[0].pk}').json()[0]
            self.assertIsNone(legacy['ejecucion_id']);self.assertEqual(legacy['importe_ajustado'],'0.00')

        def test_cargos_ejecuciones_y_ajustes_sin_edicion_por_endpoints_anteriores(self):
            a=self.adjust().json()['ajuste']
            paths=[f"/api/ajustes-ejecucion/{a['id_ajuste']}/",f"/api/ejecuciones/{self.part_execution['id_ejecucion']}/",f"/api/refaccionesorden/{self.part_execution['id_cargo']}/",f"/api/detalleorden/{self.service_execution['id_cargo']}/"]
            for path in paths:
                for method in ['put','patch','delete']:self.assertEqual(self.req(method,path,{}).status_code,405)
            for path in ['/api/refaccionesorden/','/api/detalleorden/']:self.assertEqual(self.req('post',path,{}).status_code,405)
            self.assertEqual(self.req('get',f"/api/ajustes-ejecucion/{a['id_ajuste']}/").status_code,200)
            self.assertFalse(any(m._meta.managed for m in [AjustesEjecucion,AjustesCargo,MovimientosInventarioAjuste]))

        def test_fallo_movimiento_y_validacion_final_revierte_los_tres_registros(self):
            from rest_framework.exceptions import ValidationError
            payload=self.payload();original=signature(['ejecucionesorden','detalleorden','refaccionesorden','pagos'])
            for target in ['taller.ajuste_service.MovimientosInventarioAjuste.objects.create','taller.ajuste_service.validar_existencias']:
                with patch(target,side_effect=ValidationError('Fallo ficticio')):
                    self.assertEqual(self.req('post','/api/ajustes-ejecucion/',payload).status_code,400)
                self.assertEqual((AjustesEjecucion.objects.filter(id_orden__in=self.orders).count(),AjustesCargo.objects.filter(id_orden__in=self.orders).count(),MovimientosInventarioAjuste.objects.filter(ajuste__id_orden__in=self.orders).count()),(0,0,0))
            self.assertEqual(signature(['ejecucionesorden','detalleorden','refaccionesorden','pagos']),original)
            self.assertEqual(self.req('post','/api/ajustes-ejecucion/',payload).status_code,201)

        def test_importes_originales_no_se_pueden_reclasificar_por_catalogo(self):
            self.service.costo_base='999.00';self.service.save();self.part.precio_venta='999.00';self.part.save()
            result=self.adjust();self.assertEqual(result.status_code,201)
            self.assertEqual((result.json()['ajuste']['precio_unitario'],result.json()['ajuste']['importe']),('20.00','20.00'))
            r=self.adjust(self.service_execution,tipo='correccion_servicio',condicion='');self.assertEqual(r.json()['ajuste']['importe'],'30.00')

        def test_version_sustituida_ajustable_y_borrador_obliga_a_revisar_ajustes(self):
            source=self.req('post',f"/api/presupuestos/{self.budget['id_presupuesto']}/nueva-version/",{}).json()
            values={'revision':source['revision'],'partidas':[{'tipo':'servicio','id_servicio':self.service.pk,'cantidad':1}],'confirmar_alcance_adicional':True}
            saved=self.req('put',f"/api/presupuestos/{source['id_presupuesto']}/",values).json()
            self.assertEqual(self.adjust().status_code,201)
            self.assertEqual(self.req('post',f"/api/presupuestos/{source['id_presupuesto']}/emitir/",{'revision':saved['revision']}).status_code,409)
            values['revision']=saved['revision'];saved=self.req('put',f"/api/presupuestos/{source['id_presupuesto']}/",values).json()
            self.assertEqual(self.req('post',f"/api/presupuestos/{source['id_presupuesto']}/emitir/",{'revision':saved['revision']}).status_code,200)
            self.assertEqual(self.adjust(condicion='danada').status_code,201)
            self.assertEqual(EjecucionesOrden.objects.get(pk=self.part_execution['id_ejecucion']).partida.presupuesto.estado,'Sustituido')

        def test_reintegro_se_usa_en_compras_y_en_otra_ejecucion_sin_stock_negativo(self):
            self.assertEqual(self.adjust().status_code,201)
            self.assertEqual(self.req('patch',f'/api/detallecompra/{self.entry.pk}/',{'cantidad':3}).status_code,200)
            self.assertEqual(self.stock()['disponible'],0)
            self.assertEqual(self.req('patch',f'/api/detallecompra/{self.entry.pk}/',{'cantidad':2}).status_code,400)
            self.assertEqual(self.req('patch',f'/api/detallecompra/{self.entry.pk}/',{'cantidad':4}).status_code,200)
            budget=auth_budget(self.client,self.orders[1],self.part)
            payload={'id_orden':self.orders[1].pk,'id_partida':budget['partidas'][0]['id_partida'],'cantidad':1,'clave_operacion':str(uuid.uuid4())}
            self.assertEqual(self.req('post','/api/ejecuciones/',payload).status_code,201)
            self.assertEqual(self.stock()['disponible'],0)
            payload['clave_operacion']=str(uuid.uuid4());self.assertEqual(self.req('post','/api/ejecuciones/',payload).status_code,400)

        def test_permisos_por_accion_superusuario_y_csrf(self):
            normal=User.objects.create_user(username='sin_aj_'+str(self.actor.pk),password=None)
            reader=User.objects.create_user(username='lect_aj_'+str(self.actor.pk),password=None)
            reader.user_permissions.add(Permission.objects.get(content_type__app_label='taller',codename='view_recepciones'))
            first=self.adjust().json()['ajuste']
            for user in [None,normal,reader]:
                self.client.force_authenticate(user=user)
                expected=200 if user==reader else 403
                self.assertEqual(self.req('get',f'/api/ajustes-ejecucion/?id_orden={self.orders[0].pk}').status_code,expected)
                self.assertEqual(self.req('get',f"/api/ajustes-ejecucion/{first['id_ajuste']}/").status_code,expected)
                self.assertEqual(self.adjust().status_code,403)
            admin=User.objects.create_user(username='admin_aj_'+str(self.actor.pk),password=None,is_superuser=True,is_staff=True)
            self.client.force_authenticate(user=admin);self.assertEqual(self.adjust().status_code,201)
            strict=APIClient(enforce_csrf_checks=True,HTTP_HOST='localhost');strict.force_login(self.actor)
            self.assertEqual(strict.post('/api/ajustes-ejecucion/',self.payload(),format='json').status_code,403)
            self.client.force_authenticate(user=self.actor)
            with override_settings(RECEPCIONES_ENABLED=False):self.assertEqual(self.adjust().status_code,403)

    @contextmanager
    def committed(second_order=False,starved=False):
        with transaction.atomic():
            lock_execution();items=fixtures()
            actor,_,_,orders,_,part,service,_,_,entry=items
            client=APIClient(HTTP_HOST='localhost');client.force_authenticate(user=actor)
            b=auth_budget(client,orders[0],part,service)
            execution=perform(client,orders[0],b['partidas'][0])
            second=None
            if second_order:second=auth_budget(client,orders[1],part)
            if starved:entry.cantidad=4;entry.save()
        try:yield items,execution,second
        finally:
            with transaction.atomic():
                lock_execution()
                from taller.models import OperacionesOrden
                OperacionesOrden.objects.filter(id_orden__in=orders).delete()
                operations=AjustesEjecucion.objects.filter(id_orden__in=orders)
                MovimientosInventarioAjuste.objects.filter(ajuste__in=operations).delete();AjustesCargo.objects.filter(ajuste__in=operations).delete();operations.delete()
                Refaccionesorden.objects.filter(id_orden__in=orders).delete();Detalleorden.objects.filter(id_orden__in=orders).delete();EjecucionesOrden.objects.filter(id_orden__in=orders).delete()
                for budget in Presupuestos.objects.filter(id_orden__in=orders).order_by('-version'):
                    DecisionesPresupuesto.objects.filter(presupuesto=budget).delete();EventosPresupuesto.objects.filter(presupuesto=budget).delete();PartidasPresupuesto.objects.filter(presupuesto=budget).delete();budget.delete()
                actor,customer,car,orders,category,part,service,provider,purchase,entry=items
                entry.delete();purchase.delete();provider.delete();part.delete();category.delete();service.delete()
                for order in orders:order.delete()
                Mecanicos.objects.filter(pk=orders[0].id_mecanico_id).delete()
                car.delete();customer.delete();actor.delete()

    def client_for_race(actor):
        client=APIClient(HTTP_HOST='localhost');client.force_authenticate(user=actor);return client

    class RaceTests(unittest.TestCase):
        def race(self,actor,operations):
            barrier=Barrier(2)
            def worker(op):
                try:
                    verify_destination(connections['default'])
                    with connections['default'].cursor() as c:c.execute("SET lock_timeout='5s'");c.execute("SET statement_timeout='10s'")
                    client=APIClient(HTTP_HOST='localhost');client.force_authenticate(user=User.objects.get(pk=actor.pk))
                    barrier.wait(timeout=8);method,path,data=op
                    return getattr(client,method)(path,data,format='json').status_code
                finally:connections['default'].close()
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures=[pool.submit(worker,op) for op in operations];return [f.result(timeout=20) for f in futures]

        def operation(self,items,e,**extra):
            return ('post','/api/ajustes-ejecucion/',{'id_orden':items[3][0].pk,'id_ejecucion':e['id_ejecucion'],'clave_operacion':str(uuid.uuid4()),'tipo':'devolucion_fisica','cantidad':1,'motivo':'Carrera ficticia','condicion':'apta',**extra})

        def test_misma_clave_un_ajuste_un_credito_un_reintegro(self):
            with committed() as (items,e,_):
                op=self.operation(items,e);self.assertEqual(sorted(self.race(items[0],[op,op])),[200,201])
                self.assertEqual((AjustesEjecucion.objects.filter(ejecucion_id=e['id_ejecucion']).count(),AjustesCargo.objects.filter(ajuste__ejecucion_id=e['id_ejecucion']).count(),MovimientosInventarioAjuste.objects.filter(ajuste__ejecucion_id=e['id_ejecucion']).count()),(1,1,1))

        def test_diferentes_claves_no_superan_unidades_restantes(self):
            with committed() as (items,e,_):
                ops=[self.operation(items,e,cantidad=2) for _ in range(2)]
                self.assertEqual(sorted(self.race(items[0],ops)),[201,409])
                self.assertEqual(AjustesEjecucion.objects.filter(ejecucion_id=e['id_ejecucion']).aggregate(n=Sum('cantidad'))['n'],2)

        def test_correccion_y_devolucion_no_usan_las_mismas_unidades(self):
            with committed() as (items,e,_):
                a=self.operation(items,e,cantidad=3,tipo='correccion_pieza',condicion='',confirmar_no_utilizada=True)
                b=self.operation(items,e,cantidad=3,condicion='danada')
                self.assertEqual(sorted(self.race(items[0],[a,b])),[201,409])
                self.assertEqual(AjustesEjecucion.objects.filter(ejecucion_id=e['id_ejecucion']).aggregate(n=Sum('cantidad'))['n'],3)

        def test_reintegro_frente_a_reduccion_compra_no_deja_stock_negativo(self):
            with committed() as (items,e,_):
                a=self.operation(items,e)
                b=('patch',f'/api/detallecompra/{items[-1].pk}/',{'cantidad':3})
                self.assertIn(self.race(items[0],[a,b]),[[201,200],[201,400]])
                from taller.presupuesto_service import availability
                self.assertGreaterEqual(availability([items[5].pk])[items[5].pk],0)

        def test_cierre_orden_frente_a_ajuste_respeta_estado_al_guardar(self):
            with committed() as (items,e,_):
                a=self.operation(items,e)
                b=('post','/api/ciclo-ordenes/',finish_payload(client_for_race(items[0]),items[3][0].pk))
                self.assertIn(self.race(items[0],[a,b]),[[201,201],[409,201]])

        def test_reintegro_frente_a_nuevo_consumo_se_serializa(self):
            with committed(second_order=True,starved=True) as (items,e,budget):
                a=self.operation(items,e)
                b=('post','/api/ejecuciones/',{'id_orden':items[3][1].pk,'id_partida':budget['partidas'][0]['id_partida'],'cantidad':1,'clave_operacion':str(uuid.uuid4())})
                self.assertIn(self.race(items[0],[a,b]),[[201,201],[201,400]])
                from taller.presupuesto_service import availability
                self.assertIn(availability([items[5].pk])[items[5].pk],[0,1])

    before=signature(all_tables)
    try:
        suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(AdjustmentTests),unittest.defaultTestLoader.loadTestsFromTestCase(RaceTests)])
        result=unittest.TextTestRunner(verbosity=2).run(suite);preserved=signature(all_tables)==before
        print(json.dumps({'test_database_verified':True,'tests_run':result.testsRun,'passed':result.wasSuccessful(),'existing_records_preserved':preserved,'fictitious_records_removed':preserved,'concurrency_separate_connections':True}))
        return 0 if result.wasSuccessful() and preserved else 1
    finally:connections.close_all()


if __name__=='__main__':
    try:sys.exit(main())
    except Exception as exc:
        print(f'Pruebas detenidas: {type(exc).__name__}; detalles sensibles omitidos.',file=sys.stderr);sys.exit(1)
