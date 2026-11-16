#!/usr/bin/env python3
"""Regla de mecánico: recepción opcional, ejecución/cierre protegidos e historial intacto."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import logging
import os
import sys
from threading import Barrier
import unittest
import uuid
from test_db_guard import test_configuration,verify_destination


def main():
    test_configuration();os.environ['DJANGO_SETTINGS_MODULE']='config.settings_test'
    import django
    django.setup()
    from django.contrib.auth.models import User,Group,Permission
    from django.db import connection,connections,transaction
    from django.utils import timezone
    from rest_framework.test import APIClient
    from psycopg import sql
    from taller.models import (Clientes,Vehiculos,Mecanicos,Ordenestrabajo,Recepciones,Servicios,Refacciones,
        Categoriasrefacciones,Proveedores,Compras,Detallecompra,Detalleorden,Refaccionesorden,
        Presupuestos,PartidasPresupuesto,DecisionesPresupuesto,EventosPresupuesto,EjecucionesOrden,
        OperacionesOrden,UbicacionesVehiculo,MovimientosVehiculo,Pagos,OperacionesCobro,RegistrosCobro)
    from taller.presupuesto_service import availability
    from taller.ciclo_service import lock_cycle
    from taller.ejecucion_service import lock_execution
    logging.disable(logging.CRITICAL)
    def signature():
        verify_destination(connection);result={}
        with connection.cursor() as c:
            c.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
            for table in [r[0] for r in c.fetchall()]:
                c.execute(sql.SQL("SELECT count(*),md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text)::text,'[]')) FROM {} t").format(sql.Identifier(table)))
                result[table]=c.fetchone()
        return result
    def client_for(actor):
        c=APIClient(HTTP_HOST='localhost');c.force_authenticate(user=actor);return c
    def fixtures():
        verify_destination(connection);nonce=uuid.uuid4().hex[:9]
        actor=User.objects.create_user(username='mecanico_fict_'+nonce,password=None);actor.groups.add(Group.objects.get(name='Recepción'))
        actor.user_permissions.add(*Permission.objects.filter(content_type__app_label='taller',content_type__model='pagos',codename__in=['view_pagos','add_pagos']))
        customer=Clientes.objects.create(nombre='Cliente Ficticio Mecánico',telefono='5550000000')
        car=Vehiculos.objects.create(id_cliente=customer,placas='M'+nonce,marca='Ficticia',modelo='Demo',anio=2020)
        mechanic=Mecanicos.objects.create(nombre='Mecánico Ficticio',telefono='5550000001',especialidad='Pruebas')
        category=Categoriasrefacciones.objects.create(nombre='Mecánico Ficticio '+nonce)
        part=Refacciones.objects.create(id_categoria=category,nombre='Pieza Ficticia',codigo='M-'+nonce,precio_venta='10',stock_minimo=0,clasificacion='universal')
        service=Servicios.objects.create(descripcion='Servicio Ficticio',costo_base='25')
        provider=Proveedores.objects.create(nombre='Proveedor Ficticio',telefono='5550000000',rfc='M'+nonce.upper())
        purchase=Compras.objects.create(id_proveedor=provider,fecha=timezone.localdate(),referencia='Ficticia '+nonce)
        entry=Detallecompra.objects.create(id_compra=purchase,id_refaccion=part,cantidad=3,costo_unitario='1')
        client=client_for(actor)
        r=client.post('/api/recepciones/',{'id_vehiculo':car.pk,'entregado_por':'Persona Ficticia','motivo':'Prueba mecánico ficticia','kilometraje':0,'combustible':'1/2'},format='json');assert r.status_code==201
        order=Ordenestrabajo.objects.get(pk=r.json()['id_orden'])
        r=client.post('/api/presupuestos/',{'id_orden':order.pk,'partidas':[{'tipo':'servicio','id_servicio':service.pk,'cantidad':1},{'tipo':'refaccion','id_refaccion':part.pk,'cantidad':1}]},format='json');assert r.status_code==201;b=r.json()
        r=client.post(f"/api/presupuestos/{b['id_presupuesto']}/emitir/",{'revision':b['revision']},format='json');assert r.status_code==200;b=r.json()
        r=client.post(f"/api/presupuestos/{b['id_presupuesto']}/decision/",{'revision':b['revision'],'decision':'Autorizado','persona':'Persona Ficticia','medio':'telefono'},format='json');assert r.status_code==200
        return actor,customer,car,mechanic,category,part,service,provider,purchase,entry,order,r.json()
    def operation(order,kind,**extra):
        data={'id_orden':order.pk,'tipo':kind,'clave_operacion':str(uuid.uuid4()),**extra}
        if kind=='cancelar':data.setdefault('motivo','Sin reparación ficticia')
        if kind=='entregar':data.setdefault('recibe_nombre','Persona Ficticia')
        return data
    def execute_payload(order,line):return {'id_orden':order.pk,'id_partida':line['id_partida'],'cantidad':1,'clave_operacion':str(uuid.uuid4())}
    class MechanicTests(unittest.TestCase):
        def setUp(self):
            verify_destination(connection);self.atomic=transaction.atomic();self.atomic.__enter__();self.addCleanup(self.rollback)
            self.items=fixtures();self.actor,self.customer,self.car,self.mechanic,self.category,self.part,self.service,self.provider,self.purchase,self.entry,self.order,self.budget=self.items;self.client=client_for(self.actor)
        def rollback(self):transaction.set_rollback(True);self.atomic.__exit__(None,None,None)
        def req(self,method,path,data=None):return getattr(self.client,method)(path,data,format='json')
        def assign(self):return self.req('post',f'/api/ordenestrabajo/{self.order.pk}/asignar-mecanico/',{'id_mecanico':self.mechanic.pk})
        def test_recepcion_y_presupuesto_permiten_mecanico_pendiente(self):
            self.assertIsNone(self.order.id_mecanico_id);self.assertEqual(self.budget['estado'],'Autorizado')
            self.assertEqual(Recepciones.objects.filter(id_orden=self.order).count(),1)
        def test_ambos_tipos_ejecucion_rechazados_sin_cargo_stock_ni_clave(self):
            for line in self.budget['partidas']:
                payload=execute_payload(self.order,line);r=self.req('post','/api/ejecuciones/',payload);self.assertEqual(r.status_code,409);self.assertIn('mecánico',str(r.data))
                self.assertFalse(EjecucionesOrden.objects.filter(clave_operacion=payload['clave_operacion']).exists())
            self.assertEqual(availability([self.part.pk])[self.part.pk],3)
            self.assertFalse(Detalleorden.objects.filter(id_orden=self.order).exists());self.assertFalse(Refaccionesorden.objects.filter(id_orden=self.order).exists())
            snap=self.req('get',f'/api/ejecuciones/?id_orden={self.order.pk}').json();self.assertFalse(snap['mecanico_asignado']);self.assertTrue(all(not p['ejecutable'] for v in snap['versiones'] for p in v['partidas']))
        def test_cierre_incluso_con_pendientes_confirmados_exige_mecanico(self):
            data=operation(self.order,'terminar',confirmar_pendientes=True,pendientes_sin_ejecutar=[{'id_partida':p['id_partida'],'cantidad':p['cantidad'],'motivo':'No realizado ficticio'} for p in self.budget['partidas']])
            self.assertEqual(self.req('post','/api/ciclo-ordenes/',data).status_code,409)
            snap=self.req('get',f'/api/ciclo-ordenes/?id_orden={self.order.pk}').json();self.assertFalse(snap['acciones']['terminar']['disponible']);self.assertIn('Asignar mecánico',snap['siguiente_paso']);self.assertFalse(OperacionesOrden.objects.filter(pk=data['clave_operacion']).exists())
        def test_asignar_no_altera_otros_datos_y_es_idempotente(self):
            original=Ordenestrabajo.objects.filter(pk=self.order.pk).values().get()
            self.assertEqual(self.assign().status_code,200);self.assertEqual(self.assign().status_code,200)
            after=Ordenestrabajo.objects.filter(pk=self.order.pk).values().get()
            self.assertEqual({k:v for k,v in after.items() if k!='id_mecanico_id'},{k:v for k,v in original.items() if k!='id_mecanico_id'});self.assertEqual(after['id_mecanico_id'],self.mechanic.pk)
        def test_tras_asignar_se_ejecuta_cierra_cobra_y_entrega(self):
            self.assertEqual(self.assign().status_code,200)
            for line in self.budget['partidas']:self.assertEqual(self.req('post','/api/ejecuciones/',execute_payload(self.order,line)).status_code,201)
            self.assertEqual(self.req('post','/api/ciclo-ordenes/',operation(self.order,'terminar')).status_code,201)
            self.assertEqual(self.req('post','/api/pagos/',{'id_orden':self.order.pk,'monto':'35','metodo':'Efectivo','clave_operacion':str(uuid.uuid4())}).status_code,201)
            self.assertEqual(self.req('post','/api/ciclo-ordenes/',operation(self.order,'entregar')).status_code,201)
            self.assertEqual(availability([self.part.pk])[self.part.pk],2);self.assertEqual(MovimientosVehiculo.objects.filter(id_orden=self.order,tipo='salida').count(),1)
        def test_clave_rechazada_se_puede_reintentar_tras_asignar_sin_duplicar(self):
            data=execute_payload(self.order,self.budget['partidas'][0]);self.assertEqual(self.req('post','/api/ejecuciones/',data).status_code,409)
            self.assertEqual(self.assign().status_code,200);first=self.req('post','/api/ejecuciones/',data);self.assertEqual(first.status_code,201)
            # Quitar el mecánico en una orden aún abierta no invalida la consulta idempotente.
            self.assertEqual(self.req('patch',f'/api/ordenestrabajo/{self.order.pk}/',{'id_mecanico':None}).status_code,200)
            replay=self.req('post','/api/ejecuciones/',data);self.assertEqual(replay.status_code,200);self.assertEqual(first.json()['ejecucion'],replay.json()['ejecucion'])
            self.assertEqual(self.req('post','/api/ejecuciones/',execute_payload(self.order,self.budget['partidas'][1])).status_code,409)
        def test_cancelar_y_entregar_sin_reparar_no_exige_mecanico(self):
            self.assertEqual(self.req('post','/api/ciclo-ordenes/',operation(self.order,'cancelar')).status_code,201)
            self.assertEqual(self.req('post','/api/ciclo-ordenes/',operation(self.order,'entregar')).status_code,201)
            self.order.refresh_from_db();self.assertIsNone(self.order.id_mecanico_id);self.assertEqual(self.order.estado,'Cancelada')
        def test_historial_entregado_sin_mecanico_no_se_asigna_retroactivamente(self):
            self.req('post','/api/ciclo-ordenes/',operation(self.order,'cancelar'));self.req('post','/api/ciclo-ordenes/',operation(self.order,'entregar'))
            before=signature()
            self.assertEqual(self.assign().status_code,409)
            self.assertEqual(self.req('patch',f'/api/ordenestrabajo/{self.order.pk}/',{'id_mecanico':self.mechanic.pk}).status_code,400)
            self.assertEqual(signature(),before)
        def test_terminada_historica_sin_mecanico_puede_entregarse_sin_rellenarlo(self):
            car=Vehiculos.objects.create(id_cliente=self.customer,placas='H'+uuid.uuid4().hex[:9],marca='Ficticia',modelo='Demo',anio=2020)
            old=Ordenestrabajo.objects.create(id_vehiculo=car,fecha=timezone.localdate(),estado='Terminada',motivo='Histórica ficticia')
            self.assertEqual(self.req('post','/api/ciclo-ordenes/',operation(old,'entregar')).status_code,201);old.refresh_from_db();self.assertIsNone(old.id_mecanico_id)
        def test_permisos_tambien_en_crud_antiguo_y_superusuario(self):
            reader=User.objects.create_user(username='lector_mec_'+str(self.actor.pk),password=None);reader.user_permissions.add(Permission.objects.get(content_type__app_label='taller',codename='view_recepciones'))
            for actor in [None,reader]:
                self.client=client_for(actor);self.assertEqual(self.assign().status_code,403)
                if actor:self.assertEqual(self.req('patch',f'/api/ordenestrabajo/{self.order.pk}/',{'id_mecanico':self.mechanic.pk}).status_code,403)
            admin=User.objects.create_user(username='admin_mec_'+str(self.actor.pk),password=None,is_superuser=True);self.client=client_for(admin);self.assertEqual(self.assign().status_code,200)
        def test_campos_invalidos_y_mecanico_inexistente(self):
            for data in [{},{'id_mecanico':None},{'id_mecanico':0},{'id_mecanico':'x'},{'id_mecanico':self.mechanic.pk,'estado':'Terminada'}]:
                self.assertEqual(self.req('post',f'/api/ordenestrabajo/{self.order.pk}/asignar-mecanico/',data).status_code,400)
            self.assertEqual(self.req('post',f'/api/ordenestrabajo/{self.order.pk}/asignar-mecanico/',{'id_mecanico':2147483647}).status_code,404)
            self.order.refresh_from_db();self.assertIsNone(self.order.id_mecanico_id)

    @contextmanager
    def committed():
        with transaction.atomic():lock_execution();items=fixtures()
        try:yield items
        finally:
            actor,customer,car,mechanic,category,part,service,provider,purchase,entry,order,b=items
            with transaction.atomic():
                lock_cycle(order.pk);OperacionesOrden.objects.filter(id_orden=order).delete()
                Detalleorden.objects.filter(id_orden=order).delete();Refaccionesorden.objects.filter(id_orden=order).delete();EjecucionesOrden.objects.filter(id_orden=order).delete()
                for budget in Presupuestos.objects.filter(id_orden=order):
                    DecisionesPresupuesto.objects.filter(presupuesto=budget).delete();EventosPresupuesto.objects.filter(presupuesto=budget).delete();PartidasPresupuesto.objects.filter(presupuesto=budget).delete();budget.delete()
                UbicacionesVehiculo.objects.filter(id_orden=order).delete();MovimientosVehiculo.objects.filter(id_orden=order).delete();Recepciones.objects.filter(id_orden=order).delete();order.delete()
                entry.delete();purchase.delete();provider.delete();part.delete();category.delete();service.delete();mechanic.delete();car.delete();customer.delete();actor.delete()
    class RaceTests(unittest.TestCase):
        def race(self,actor,ops):
            barrier=Barrier(2)
            def worker(op):
                try:
                    verify_destination(connections['default']);client=client_for(User.objects.get(pk=actor.pk));barrier.wait(timeout=8)
                    return getattr(client,op[0])(op[1],op[2],format='json').status_code
                finally:connections['default'].close()
            with ThreadPoolExecutor(max_workers=2) as pool:
                results=[pool.submit(worker,op) for op in ops];return [r.result(timeout=20) for r in results]
        def test_asignacion_frente_ejecucion_solo_si_ya_tiene_mecanico(self):
            with committed() as items:
                actor,_,_,mechanic,_,_,_,_,_,_,order,b=items
                a=('post',f'/api/ordenestrabajo/{order.pk}/asignar-mecanico/',{'id_mecanico':mechanic.pk});b=('post','/api/ejecuciones/',execute_payload(order,b['partidas'][0]))
                self.assertIn(self.race(actor,[a,b]),[[200,201],[200,409]])
        def test_asignacion_frente_cancelacion_no_rellena_orden_cerrada(self):
            with committed() as items:
                actor,_,_,mechanic,_,_,_,_,_,_,order,_=items
                a=('post',f'/api/ordenestrabajo/{order.pk}/asignar-mecanico/',{'id_mecanico':mechanic.pk});b=('post','/api/ciclo-ordenes/',operation(order,'cancelar'))
                self.assertIn(self.race(actor,[a,b]),[[200,201],[409,201]])

    before=signature()
    try:
        suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(MechanicTests),unittest.defaultTestLoader.loadTestsFromTestCase(RaceTests)])
        result=unittest.TextTestRunner(verbosity=2).run(suite);preserved=signature()==before
        print(json.dumps({'test_database_verified':True,'tests_run':result.testsRun,'passed':result.wasSuccessful(),'existing_records_preserved':preserved,'fictitious_records_removed':preserved,'concurrency_separate_connections':True}))
        return 0 if result.wasSuccessful() and preserved else 1
    finally:connections.close_all()


if __name__=='__main__':
    try:sys.exit(main())
    except Exception as exc:
        print(f'Pruebas detenidas: {type(exc).__name__}; detalles sensibles omitidos.',file=sys.stderr);sys.exit(1)
