#!/usr/bin/env python3
"""Cierre/cancelación/entrega en pruebas, con fixtures propias y carreras reales."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from decimal import Decimal
import json
import logging
import os
import sys
from threading import Barrier
import unittest
import uuid
from unittest.mock import patch
from test_db_guard import test_configuration, verify_destination


def main():
    test_configuration();os.environ['DJANGO_SETTINGS_MODULE']='config.settings_test'
    import django
    django.setup()
    from django.contrib.auth.models import User, Group, Permission
    from django.db import connection,connections,transaction,IntegrityError
    from django.utils import timezone
    from django.test import override_settings
    from rest_framework.test import APIClient
    from psycopg import sql
    from taller.models import (Clientes,Vehiculos,Ordenestrabajo,Servicios,Detalleorden,Pagos,Refaccionesorden,
        Refacciones,Categoriasrefacciones,Compras,Detallecompra,Proveedores,Recepciones,AreasTaller,
        UbicacionesVehiculo,MovimientosVehiculo,OperacionesOrden,Presupuestos,PartidasPresupuesto,
        DecisionesPresupuesto,EventosPresupuesto,EjecucionesOrden,AjustesEjecucion,AjustesCargo,
        MovimientosInventarioAjuste,OperacionesCobro,RegistrosCobro,AnulacionesPago,Reembolsos,AplicacionesReembolso)
    from taller.ejecucion_service import lock_execution
    from taller.ciclo_service import lock_cycle
    from taller.presupuesto_service import availability
    from taller.models import Mecanicos
    logging.disable(logging.CRITICAL)

    def signature():
        verify_destination(connection);result={}
        with connection.cursor() as c:
            c.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
            for table in [r[0] for r in c.fetchall()]:
                c.execute(sql.SQL("SELECT count(*),md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text)::text,'[]')) FROM {} t").format(sql.Identifier(table)))
                result[table]=c.fetchone()
        return result
    def client_for(user):
        c=APIClient(HTTP_HOST='localhost');c.force_authenticate(user=user);return c
    def fixtures():
        verify_destination(connection);nonce=uuid.uuid4().hex[:9]
        actor=User.objects.create_user(username='ciclo_fict_'+nonce,password=None);actor.groups.add(Group.objects.get(name='Recepción'))
        actor.user_permissions.add(*Permission.objects.filter(content_type__app_label='taller',content_type__model='pagos',codename__in=['view_pagos','add_pagos','anular_pagos','reembolsar_pagos']))
        customer=Clientes.objects.create(nombre='Cliente Ficticio Ciclo',telefono='5550000000')
        car=Vehiculos.objects.create(id_cliente=customer,placas='L'+nonce,marca='Marca Ficticia',modelo='Demo',anio=2020)
        mechanic=Mecanicos.objects.create(nombre='Mecánico Ficticio Regresión',telefono='5550000001',especialidad='Pruebas')
        orders=[Ordenestrabajo.objects.create(id_vehiculo=car,id_mecanico=mechanic,fecha=timezone.localdate(),estado='Pendiente',motivo='Prueba ficticia ciclo') for _ in range(2)]
        category=Categoriasrefacciones.objects.create(nombre='Ciclo ficticio '+nonce)
        part=Refacciones.objects.create(id_categoria=category,nombre='Refacción ficticia ciclo',codigo='L-'+nonce,precio_venta='10.00',stock_minimo=0,clasificacion='universal')
        service=Servicios.objects.create(descripcion='Servicio Ficticio Ciclo',costo_base='25.00')
        provider=Proveedores.objects.create(nombre='Proveedor Ficticio',telefono='5550000000',rfc='L'+nonce.upper())
        purchase=Compras.objects.create(id_proveedor=provider,fecha=timezone.localdate(),referencia='Ficticia '+nonce)
        entry=Detallecompra.objects.create(id_compra=purchase,id_refaccion=part,cantidad=10,costo_unitario='1.00')
        area=AreasTaller.objects.create(nombre='Área Ficticia Ciclo '+nonce,descripcion='Solo fixture',capacidad=1,activo=True)
        return actor,customer,car,orders,category,part,service,provider,purchase,entry,area
    def payload(order,kind,**extra):
        data={'id_orden':order.pk,'tipo':kind,'clave_operacion':str(uuid.uuid4())}
        if kind=='cancelar':data['motivo']='Cancelación ficticia'
        if kind=='entregar':data['recibe_nombre']='Persona Ficticia'
        return {**data,**extra}
    def close_payload(client,order,**extra):
        response=client.get(f'/api/ciclo-ordenes/?id_orden={order.pk}');assert response.status_code==200
        return payload(order,'terminar',confirmar_pendientes=True,pendientes_sin_ejecutar=[{'id_partida':p['id_partida'],'cantidad':p['cantidad'],'motivo':'Se deja sin ejecutar por revisión ficticia'} for p in response.json()['pendientes_autorizados']],**extra)
    def budget(client,order,service,part=None,quantity=3,price='25.00'):
        lines=[{'tipo':'servicio','id_servicio':service.pk,'cantidad':quantity,'precio_unitario':price}]
        if part:lines.append({'tipo':'refaccion','id_refaccion':part.pk,'cantidad':quantity,'precio_unitario':'10.00'})
        r=client.post('/api/presupuestos/',{'id_orden':order.pk,'partidas':lines},format='json');assert r.status_code==201
        b=r.json();r=client.post(f"/api/presupuestos/{b['id_presupuesto']}/emitir/",{'revision':b['revision']},format='json');assert r.status_code==200
        b=r.json();r=client.post(f"/api/presupuestos/{b['id_presupuesto']}/decision/",{'revision':b['revision'],'decision':'Autorizado','persona':'Persona Ficticia','medio':'telefono'},format='json');assert r.status_code==200
        return r.json()
    def execute(client,order,line,quantity=1):
        r=client.post('/api/ejecuciones/',{'id_orden':order.pk,'id_partida':line['id_partida'],'cantidad':quantity,'clave_operacion':str(uuid.uuid4())},format='json');assert r.status_code==201
        return r.json()['ejecucion']

    class CycleTests(unittest.TestCase):
        def setUp(self):
            verify_destination(connection);self.atomic=transaction.atomic();self.atomic.__enter__();self.addCleanup(self.rollback)
            self.items=fixtures();self.actor,self.customer,self.car,self.orders,self.category,self.part,self.service,self.provider,self.purchase,self.entry,self.area=self.items
            self.order=self.orders[0];self.client=client_for(self.actor)
        def rollback(self):transaction.set_rollback(True);self.atomic.__exit__(None,None,None)
        def req(self,method,path,data=None):return getattr(self.client,method)(path,data,format='json')
        def op(self,kind,order=None,**extra):return self.req('post','/api/ciclo-ordenes/',payload(order or self.order,kind,**extra))
        def snap(self,order=None):
            r=self.req('get',f'/api/ciclo-ordenes/?id_orden={(order or self.order).pk}');self.assertEqual(r.status_code,200);return r.json()
        def inside(self):
            r=self.req('post',f'/api/ordenestrabajo/{self.order.pk}/mover/',{'accion':'mover','id_area':self.area.pk});self.assertEqual(r.status_code,201)
        def charge(self,amount='25.00'):
            verify_destination(connection);return Detalleorden.objects.create(id_orden=self.order,id_servicio=self.service,cantidad=1,precio_unitario=amount)
        def pay(self,amount):return self.req('post','/api/pagos/',{'id_orden':self.order.pk,'monto':amount,'metodo':'Efectivo','clave_operacion':str(uuid.uuid4())})
        def test_terminar_con_saldo_conserva_lugar_cobrar_despues_y_entregar(self):
            self.charge();self.inside();before=list(MovimientosVehiculo.objects.filter(id_orden=self.order).values())
            op=payload(self.order,'terminar',observacion='Reparación terminada ficticia')
            r=self.req('post','/api/ciclo-ordenes/',op);self.assertEqual(r.status_code,201)
            e=r.json()['operacion'];self.assertEqual((e['estado_resultante'],e['usuario'],e['observacion']),('Terminada',self.actor.pk,'Reparación terminada ficticia'));self.assertTrue(e['fecha'])
            self.assertTrue(UbicacionesVehiculo.objects.filter(id_orden=self.order,id_area=self.area).exists());self.assertEqual(list(MovimientosVehiculo.objects.filter(id_orden=self.order).values()),before)
            s=self.snap();self.assertEqual(s['resumen']['saldo_pendiente'],'25.00');self.assertFalse(s['acciones']['entregar']['disponible'])
            self.assertEqual(self.op('entregar').status_code,409)
            self.assertEqual(self.pay('25.00').status_code,201)
            self.assertEqual(self.op('entregar',observacion='Entrega ficticia').status_code,201)
            self.assertFalse(UbicacionesVehiculo.objects.filter(id_orden=self.order).exists())
            self.assertEqual(MovimientosVehiculo.objects.filter(id_orden=self.order,tipo='salida').count(),1)
            self.assertTrue(self.snap()['entregada']);self.order.refresh_from_db();self.assertEqual(self.order.estado,'Terminada')
        def test_pendientes_exigen_todas_cantidades_motivos_y_confirmacion(self):
            b=budget(self.client,self.order,self.service,self.part);execute(self.client,self.order,b['partidas'][0])
            expected=close_payload(self.client,self.order)
            self.assertEqual([p['cantidad'] for p in expected['pendientes_sin_ejecutar']],[2,3])
            for data in [payload(self.order,'terminar'),{**expected,'confirmar_pendientes':False},
                         {**expected,'pendientes_sin_ejecutar':expected['pendientes_sin_ejecutar'][:1]},
                         {**expected,'pendientes_sin_ejecutar':[{**p,'cantidad':1} for p in expected['pendientes_sin_ejecutar']]}]:
                self.assertEqual(self.req('post','/api/ciclo-ordenes/',data).status_code,409)
            bad={**expected,'pendientes_sin_ejecutar':[{**p,'motivo':' '} for p in expected['pendientes_sin_ejecutar']]};self.assertEqual(self.req('post','/api/ciclo-ordenes/',bad).status_code,400)
            self.assertEqual(self.req('post','/api/ciclo-ordenes/',expected).status_code,201)
            e=OperacionesOrden.objects.get(pk=expected['clave_operacion']);self.assertEqual(e.contexto['pendientes_sin_ejecutar'],expected['pendientes_sin_ejecutar'])
            self.assertEqual(Detalleorden.objects.filter(id_orden=self.order).count(),1);self.assertEqual(availability([self.part.pk])[self.part.pk],10)
        def test_revision_obsoleta_de_pendientes_se_rechaza(self):
            b=budget(self.client,self.order,self.service);old=close_payload(self.client,self.order)
            execute(self.client,self.order,b['partidas'][0]);self.assertEqual(self.req('post','/api/ciclo-ordenes/',old).status_code,409)
            self.assertEqual(self.req('post','/api/ciclo-ordenes/',close_payload(self.client,self.order)).status_code,201)
        def test_pendientes_sustituidos_se_conservan_en_revision(self):
            first=budget(self.client,self.order,self.service)
            # Emitir otra versión sin borrar la decisión original.
            r=self.req('post','/api/presupuestos/',{'id_orden':self.order.pk,'partidas':[{'tipo':'servicio','id_servicio':self.service.pk,'cantidad':1}]});self.assertEqual(r.status_code,201)
            b=r.json();r=self.req('post',f"/api/presupuestos/{b['id_presupuesto']}/emitir/",{'revision':b['revision']});self.assertEqual(r.status_code,200)
            pending=self.snap()['pendientes_autorizados'];self.assertEqual(len(pending),1);self.assertFalse(pending[0]['vigente']);self.assertEqual(pending[0]['version'],first['version'])
            self.assertEqual(self.req('post','/api/ciclo-ordenes/',close_payload(self.client,self.order)).status_code,201)
        def test_cancelar_vacia_con_motivo_conserva_ubicacion_y_no_mueve_stock(self):
            self.inside();before=availability([self.part.pk]);movements=MovimientosVehiculo.objects.filter(id_orden=self.order).count()
            self.assertEqual(self.op('cancelar',motivo=' ').status_code,400)
            r=self.op('cancelar');self.assertEqual(r.status_code,201)
            self.assertEqual(r.json()['operacion']['usuario'],self.actor.pk);self.assertEqual(availability([self.part.pk]),before)
            self.assertTrue(UbicacionesVehiculo.objects.filter(id_orden=self.order).exists());self.assertEqual(MovimientosVehiculo.objects.filter(id_orden=self.order).count(),movements)
            self.assertEqual(self.op('entregar').status_code,201)
        def test_cancelar_indica_ejecucion_y_cobros(self):
            self.charge();self.assertEqual(self.pay('25').status_code,201)
            s=self.snap()['acciones']['cancelar'];self.assertFalse(s['disponible']);self.assertTrue(any('Ejecución' in m for m in s['motivos']));self.assertTrue(any('Cobros' in m for m in s['motivos']))
            self.assertEqual(self.op('cancelar').status_code,409)
        def test_historica_refaccion_cero_bloquea_cancelar_sin_reposicion(self):
            verify_destination(connection);Refaccionesorden.objects.create(id_orden=self.order,id_refaccion=self.part,cantidad=2,precio_unitario='0.00')
            stock=availability([self.part.pk]);self.assertEqual(stock[self.part.pk],8)
            self.assertEqual(self.snap()['resumen']['total_orden'],'0.00');self.assertEqual(self.op('cancelar').status_code,409)
            self.assertTrue(any('históricas' in m for m in self.snap()['acciones']['cancelar']['motivos']));self.assertEqual(availability([self.part.pk]),stock)
        def test_cancelar_tras_devolucion_danada_no_repone_stock(self):
            b=budget(self.client,self.order,self.service,self.part);e=execute(self.client,self.order,b['partidas'][1],2)
            adjusted={'id_orden':self.order.pk,'id_ejecucion':e['id_ejecucion'],'tipo':'devolucion_fisica','cantidad':2,'motivo':'Daño ficticio','condicion':'danada','clave_operacion':str(uuid.uuid4())}
            self.assertEqual(self.req('post','/api/ajustes-ejecucion/',adjusted).status_code,201);before=availability([self.part.pk]);self.assertEqual(before[self.part.pk],8)
            original=Refaccionesorden.objects.filter(id_orden=self.order).values().get()
            self.assertEqual(self.op('cancelar').status_code,201);self.assertEqual(availability([self.part.pk]),before)
            self.assertEqual(Refaccionesorden.objects.filter(id_orden=self.order).values().get(),original)
        def test_cancelar_tras_reintegro_apto_conserva_reintegro_una_vez(self):
            b=budget(self.client,self.order,self.service,self.part);e=execute(self.client,self.order,b['partidas'][1],2)
            r=self.req('post','/api/ajustes-ejecucion/',{'id_orden':self.order.pk,'id_ejecucion':e['id_ejecucion'],'tipo':'correccion_pieza','confirmar_no_utilizada':True,'cantidad':2,'motivo':'No utilizada ficticia','clave_operacion':str(uuid.uuid4())});self.assertEqual(r.status_code,201)
            self.assertEqual(availability([self.part.pk])[self.part.pk],10);self.assertEqual(self.op('cancelar').status_code,201);self.assertEqual(availability([self.part.pk])[self.part.pk],10)
        def test_cancelar_refaccion_ejecutada_precio_cero_conserva_consumo(self):
            budget(self.client,self.order,self.service,self.part)
            # Fixture de precio autorizado cero mediante una nueva orden/borrador real.
            r=self.req('post','/api/presupuestos/',{'id_orden':self.orders[1].pk,'partidas':[{'tipo':'refaccion','id_refaccion':self.part.pk,'cantidad':1,'precio_unitario':'0.00'}]});self.assertEqual(r.status_code,201)
            b=r.json();r=self.req('post',f"/api/presupuestos/{b['id_presupuesto']}/emitir/",{'revision':b['revision']});b=r.json();r=self.req('post',f"/api/presupuestos/{b['id_presupuesto']}/decision/",{'revision':b['revision'],'decision':'Autorizado','persona':'Ficticia','medio':'presencial'});b=r.json()
            execute(self.client,self.orders[1],b['partidas'][0]);self.assertEqual(self.op('cancelar',order=self.orders[1]).status_code,201);self.assertEqual(availability([self.part.pk])[self.part.pk],9)
        def test_cancelacion_con_pago_ajustado_exige_resolver_cobrado_neto(self):
            b=budget(self.client,self.order,self.service);e=execute(self.client,self.order,b['partidas'][0]);self.assertEqual(self.pay('25').status_code,201)
            self.assertEqual(self.req('post','/api/ajustes-ejecucion/',{'id_orden':self.order.pk,'id_ejecucion':e['id_ejecucion'],'tipo':'correccion_servicio','cantidad':1,'motivo':'Ficticio','clave_operacion':str(uuid.uuid4())}).status_code,201)
            self.assertEqual(self.op('cancelar').status_code,409)
            payment=Pagos.objects.get(id_orden=self.order)
            self.assertEqual(self.req('post','/api/reembolsos/',{'id_orden':self.order.pk,'monto':'25','metodo':'Efectivo','motivo':'Dinero devuelto ficticio','aplicaciones':[{'id_pago':payment.pk,'monto':'25'}],'clave_operacion':str(uuid.uuid4())}).status_code,201)
            self.assertEqual(self.op('cancelar').status_code,201)
        def test_entregar_tras_salida_previa_no_duplica_movimiento(self):
            self.inside();self.assertEqual(self.op('terminar').status_code,201)
            r=self.req('post',f'/api/ordenestrabajo/{self.order.pk}/mover/',{'accion':'salida','observacion':'Salida previa ficticia'});self.assertEqual(r.status_code,201)
            original=list(MovimientosVehiculo.objects.filter(id_orden=self.order).values());exit_id=original[0]['id_movimiento']
            r=self.op('entregar');self.assertEqual(r.status_code,201);e=r.json()['operacion'];self.assertEqual(e['id_salida'],exit_id);self.assertFalse(e['contexto']['salida_generada']);self.assertEqual(list(MovimientosVehiculo.objects.filter(id_orden=self.order).values()),original)
        def test_historicas_cerradas_sin_metadatos_entregan_sin_salidas_ficticias(self):
            for state in ['Terminada','Cancelada']:
                verify_destination(connection);old=Ordenestrabajo.objects.create(id_vehiculo=self.car,fecha=timezone.localdate(),estado=state,motivo='Histórica ficticia')
                s=self.snap(old);self.assertEqual(s['historial'],[]);self.assertFalse(s['entregada']);self.assertEqual(s['ubicacion']['situacion'],'sin_registro')
                r=self.op('entregar',order=old);self.assertEqual(r.status_code,201);self.assertIsNone(r.json()['operacion']['id_salida']);self.assertFalse(MovimientosVehiculo.objects.filter(id_orden=old).exists())
        def test_canceladas_historicas_conservan_exclusion_anterior_sin_devolucion_inventada(self):
            verify_destination(connection);old=Ordenestrabajo.objects.create(id_vehiculo=self.car,fecha=timezone.localdate(),estado='Cancelada',motivo='Histórica ficticia')
            Refaccionesorden.objects.create(id_orden=old,id_refaccion=self.part,cantidad=3,precio_unitario='0')
            before=availability([self.part.pk]);self.assertEqual(before[self.part.pk],10)
            self.assertEqual(self.op('entregar',order=old).status_code,201);self.assertEqual(availability([self.part.pk]),before)
            self.assertFalse(OperacionesOrden.objects.filter(id_orden=old,tipo='cancelar').exists())
        def test_entrega_bloquea_orden_abierta_saldo_pendiente_y_favor(self):
            self.assertEqual(self.op('entregar').status_code,409);self.charge();self.assertEqual(self.op('terminar').status_code,201);self.assertEqual(self.op('entregar').status_code,409)
            self.assertEqual(self.pay('25').status_code,201)
            verify_destination(connection);Pagos.objects.create(id_orden=self.order,fecha=timezone.localdate(),monto='1',metodo='Tarjeta')
            self.assertEqual(self.op('entregar').status_code,409);self.assertTrue(any('favor' in m for m in self.snap()['acciones']['entregar']['motivos']))
        def test_entrega_no_toca_presencia_de_otra_orden(self):
            self.assertEqual(self.req('post',f'/api/ordenestrabajo/{self.orders[1].pk}/mover/',{'accion':'mover','id_area':self.area.pk}).status_code,201)
            self.assertEqual(self.op('terminar').status_code,201);self.assertEqual(self.op('entregar').status_code,409)
            self.assertTrue(UbicacionesVehiculo.objects.filter(id_orden=self.orders[1]).exists())
        def test_post_entrega_no_reingresa_en_orden_antigua(self):
            self.assertEqual(self.op('terminar').status_code,201);self.assertEqual(self.op('entregar').status_code,201)
            self.assertEqual(self.req('post',f'/api/ordenestrabajo/{self.order.pk}/mover/',{'accion':'mover','id_area':self.area.pk}).status_code,409)
            self.assertEqual(self.req('post',f'/api/ordenestrabajo/{self.orders[1].pk}/mover/',{'accion':'mover','id_area':self.area.pk}).status_code,201)
        def test_endpoints_antiguos_no_transicionan_reabren_borran(self):
            for state in ['Terminada','Cancelada']:
                self.assertEqual(self.req('patch',f'/api/ordenestrabajo/{self.order.pk}/',{'estado':state}).status_code,400)
                self.assertEqual(self.req('post','/api/ordenestrabajo/',{'id_vehiculo':self.car.pk,'fecha':str(timezone.localdate()),'motivo':'Ficticio','estado':state}).status_code,400)
            self.assertEqual(self.op('terminar').status_code,201)
            self.assertEqual(self.req('patch',f'/api/ordenestrabajo/{self.order.pk}/',{'estado':'En proceso'}).status_code,400)
            self.assertEqual(self.req('delete',f'/api/ordenestrabajo/{self.order.pk}/').status_code,409)
            with self.assertRaises(IntegrityError):
                with transaction.atomic():verify_destination(connection);Ordenestrabajo.objects.filter(pk=self.order.pk).update(estado='Pendiente')
            for method in ['patch','put','delete']:
                event=OperacionesOrden.objects.get(id_orden=self.order)
                self.assertEqual(self.req(method,f'/api/ciclo-ordenes/{event.pk}/',{}).status_code,405)
        def test_presupuesto_no_crea_autoriza_pendientes_despues_de_cerrar(self):
            r=self.req('post','/api/presupuestos/',{'id_orden':self.order.pk,'partidas':[{'tipo':'servicio','id_servicio':self.service.pk,'cantidad':1}]});b=r.json()
            self.assertEqual(self.op('terminar').status_code,201)
            self.assertEqual(self.req('post',f"/api/presupuestos/{b['id_presupuesto']}/emitir/",{'revision':b['revision']}).status_code,409)
            self.assertEqual(self.req('post','/api/presupuestos/',{'id_orden':self.order.pk,'partidas':[]}).status_code,409)
        def test_clave_cuerpo_actor_tipo_y_replay_tras_entregar(self):
            op=payload(self.order,'terminar');first=self.req('post','/api/ciclo-ordenes/',op);self.assertEqual(first.status_code,201)
            self.assertEqual(self.op('entregar').status_code,201)
            replay=self.req('post','/api/ciclo-ordenes/',op);self.assertEqual(replay.status_code,200);self.assertEqual(replay.json()['operacion'],first.json()['operacion'])
            self.assertEqual(self.req('post','/api/ciclo-ordenes/',{**op,'observacion':'Otra'}).status_code,409)
            self.assertEqual(self.req('post','/api/ciclo-ordenes/',payload(self.order,'entregar',clave_operacion=op['clave_operacion'])).status_code,409)
            admin=User.objects.create_user(username='otro_ciclo_'+str(self.actor.pk),password=None,is_superuser=True);self.client=client_for(admin)
            self.assertEqual(self.req('post','/api/ciclo-ordenes/',op).status_code,409)
        def test_validacion_campos_y_confirmaciones_sin_historial(self):
            for extra in [{'fecha':'2000-01-01'},{'usuario':self.actor.pk},{'estado_resultante':'Terminada'}, {'clave_operacion':str(uuid.uuid1())},
                          {'observacion':'x'*1001},{'recibe_nombre':'No corresponde'}, {'pendientes_sin_ejecutar':[{'id_partida':1,'cantidad':1,'motivo':' '}]}]:
                self.assertEqual(self.op('terminar',**extra).status_code,400)
            self.assertEqual(self.op('cancelar',recibe_nombre='Ficticio').status_code,400)
            self.assertEqual(self.op('entregar',recibe_nombre=' ').status_code,400)
            self.assertEqual(self.op('entregar',confirmar_pendientes=True).status_code,400)
            self.assertEqual(OperacionesOrden.objects.filter(id_orden=self.order).count(),0)
        def test_fallo_despues_de_salida_revierte_entrega_movimiento_y_lugar(self):
            self.inside();self.assertEqual(self.op('terminar').status_code,201);before=list(MovimientosVehiculo.objects.filter(id_orden=self.order).values())
            op=payload(self.order,'entregar');self.client.raise_request_exception=False
            with patch('taller.ciclo_service.OperacionesOrden.objects.create',side_effect=RuntimeError('Fallo ficticio')):
                self.assertEqual(self.req('post','/api/ciclo-ordenes/',op).status_code,500)
            self.assertTrue(UbicacionesVehiculo.objects.filter(id_orden=self.order,id_area=self.area).exists());self.assertEqual(list(MovimientosVehiculo.objects.filter(id_orden=self.order).values()),before)
            self.assertFalse(OperacionesOrden.objects.filter(pk=op['clave_operacion']).exists());self.assertEqual(self.req('post','/api/ciclo-ordenes/',op).status_code,201)
        def test_fallo_final_revierte_cierre_y_clave(self):
            from rest_framework.exceptions import ValidationError
            op=payload(self.order,'terminar')
            with patch('taller.ciclo_service.validar_existencias',side_effect=ValidationError('Fallo ficticio')):
                self.assertEqual(self.req('post','/api/ciclo-ordenes/',op).status_code,400)
            self.order.refresh_from_db();self.assertEqual(self.order.estado,'Pendiente')
            self.assertFalse(OperacionesOrden.objects.filter(pk=op['clave_operacion']).exists())
            self.assertEqual(self.req('post','/api/ciclo-ordenes/',op).status_code,201)

        def test_permisos_sesion_csrf_superusuario_y_guardia(self):
            reader=User.objects.create_user(username='lect_ciclo_'+str(self.actor.pk),password=None);reader.user_permissions.add(Permission.objects.get(content_type__app_label='taller',codename='view_recepciones'))
            normal=User.objects.create_user(username='normal_ciclo_'+str(self.actor.pk),password=None)
            for user in [None,reader,normal]:
                self.client=client_for(user);self.assertEqual(self.req('get',f'/api/ciclo-ordenes/?id_orden={self.order.pk}').status_code,200 if user==reader else 403)
                for kind in ['terminar','cancelar','entregar']:self.assertEqual(self.op(kind).status_code,403)
            admin=User.objects.create_user(username='admin_ciclo_'+str(self.actor.pk),password=None,is_superuser=True);self.client=client_for(admin);self.assertEqual(self.op('terminar').status_code,201)
            strict=APIClient(enforce_csrf_checks=True,HTTP_HOST='localhost');strict.force_login(self.actor);self.assertEqual(strict.post('/api/ciclo-ordenes/',payload(self.orders[1],'terminar'),format='json').status_code,403)
            self.client=client_for(self.actor)
            with override_settings(RECEPCIONES_ENABLED=False):self.assertEqual(self.op('cancelar',order=self.orders[1]).status_code,403)
            with override_settings(RECEPCIONES_ORIGINAL_DATABASE=connection.settings_dict['NAME']):self.assertEqual(self.op('cancelar',order=self.orders[1]).status_code,403)

    @contextmanager
    def committed(inside=False,charged=False,authorized=False):
        with transaction.atomic():
            lock_execution();items=fixtures();actor,_,_,orders,_,part,service,_,_,_,area=items;client=client_for(actor)
            if charged:Detalleorden.objects.create(id_orden=orders[0],id_servicio=service,cantidad=1,precio_unitario='25')
            b=budget(client,orders[0],service) if authorized else None
            if inside:assert client.post(f'/api/ordenestrabajo/{orders[0].pk}/mover/',{'accion':'mover','id_area':area.pk},format='json').status_code==201
        try:yield items,b
        finally:
            with transaction.atomic():
                lock_cycle(orders[0].pk)
                OperacionesOrden.objects.filter(id_orden__in=orders).delete()
                AplicacionesReembolso.objects.filter(id_orden__in=orders).delete();Reembolsos.objects.filter(id_orden__in=orders).delete();AnulacionesPago.objects.filter(id_orden__in=orders).delete();RegistrosCobro.objects.filter(id_orden__in=orders).delete();OperacionesCobro.objects.filter(id_orden__in=orders).delete();Pagos.objects.filter(id_orden__in=orders).delete()
                adjustments=AjustesEjecucion.objects.filter(id_orden__in=orders);MovimientosInventarioAjuste.objects.filter(ajuste__in=adjustments).delete();AjustesCargo.objects.filter(ajuste__in=adjustments).delete();adjustments.delete()
                Refaccionesorden.objects.filter(id_orden__in=orders).delete();Detalleorden.objects.filter(id_orden__in=orders).delete();EjecucionesOrden.objects.filter(id_orden__in=orders).delete()
                for b in Presupuestos.objects.filter(id_orden__in=orders).order_by('-version'):
                    DecisionesPresupuesto.objects.filter(presupuesto=b).delete();EventosPresupuesto.objects.filter(presupuesto=b).delete();PartidasPresupuesto.objects.filter(presupuesto=b).delete();b.delete()
                UbicacionesVehiculo.objects.filter(id_orden__in=orders).delete();MovimientosVehiculo.objects.filter(id_orden__in=orders).delete()
                actor,customer,car,orders,category,part,service,provider,purchase,entry,area=items
                for order in orders:order.delete()
                Mecanicos.objects.filter(pk=orders[0].id_mecanico_id).delete()
                entry.delete();purchase.delete();provider.delete();part.delete();category.delete();service.delete();area.delete();car.delete();customer.delete();actor.delete()
    class RaceTests(unittest.TestCase):
        def race(self,actor,ops):
            barrier=Barrier(len(ops))
            def worker(op):
                try:
                    verify_destination(connections['default'])
                    with connections['default'].cursor() as c:c.execute("SET lock_timeout='5s'");c.execute("SET statement_timeout='10s'")
                    client=client_for(User.objects.get(pk=actor.pk));barrier.wait(timeout=8)
                    return getattr(client,op[0])(op[1],op[2],format='json').status_code
                finally:connections['default'].close()
            with ThreadPoolExecutor(max_workers=len(ops)) as pool:
                futures=[pool.submit(worker,op) for op in ops];return [f.result(timeout=20) for f in futures]
        def test_doble_cierre_misma_y_distinta_clave(self):
            for same in [True,False]:
                with committed() as (items,_):
                    a=('post','/api/ciclo-ordenes/',payload(items[3][0],'terminar'));b=a if same else ('post',a[1],payload(items[3][0],'terminar'))
                    self.assertEqual(sorted(self.race(items[0],[a,b])),[200,201] if same else [201,409]);self.assertEqual(OperacionesOrden.objects.filter(id_orden=items[3][0]).count(),1)
        def test_terminar_frente_cancelar_un_solo_estado_auditado(self):
            with committed() as (items,_):
                ops=[('post','/api/ciclo-ordenes/',payload(items[3][0],k)) for k in ['terminar','cancelar']]
                self.assertEqual(sorted(self.race(items[0],ops)),[201,409]);self.assertEqual(OperacionesOrden.objects.filter(id_orden=items[3][0]).count(),1)
        def test_doble_entrega_no_duplica_salida(self):
            for same in [True,False]:
                with committed(inside=True) as (items,_):
                    c=client_for(items[0]);self.assertEqual(c.post('/api/ciclo-ordenes/',payload(items[3][0],'terminar'),format='json').status_code,201)
                    a=('post','/api/ciclo-ordenes/',payload(items[3][0],'entregar'));b=a if same else ('post',a[1],payload(items[3][0],'entregar'))
                    self.assertEqual(sorted(self.race(items[0],[a,b])),[200,201] if same else [201,409]);self.assertEqual(MovimientosVehiculo.objects.filter(id_orden=items[3][0],tipo='salida').count(),1);self.assertFalse(UbicacionesVehiculo.objects.filter(id_orden=items[3][0]).exists())
        def test_salida_previa_frente_entrega_solo_un_movimiento(self):
            with committed(inside=True) as (items,_):
                c=client_for(items[0]);self.assertEqual(c.post('/api/ciclo-ordenes/',payload(items[3][0],'terminar'),format='json').status_code,201)
                a=('post','/api/ciclo-ordenes/',payload(items[3][0],'entregar'));b=('post',f'/api/ordenestrabajo/{items[3][0].pk}/mover/',{'accion':'salida'})
                self.assertIn(self.race(items[0],[a,b]),[[201,201],[201,409]]);self.assertEqual(MovimientosVehiculo.objects.filter(id_orden=items[3][0],tipo='salida').count(),1)
        def test_cierre_frente_ejecucion_revalida_pendientes(self):
            with committed(authorized=True) as (items,b):
                c=client_for(items[0]);a=('post','/api/ciclo-ordenes/',close_payload(c,items[3][0]));ex=('post','/api/ejecuciones/',{'id_orden':items[3][0].pk,'id_partida':b['partidas'][0]['id_partida'],'cantidad':1,'clave_operacion':str(uuid.uuid4())})
                self.assertIn(self.race(items[0],[a,ex]),[[201,409],[409,201]])
        def test_cierre_con_saldo_frente_cobro_ambos_se_serializan(self):
            with committed(charged=True) as (items,_):
                a=('post','/api/ciclo-ordenes/',payload(items[3][0],'terminar'));b=('post','/api/pagos/',{'id_orden':items[3][0].pk,'monto':'25','metodo':'Efectivo','clave_operacion':str(uuid.uuid4())})
                self.assertEqual(self.race(items[0],[a,b]),[201,201])
        def test_cancelacion_frente_devolucion_danada_no_repone_stock(self):
            with committed() as (items,_):
                client=client_for(items[0]);order=items[3][0]
                with transaction.atomic():
                    lock_cycle(order.pk);b=budget(client,order,items[6],items[5]);e=execute(client,order,b['partidas'][1],2)
                a=('post','/api/ciclo-ordenes/',payload(order,'cancelar'))
                b=('post','/api/ajustes-ejecucion/',{'id_orden':order.pk,'id_ejecucion':e['id_ejecucion'],'cantidad':2,'tipo':'devolucion_fisica','condicion':'danada','motivo':'Daño ficticio','clave_operacion':str(uuid.uuid4())})
                self.assertIn(self.race(items[0],[a,b]),[[201,201],[409,201]])
                self.assertEqual(availability([items[5].pk])[items[5].pk],8)

        def test_entrega_frente_ingreso_otra_orden_libera_lugar_sin_duplicar_presencia(self):
            with committed(inside=True) as (items,_):
                c=client_for(items[0]);self.assertEqual(c.post('/api/ciclo-ordenes/',payload(items[3][0],'terminar'),format='json').status_code,201)
                a=('post','/api/ciclo-ordenes/',payload(items[3][0],'entregar'))
                b=('post',f'/api/ordenestrabajo/{items[3][1].pk}/mover/',{'accion':'mover','id_area':items[-1].pk})
                self.assertIn(self.race(items[0],[a,b]),[[201,201],[201,409]])
                self.assertFalse(UbicacionesVehiculo.objects.filter(id_orden=items[3][0]).exists())
                self.assertLessEqual(UbicacionesVehiculo.objects.filter(id_vehiculo=items[2]).count(),1)

        def test_entrega_frente_anulacion_revalida_saldo(self):
            with committed(charged=True,inside=True) as (items,_):
                c=client_for(items[0]);r=c.post('/api/pagos/',{'id_orden':items[3][0].pk,'monto':'25','metodo':'Efectivo','clave_operacion':str(uuid.uuid4())},format='json');p=r.json()['resultado']
                self.assertEqual(c.post('/api/ciclo-ordenes/',payload(items[3][0],'terminar'),format='json').status_code,201)
                a=('post','/api/ciclo-ordenes/',payload(items[3][0],'entregar'));b=('post','/api/anulaciones-pago/',{'id_orden':items[3][0].pk,'id_pago':p['id_pago'],'motivo':'Error ficticio','clave_operacion':str(uuid.uuid4())})
                self.assertIn(self.race(items[0],[a,b]),[[201,201],[409,201]])

    before=signature()
    try:
        suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(CycleTests),unittest.defaultTestLoader.loadTestsFromTestCase(RaceTests)])
        result=unittest.TextTestRunner(verbosity=2).run(suite);preserved=signature()==before
        print(json.dumps({'test_database_verified':True,'tests_run':result.testsRun,'passed':result.wasSuccessful(),'existing_records_preserved':preserved,'fictitious_records_removed':preserved,'concurrency_separate_connections':True}))
        return 0 if result.wasSuccessful() and preserved else 1
    finally:connections.close_all()


if __name__=='__main__':
    try:sys.exit(main())
    except Exception as exc:
        print(f'Pruebas detenidas: {type(exc).__name__}; detalles sensibles omitidos.',file=sys.stderr);sys.exit(1)
