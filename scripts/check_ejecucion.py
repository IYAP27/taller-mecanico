#!/usr/bin/env python3
"""Ejecución autorizada, idempotencia y stock en PostgreSQL aislado; fixtures ficticias."""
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
        Presupuestos,PartidasPresupuesto,DecisionesPresupuesto,EventosPresupuesto,AplicacionesRefaccion,EjecucionesOrden)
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
        'ejecucionesorden','aplicacionesrefaccion','auth_user','auth_user_groups','auth_user_user_permissions','django_session','recepciones','fotosrecepcion']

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

    class ExecutionTests(unittest.TestCase):
        def setUp(self):
            verify_destination(connection)
            self.atomic=transaction.atomic();self.atomic.__enter__();self.addCleanup(self.rollback)
            (self.actor,self.customer,self.car,self.orders,self.category,self.part,self.service,self.provider,self.purchase,self.entry)=fixtures()
            self.client=APIClient(HTTP_HOST='localhost');self.client.force_authenticate(user=self.actor)
            self.budget=auth_budget(self.client,self.orders[0],self.part,self.service)
            self.partline,self.serviceline=self.budget['partidas']

        def rollback(self):
            transaction.set_rollback(True);self.atomic.__exit__(None,None,None)

        def req(self,method,url,data=None):
            verify_destination(connection)
            return getattr(self.client,method)(url,data,format='json')

        def payload(self,line=None,**extra):
            return {'id_orden':self.orders[0].pk,'id_partida':(line or self.partline)['id_partida'],'cantidad':1,'clave_operacion':str(uuid.uuid4()),**extra}

        def execute(self,line=None,**extra):return self.req('post','/api/ejecuciones/',self.payload(line,**extra))

        def test_parcial_completa_cargos_separados_totales_sin_doble_conteo(self):
            legacy=list(Detalleorden.objects.filter(id_orden=self.orders[0]).values())
            for quantity in [1,2]:
                response=self.execute(self.serviceline,cantidad=quantity);self.assertEqual(response.status_code,201)
                self.assertEqual(response.json()['ejecucion']['precio_unitario'],'30.00')
            self.assertEqual(self.execute(self.serviceline).status_code,409)
            self.assertEqual(self.execute().status_code,201)
            summary=self.req('get',f'/api/ordenestrabajo/{self.orders[0].pk}/resumen/').json()
            self.assertEqual(summary['total_servicios'],'100.00');self.assertEqual(summary['total_refacciones'],'27.00')
            self.assertEqual(summary['total_orden'],'127.00');self.assertEqual(summary['saldo_pendiente'],'127.00')
            self.assertEqual(Detalleorden.objects.filter(id_orden=self.orders[0],ejecucion__isnull=False).count(),2)
            self.assertEqual(list(Detalleorden.objects.filter(id_orden=self.orders[0],ejecucion__isnull=True).values()),legacy)
            data=self.req('get',f'/api/ejecuciones/?id_orden={self.orders[0].pk}').json()
            service=next(p for p in data['versiones'][0]['partidas'] if p['tipo']=='servicio')
            self.assertEqual((service['cantidad_autorizada'],service['ejecutada'],service['pendiente']),(3,3,0))
            part=next(p for p in data['versiones'][0]['partidas'] if p['tipo']=='refaccion');self.assertEqual(part['disponible_actual'],8)

        def test_precios_descripciones_servidor_conservados_ante_cambio_catalogo(self):
            self.part.precio_venta='999.00';self.part.nombre='Nombre posterior';self.part.save()
            response=self.execute();self.assertEqual(response.status_code,201);data=response.json()['ejecucion']
            self.assertEqual((data['precio_unitario'],data['descripcion']),('20.00','Pieza autorizada ficticia'))
            self.assertEqual(data['usuario'],self.actor.pk);self.assertTrue(data['fecha'])
            row=self.req('get',f"/api/refaccionesorden/{data['id_cargo']}/").json()
            self.assertEqual(row['descripcion'],data['descripcion']);self.assertEqual(row['origen'],'ejecucion_autorizada')
            self.assertEqual(self.execute(precio_unitario='0.01').status_code,400)
            self.assertEqual(self.execute(usuario=0,fecha='1900-01-01').status_code,400)

        def test_cotizar_autorizar_no_reserva_antes_de_ejecutar(self):
            self.assertEqual(EjecucionesOrden.objects.filter(id_orden__in=self.orders).count(),0)
            self.assertEqual(Refaccionesorden.objects.filter(id_orden=self.orders[0]).count(),1)
            total=self.req('get',f'/api/ordenestrabajo/{self.orders[0].pk}/resumen/').json()['total_orden']
            self.assertEqual(total,'17.00')
            old=self.req('get',f'/api/refaccionesorden/?id_orden={self.orders[0].pk}').json()[0]
            self.assertIsNone(old['ejecucion_id']);self.assertIsNone(old['partida_id'])
            self.assertEqual(old['origen'],'historico_sin_evidencia_de_autorizacion')

        def test_reintento_recupera_resultado_tras_terminar_orden(self):
            payload=self.payload(self.serviceline)
            result=self.req('post','/api/ejecuciones/',payload);self.assertEqual(result.status_code,201)
            execution=result.json()['ejecucion']
            self.assertEqual(finish(self.client,self.orders[0].pk).status_code,201)
            repeat=self.req('post','/api/ejecuciones/',payload);self.assertEqual(repeat.status_code,200)
            self.assertTrue(repeat.json()['repetida']);self.assertEqual(repeat.json()['ejecucion'],execution)
            self.assertEqual(self.execute(self.serviceline).status_code,409)
            self.assertEqual(EjecucionesOrden.objects.filter(id_orden__in=self.orders).count(),1)

        def test_clave_validada_no_reutilizable_con_otra_peticion_o_usuario(self):
            payload=self.payload(self.serviceline);self.assertEqual(self.req('post','/api/ejecuciones/',payload).status_code,201)
            self.assertEqual(self.req('post','/api/ejecuciones/',{**payload,'cantidad':2}).status_code,409)
            other=User.objects.create_user(username='ejec_otro_'+str(self.actor.pk),password=None);other.groups.add(Group.objects.get(name='Recepción'))
            self.client.force_authenticate(user=other)
            self.assertEqual(self.req('post','/api/ejecuciones/',payload).status_code,409)
            self.client.force_authenticate(user=self.actor)
            for key in ['invalida',str(uuid.uuid1()),'00000000-0000-0000-0000-000000000000']:
                self.assertEqual(self.execute(clave_operacion=key).status_code,400)

        def test_stock_insuficiente_y_cantidades_invalidas_sin_cargos_parciales(self):
            self.entry.cantidad=1;self.entry.save()
            for amount in [0,-1,1.5,2147483648]:self.assertEqual(self.execute(cantidad=amount).status_code,400)
            self.assertEqual(self.execute(cantidad=4).status_code,409)
            self.assertEqual(self.execute().status_code,400)
            self.assertEqual(EjecucionesOrden.objects.filter(id_orden__in=self.orders).count(),0)
            self.assertEqual(Refaccionesorden.objects.filter(id_orden=self.orders[0]).count(),1)

        def test_compatibilidad_revalidada_desconocida_y_observacion(self):
            self.part.clasificacion='sin_clasificar';self.part.save()
            for values in [{},{'confirmar_compatibilidad':True},{'observacion_compatibilidad':'Prueba'}]:
                self.assertEqual(self.execute(**values).status_code,400)
            result=self.execute(confirmar_compatibilidad=True,observacion_compatibilidad='Revisada ficha ficticia')
            self.assertEqual(result.status_code,201)
            self.assertEqual(result.json()['ejecucion']['compatibilidad']['resultado']['estado'],'por_verificar')
            self.assertEqual(self.budget['partidas'][0]['compatibilidad']['resultado']['estado'],'compatible')

        def test_incompatibilidad_confirmada_no_admite_override(self):
            self.part.clasificacion='especifica';self.part.save()
            AplicacionesRefaccion.objects.create(id_refaccion=self.part,marca='Otra',modelo='Otro',anio_inicial=2000,anio_final=2100)
            self.assertEqual(self.execute(confirmar_compatibilidad=True,observacion_compatibilidad='Intento ficticio').status_code,400)
            self.assertFalse(EjecucionesOrden.objects.filter(id_orden__in=self.orders).exists())

        def test_fallo_tras_crear_ejecucion_revierte_cargo_stock_y_clave(self):
            from rest_framework.exceptions import ValidationError
            payload=self.payload()
            with patch('taller.ejecucion_service.validar_existencias',side_effect=ValidationError('Fallo ficticio al final')):
                self.assertEqual(self.req('post','/api/ejecuciones/',payload).status_code,400)
            self.assertFalse(EjecucionesOrden.objects.filter(clave_operacion=payload['clave_operacion']).exists())
            self.assertEqual(Refaccionesorden.objects.filter(id_orden__in=self.orders,ejecucion__isnull=False).count(),0)
            self.assertEqual(self.req('post','/api/ejecuciones/',payload).status_code,201)

        def test_crud_antiguo_y_ejecuciones_son_solo_consulta(self):
            result=self.execute();self.assertEqual(result.status_code,201)
            for table in ['detalleorden','refaccionesorden']:
                first=self.req('get',f'/api/{table}/?id_orden={self.orders[0].pk}').json()[0]
                pk=first.get('id_detalle') or first['id_refaccion_orden']
                self.assertEqual(self.req('post',f'/api/{table}/',{}).status_code,405)
                for method in ['put','patch','delete']:self.assertEqual(self.req(method,f'/api/{table}/{pk}/',{}).status_code,405)
            eid=result.json()['ejecucion']['id_ejecucion']
            for method in ['put','patch','delete']:self.assertEqual(self.req(method,f'/api/ejecuciones/{eid}/',{}).status_code,405)
            cargo=result.json()['ejecucion']['id_cargo']
            self.assertEqual(self.req('delete',f'/api/refaccionesorden/{cargo}/').status_code,405)

        def test_no_cancelar_con_ejecuciones_ni_api_ni_sql(self):
            self.assertEqual(self.execute().status_code,201)
            self.assertEqual(self.req('patch',f'/api/ordenestrabajo/{self.orders[0].pk}/',{'estado':'Cancelada'}).status_code,400)
            with self.assertRaises(IntegrityError):
                with transaction.atomic():
                    verify_destination(connection);Ordenestrabajo.objects.filter(pk=self.orders[0].pk).update(estado='Cancelada')
            self.orders[0].refresh_from_db();self.assertEqual(self.orders[0].estado,'Pendiente')
            self.assertEqual(cancel(self.client,self.orders[1].pk).status_code,201)
            self.assertEqual(self.execute(id_orden=self.orders[1].pk).status_code,409)

        def test_partidas_ajenas_borrador_pendiente_rechazado_no_ejecutables(self):
            self.assertEqual(self.execute(id_orden=self.orders[1].pk).status_code,400)
            # Estados controlados de fixtures para verificar que la ejecución no confíe solo en el ID.
            original=Presupuestos.objects.get(pk=self.budget['id_presupuesto'])
            for state in ['Pendiente de autorización','Rechazado','Sustituido']:
                original.estado=state;original.save(update_fields=['estado'])
                self.assertEqual(self.execute().status_code,409)
            draft=self.req('post','/api/presupuestos/',{'id_orden':self.orders[1].pk,'partidas':[{'tipo':'servicio','id_servicio':self.service.pk,'cantidad':1}]}).json()
            self.assertEqual(self.execute(id_orden=self.orders[1].pk,id_partida=draft['partidas'][0]['id_partida']).status_code,409)

        def test_nueva_version_no_copia_ejecutado_ni_pendiente_precios_distintos(self):
            old_execution=self.execute(self.serviceline).json()['ejecucion']
            clone=self.req('post',f"/api/presupuestos/{self.budget['id_presupuesto']}/nueva-version/",{}).json()
            self.assertEqual(clone['partidas'],[]);self.assertEqual(clone['total'],'0.00')
            values={'revision':clone['revision'],'partidas':[{'tipo':'servicio','id_servicio':self.service.pk,'cantidad':2,'precio_unitario':'99.00','descripcion':'Trabajo adicional ficticio'}]}
            url=f"/api/presupuestos/{clone['id_presupuesto']}/"
            self.assertEqual(self.req('put',url,values).status_code,409)
            updated=self.req('put',url,{**values,'confirmar_alcance_adicional':True});self.assertEqual(updated.status_code,200)
            new=self.req('post',url+'emitir/',{'revision':updated.json()['revision']}).json()
            new=self.req('post',url+'decision/',{'revision':new['revision'],'decision':'Autorizado','persona':'Persona Ficticia','medio':'presencial'}).json()
            self.assertEqual(self.execute(self.serviceline).status_code,409)
            self.assertEqual(self.execute(new['partidas'][0],cantidad=2).status_code,201)
            reread=self.req('get',f"/api/ejecuciones/{old_execution['id_ejecucion']}/").json();self.assertEqual(reread,old_execution)
            data=self.req('get',f'/api/ejecuciones/?id_orden={self.orders[0].pk}').json()
            old=next(b for b in data['versiones'] if b['version']==1)
            line=next(p for p in old['partidas'] if p['tipo']=='servicio')
            self.assertEqual((line['ejecutada'],line['pendiente'],line['ejecutable']),(1,2,False))
            self.assertEqual(self.req('get',f'/api/ordenestrabajo/{self.orders[0].pk}/resumen/').json()['total_orden'],'245.00')

        def test_borrador_previo_a_ejecutar_exige_revision_de_alcance(self):
            clone=self.req('post',f"/api/presupuestos/{self.budget['id_presupuesto']}/nueva-version/",{}).json()
            self.assertEqual(len(clone['partidas']),2)
            self.assertEqual(self.execute(self.serviceline).status_code,201)
            self.assertEqual(self.req('post',f"/api/presupuestos/{clone['id_presupuesto']}/emitir/",{'revision':clone['revision']}).status_code,409)
            data={'revision':clone['revision'],'partidas':[{'tipo':'servicio','id_servicio':self.service.pk,'cantidad':1}],'confirmar_alcance_adicional':True}
            saved=self.req('put',f"/api/presupuestos/{clone['id_presupuesto']}/",data).json()
            self.assertEqual(self.execute(self.serviceline).status_code,201)
            self.assertEqual(self.req('post',f"/api/presupuestos/{clone['id_presupuesto']}/emitir/",{'revision':saved['revision']}).status_code,409)

        def test_permisos_en_cada_accion_y_csrf(self):
            normal=User.objects.create_user(username='sin_ejec_'+str(self.actor.pk),password=None)
            reader=User.objects.create_user(username='lect_ejec_'+str(self.actor.pk),password=None)
            reader.user_permissions.add(Permission.objects.get(content_type__app_label='taller',codename='view_recepciones'))
            for user in [None,normal,reader]:
                self.client.force_authenticate(user=user)
                self.assertEqual(self.req('get',f'/api/ejecuciones/?id_orden={self.orders[0].pk}').status_code,200 if user==reader else 403)
                self.assertEqual(self.execute().status_code,403)
            admin=User.objects.create_user(username='admin_ejec_'+str(self.actor.pk),password=None,is_superuser=True,is_staff=True)
            self.client.force_authenticate(user=admin);response=self.execute();self.assertEqual(response.status_code,201)
            self.client.force_authenticate(user=reader)
            self.assertEqual(self.req('get',f"/api/ejecuciones/{response.json()['ejecucion']['id_ejecucion']}/").status_code,200)
            strict=APIClient(enforce_csrf_checks=True,HTTP_HOST='localhost');strict.force_login(self.actor)
            self.assertEqual(strict.post('/api/ejecuciones/',self.payload(),format='json').status_code,403)
            self.client.force_authenticate(user=self.actor)
            with override_settings(RECEPCIONES_ENABLED=False):self.assertEqual(self.execute().status_code,403)

        def test_compras_no_pueden_reducirse_bajo_consumo_y_no_cambia_ubicacion_pagos(self):
            before=signature(['pagos','ubicacionesvehiculo','movimientosvehiculo'])
            self.assertEqual(self.execute(cantidad=3).status_code,201)
            self.assertEqual(self.req('patch',f'/api/detallecompra/{self.entry.pk}/',{'cantidad':3}).status_code,400)
            self.assertEqual(self.req('delete',f'/api/detallecompra/{self.entry.pk}/').status_code,400)
            self.assertEqual(signature(['pagos','ubicacionesvehiculo','movimientosvehiculo']),before)
            self.assertFalse(EjecucionesOrden._meta.managed)

    @contextmanager
    def committed(two_orders=False,draft=False,last_stock=False):
        with transaction.atomic():
            lock_execution();items=fixtures()
            actor,_,_,orders,_,part,service,_,_,entry=items
            client=APIClient(HTTP_HOST='localhost');client.force_authenticate(user=actor)
            budgets=[auth_budget(client,orders[0],part,service)]
            if two_orders:budgets.append(auth_budget(client,orders[1],part,service))
            if last_stock:entry.cantidad=2;entry.save()
            new=None
            if draft:new=client.post(f"/api/presupuestos/{budgets[0]['id_presupuesto']}/nueva-version/",{},format='json').json()
        try:yield items,budgets,new
        finally:
            with transaction.atomic():
                lock_execution()
                from taller.models import OperacionesOrden
                OperacionesOrden.objects.filter(id_orden__in=orders).delete()
                Refaccionesorden.objects.filter(id_orden__in=orders).delete();Detalleorden.objects.filter(id_orden__in=orders).delete()
                EjecucionesOrden.objects.filter(id_orden__in=orders).delete()
                for budget in Presupuestos.objects.filter(id_orden__in=orders).order_by('-version'):
                    DecisionesPresupuesto.objects.filter(presupuesto=budget).delete();EventosPresupuesto.objects.filter(presupuesto=budget).delete()
                    PartidasPresupuesto.objects.filter(presupuesto=budget).delete();budget.delete()
                actor,customer,car,orders,category,part,service,provider,purchase,entry=items
                entry.delete();purchase.delete();provider.delete();part.delete();category.delete();service.delete()
                for order in orders:order.delete()
                Mecanicos.objects.filter(pk=orders[0].id_mecanico_id).delete()
                car.delete();customer.delete();actor.delete()

    class RaceTests(unittest.TestCase):
        def race(self,actor,ops):
            barrier=Barrier(2)
            def worker(op):
                try:
                    verify_destination(connections['default'])
                    with connections['default'].cursor() as c:
                        c.execute("SET lock_timeout='5s'");c.execute("SET statement_timeout='10s'")
                    client=APIClient(HTTP_HOST='localhost');client.force_authenticate(user=User.objects.get(pk=actor.pk))
                    barrier.wait(timeout=8)
                    return client.post(op[0],op[1],format='json').status_code
                finally:connections['default'].close()
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures=[pool.submit(worker,op) for op in ops];return [f.result(timeout=20) for f in futures]

        def operation(self,order,line,qty=1,key=None):
            return ('/api/ejecuciones/',{'id_orden':order.pk,'id_partida':line['id_partida'],'cantidad':qty,'clave_operacion':key or str(uuid.uuid4())})

        def test_doble_envio_misma_clave_un_solo_cargo(self):
            with committed() as (items,budgets,_):
                op=self.operation(items[3][0],budgets[0]['partidas'][1],qty=2)
                self.assertEqual(sorted(self.race(items[0],[op,op])),[200,201])
                self.assertEqual(EjecucionesOrden.objects.filter(id_orden=items[3][0]).count(),1)
                self.assertEqual(Detalleorden.objects.filter(id_orden=items[3][0],ejecucion__isnull=False).count(),1)

        def test_distintas_claves_no_superan_lo_autorizado(self):
            with committed() as (items,budgets,_):
                ops=[self.operation(items[3][0],budgets[0]['partidas'][1],qty=2) for _ in range(2)]
                self.assertEqual(sorted(self.race(items[0],ops)),[201,409])
                self.assertEqual(EjecucionesOrden.objects.filter(id_orden=items[3][0]).aggregate(n=Sum('cantidad'))['n'],2)

        def test_ultimo_stock_dos_ordenes_no_queda_negativo(self):
            with committed(two_orders=True,last_stock=True) as (items,budgets,_):
                ops=[self.operation(order,budget['partidas'][0]) for order,budget in zip(items[3],budgets)]
                self.assertEqual(sorted(self.race(items[0],ops)),[201,400])
                self.assertEqual(Refaccionesorden.objects.filter(id_refaccion=items[5]).aggregate(n=Sum('cantidad'))['n'],2)

        def test_emitir_nueva_version_frente_a_ejecutar_no_copia_pendientes(self):
            with committed(draft=True) as (items,budgets,draft):
                ops=[(f"/api/presupuestos/{draft['id_presupuesto']}/emitir/",{'revision':draft['revision']}), self.operation(items[3][0],budgets[0]['partidas'][1])]
                self.assertIn(self.race(items[0],ops),[[200,409],[409,201]])

        def test_cancelar_frente_a_utilizar_no_restituye_piezas(self):
            with committed() as (items,budgets,_):
                # PATCH de estado y POST de ejecución comparten la misma primera llave de stock.
                barrier=Barrier(2)
                def cancel():
                    try:
                        verify_destination(connections['default']);client=APIClient(HTTP_HOST='localhost');client.force_authenticate(user=User.objects.get(pk=items[0].pk))
                        barrier.wait(timeout=8);return client.patch(f'/api/ordenestrabajo/{items[3][0].pk}/',{'estado':'Cancelada'},format='json').status_code
                    finally:connections['default'].close()
                def use():
                    try:
                        verify_destination(connections['default']);client=APIClient(HTTP_HOST='localhost');client.force_authenticate(user=User.objects.get(pk=items[0].pk))
                        barrier.wait(timeout=8);return client.post(*self.operation(items[3][0],budgets[0]['partidas'][0]),format='json').status_code
                    finally:connections['default'].close()
                with ThreadPoolExecutor(max_workers=2) as pool:
                    a,b=pool.submit(cancel),pool.submit(use);result=[a.result(timeout=20),b.result(timeout=20)]
                self.assertEqual(result,[400,201])
                state=Ordenestrabajo.objects.get(pk=items[3][0].pk).estado
                self.assertFalse(state=='Cancelada' and EjecucionesOrden.objects.filter(id_orden=items[3][0]).exists())

    before=signature(all_tables)
    try:
        suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(ExecutionTests),unittest.defaultTestLoader.loadTestsFromTestCase(RaceTests)])
        result=unittest.TextTestRunner(verbosity=2).run(suite);preserved=signature(all_tables)==before
        print(json.dumps({'test_database_verified':True,'tests_run':result.testsRun,'passed':result.wasSuccessful(),'existing_records_preserved':preserved,'fictitious_records_removed':preserved,'concurrency_separate_connections':True}))
        return 0 if result.wasSuccessful() and preserved else 1
    finally:connections.close_all()


if __name__=='__main__':
    try:sys.exit(main())
    except Exception as exc:
        print(f'Pruebas detenidas: {type(exc).__name__}; detalles sensibles omitidos.',file=sys.stderr);sys.exit(1)
