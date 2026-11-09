#!/usr/bin/env python3
"""Compatibilidad y regresión de stock en .env.pruebas; fixtures ficticias limpiadas."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import logging
import os
import sys
from threading import Barrier
import unittest
import uuid
from test_db_guard import test_configuration, verify_destination


def main():
    test_configuration()
    os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings_test'
    import django
    django.setup()
    from django.contrib.auth.models import User
    from django.db import connection, connections, transaction, IntegrityError
    from django.test import override_settings
    from django.utils import timezone
    from rest_framework.test import APIClient
    from psycopg import sql
    from taller.models import (Clientes, Vehiculos, Ordenestrabajo, Categoriasrefacciones,
        Refacciones, AplicacionesRefaccion, Refaccionesorden, Proveedores, Compras,
        Detallecompra, ValidacionesCompatibilidad)
    from taller.compatibilidad import evaluar, lock_compatibilidad
    logging.disable(logging.CRITICAL)

    def snapshot():
        verify_destination(connection)
        tables = ['clientes','vehiculos','ordenestrabajo','refacciones','categoriasrefacciones',
            'aplicacionesrefaccion','validacionescompatibilidad','refaccionesorden','proveedores',
            'compras','detallecompra','pagos','recepciones','fotosrecepcion','areastaller',
            'ubicacionesvehiculo','movimientosvehiculo','auth_user','django_session']
        result = {}
        for name in tables:
            with connection.cursor() as c:
                c.execute(sql.SQL("SELECT count(*),md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text)::text,'[]')) FROM {} t").format(sql.Identifier(name)))
                result[name] = c.fetchone()
        return result

    def fixtures(stock=10):
        verify_destination(connection)
        nonce = uuid.uuid4().hex[:9]
        actor = User.objects.create_user(username='compat_fict_'+nonce,password=None)
        customer = Clientes.objects.create(nombre='Cliente Ficticio Compatibilidad',telefono='5550000000')
        car = Vehiculos.objects.create(id_cliente=customer,placas='K'+nonce,marca=' Marca   Ficticia ',modelo=' MODELO  Demo ',anio=2020)
        orders = [Ordenestrabajo.objects.create(id_vehiculo=car,fecha=timezone.localdate(),motivo='Prueba ficticia',estado='Pendiente') for _ in range(2)]
        category = Categoriasrefacciones.objects.create(nombre='Ficticia '+nonce)
        part = Refacciones.objects.create(id_categoria=category,nombre='Refacción ficticia',codigo='FICT-'+nonce,precio_venta='100.00',stock_minimo=0)
        provider = Proveedores.objects.create(nombre='Proveedor Ficticio',telefono='5550000000',rfc='F'+nonce.upper())
        purchase = Compras.objects.create(id_proveedor=provider,fecha=timezone.localdate(),referencia='Ficticia '+nonce)
        entry = Detallecompra.objects.create(id_compra=purchase,id_refaccion=part,cantidad=stock,costo_unitario='50.00')
        return actor,customer,car,orders,category,part,provider,purchase,entry

    def application(**extra):
        return {'marca':'marca ficticia','modelo':'modelo demo','anio_inicial':2018,'anio_final':2022,'motorizacion':'',**extra}

    class CompatibilityTests(unittest.TestCase):
        def setUp(self):
            verify_destination(connection)
            self.atomic=transaction.atomic(); self.atomic.__enter__(); self.addCleanup(self.rollback)
            (self.actor,self.customer,self.car,self.orders,self.category,self.part,self.provider,self.purchase,self.entry)=fixtures()
            self.client=APIClient(HTTP_HOST='localhost');self.client.force_authenticate(user=self.actor)

        def rollback(self):
            transaction.set_rollback(True);self.atomic.__exit__(None,None,None)

        def req(self,method,url,data=None):
            verify_destination(connection)
            return getattr(self.client,method)(url,data,format='json')

        def catalog(self,classification='especifica',apps=None):
            response=self.req('patch',f'/api/refacciones/{self.part.pk}/',{'clasificacion':classification,'aplicaciones':([application()] if apps is None and classification=='especifica' else apps or [])})
            self.assertEqual(response.status_code,200)
            self.part.refresh_from_db()
            return response.json()

        def assign(self,**extra):
            return self.req('post','/api/refaccionesorden/',{'id_orden':self.orders[0].pk,'id_refaccion':self.part.pk,'cantidad':1,'precio_unitario':'100.00',**extra})

        def test_anteriores_sin_clasificar_sin_inventar_evaluacion(self):
            self.assertEqual(self.part.clasificacion,'sin_clasificar')
            legacy=Refaccionesorden.objects.create(id_orden=self.orders[0],id_refaccion=self.part,cantidad=1,precio_unitario='80.00')
            before=list(Refaccionesorden.objects.filter(pk=legacy.pk).values())
            result=self.req('get',f'/api/refaccionesorden/{legacy.pk}/').json()
            self.assertEqual(result['historial_compatibilidad'],[])
            self.assertEqual(evaluar(self.part,self.car)['estado'],'por_verificar')
            self.catalog('universal')
            self.assertEqual(self.req('get',f'/api/refaccionesorden/{legacy.pk}/').json()['historial_compatibilidad'],[])
            self.assertEqual(list(Refaccionesorden.objects.filter(pk=legacy.pk).values()),before)
            self.assertFalse(Refacciones._meta.managed or AplicacionesRefaccion._meta.managed or ValidacionesCompatibilidad._meta.managed)

        def test_universal_nota_sin_deducir_por_nombre(self):
            data=self.catalog('universal')
            self.assertEqual(data['aplicaciones'],[])
            response=self.assign();self.assertEqual(response.status_code,201)
            saved=response.json()['historial_compatibilidad'][0]
            self.assertEqual(saved['estado'],'compatible')
            self.assertIn('especificaciones',saved['evidencia']['resultado']['motivo'])
            self.assertFalse(saved['evidencia']['confirmacion_explicita'])

        def test_especifica_varias_aplicaciones_y_normalizacion(self):
            data=self.catalog(apps=[application(marca='   mArCa   ficticia ',modelo=' modelo    demo '),application(marca='Otra',modelo='Otro',anio_inicial=2000,anio_final=2005)])
            self.assertEqual(len(data['aplicaciones']),2)
            self.assertEqual(data['aplicaciones'][0]['marca'],'MARCA FICTICIA')
            self.assertEqual(evaluar(self.part,self.car)['estado'],'compatible')
            self.assertEqual(self.assign().status_code,201)
            self.car.refresh_from_db();self.assertEqual(self.car.marca,' Marca   Ficticia ')

        def test_limites_inclusivos_anios_y_fuera_de_rango(self):
            self.catalog()
            for year,state in [(2017,'incompatible'),(2018,'compatible'),(2022,'compatible'),(2023,'incompatible')]:
                self.car.anio=year
                self.assertEqual(evaluar(self.part,self.car)['estado'],state)

        def test_marca_modelo_incompatibles(self):
            self.catalog()
            for field in ['marca','modelo']:
                with self.subTest(field=field):
                    value=getattr(self.car,field);setattr(self.car,field,'Otra ficticia')
                    self.assertEqual(evaluar(self.part,self.car)['estado'],'incompatible')
                    setattr(self.car,field,value)

        def test_motor_desconocido_coincidente_distinto_y_aplicacion_abierta(self):
            self.catalog(apps=[application(motorizacion=' 1.6   Turbo ')])
            self.assertEqual(evaluar(self.part,self.car)['estado'],'por_verificar')
            self.car.motorizacion='1.6 turbo';self.assertEqual(evaluar(self.part,self.car)['estado'],'compatible')
            self.car.motorizacion='2.0';self.assertEqual(evaluar(self.part,self.car)['estado'],'incompatible')
            self.catalog(apps=[application(motorizacion='1.6 Turbo'),application()])
            self.assertEqual(evaluar(self.part,self.car)['estado'],'compatible')

        def test_datos_insuficientes_y_sin_aplicaciones(self):
            self.catalog()
            for field,value in [('marca','  '),('modelo',''),('anio',None)]:
                old=getattr(self.car,field);setattr(self.car,field,value)
                self.assertEqual(evaluar(self.part,self.car)['estado'],'por_verificar');setattr(self.car,field,old)
            self.catalog(apps=[]);self.assertEqual(evaluar(self.part,self.car)['estado'],'por_verificar')

        def test_rechazo_confirmado_no_admite_override(self):
            self.catalog(apps=[application(modelo='Otro Modelo')])
            response=self.assign(confirmar_compatibilidad=True,observacion_compatibilidad='Intento ficticio')
            self.assertEqual(response.status_code,400)
            self.assertFalse(Refaccionesorden.objects.filter(id_refaccion=self.part).exists())
            self.assertFalse(ValidacionesCompatibilidad.objects.filter(id_refaccion=self.part).exists())

        def test_por_verificar_exige_confirmacion_y_observacion_frescas(self):
            for values in [{},{'confirmar_compatibilidad':True},{'observacion_compatibilidad':'Revisión ficticia'}, {'confirmar_compatibilidad':True,'observacion_compatibilidad':'   '}]:
                self.assertEqual(self.assign(**values).status_code,400)
            response=self.assign(confirmar_compatibilidad=True,observacion_compatibilidad='Verificado en ficha ficticia')
            self.assertEqual(response.status_code,201)
            item=response.json();event=item['historial_compatibilidad'][0]
            self.assertEqual(event['estado'],'por_verificar');self.assertEqual(event['usuario'],self.actor.pk)
            self.assertTrue(event['evidencia']['confirmacion_explicita'])
            self.assertEqual(self.req('patch',f"/api/refaccionesorden/{item['id_refaccion_orden']}/",{'cantidad':2}).status_code,400)
            self.assertEqual(Refaccionesorden.objects.get(pk=item['id_refaccion_orden']).cantidad,1)

        def test_actualizar_cambia_pieza_y_revalida_incluso_patch(self):
            self.catalog('universal');detail=self.assign().json()
            incompatible=Refacciones.objects.create(id_categoria=self.category,nombre='Ficticia incompatible',codigo='OTRA-'+str(self.part.pk),precio_venta='9.00',stock_minimo=0,clasificacion='especifica')
            AplicacionesRefaccion.objects.create(id_refaccion=incompatible,**application(modelo='Otro'))
            self.assertEqual(self.req('patch',f"/api/refaccionesorden/{detail['id_refaccion_orden']}/",{'id_refaccion':incompatible.pk}).status_code,400)
            self.assertEqual(Refaccionesorden.objects.get(pk=detail['id_refaccion_orden']).id_refaccion_id,self.part.pk)

        def test_historial_inmutable_ante_catalogo_y_ediciones(self):
            self.catalog();detail=self.assign().json();original=detail['historial_compatibilidad'][0]
            self.catalog('sin_clasificar')
            url=f"/api/refaccionesorden/{detail['id_refaccion_orden']}/"
            self.assertEqual(self.req('get',url).json()['historial_compatibilidad'],[original])
            updated=self.req('patch',url,{'precio_unitario':'95.00','confirmar_compatibilidad':True,'observacion_compatibilidad':'Revisado de nuevo ficticio','historial_compatibilidad':[{'estado':'compatible','usuario':0}]})
            self.assertEqual(updated.status_code,200)
            history=updated.json()['historial_compatibilidad'];self.assertEqual(len(history),2)
            self.assertEqual(history[-1],original);self.assertEqual(history[0]['estado'],'por_verificar')
            self.assertEqual(self.req('delete',url).status_code,204)
            events=ValidacionesCompatibilidad.objects.filter(detalle_original=detail['id_refaccion_orden'])
            self.assertEqual(events.count(),2);self.assertTrue(all(e.detalle_id is None for e in events))

        def test_rangos_duplicados_y_patch_incompleto_son_400_atomicos(self):
            for apps in [[application(anio_final=2010)],[application(anio_inicial=1800)],
                         [application(),application(marca=' MARCA  FICTICIA ')],
                         [application(marca=' ')],[{'marca':'Ficticia'}]]:
                response=self.req('patch',f'/api/refacciones/{self.part.pk}/',{'clasificacion':'especifica','aplicaciones':apps})
                self.assertEqual(response.status_code,400)
                self.part.refresh_from_db();self.assertEqual(self.part.clasificacion,'sin_clasificar')
            self.catalog();self.assertEqual(self.req('patch',f'/api/refacciones/{self.part.pk}/',{'clasificacion':'universal'}).status_code,400)

        def test_sql_rechaza_rangos_y_duplicados_normalizados(self):
            self.catalog()
            for attrs in [application(marca='  marca    ficticia '),application(anio_final=1900)]:
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        verify_destination(connection);AplicacionesRefaccion.objects.create(id_refaccion=self.part,**attrs)

        def test_filtrado_api_vehiculo_e_inventario_sin_cambiar_calculo(self):
            self.catalog('universal')
            for choice in ['todas','compatibles','universales']:
                response=self.req('get',f'/api/refacciones/para-orden/?id_orden={self.orders[0].pk}&filtro={choice}')
                self.assertEqual(response.status_code,200)
                self.assertIn(self.part.pk,[r['id_refaccion'] for r in response.json()['refacciones']])
                self.assertEqual(response.json()['vehiculo']['id_vehiculo'],self.car.pk)
            self.catalog('sin_clasificar')
            data=self.req('get',f'/api/refacciones/para-orden/?id_orden={self.orders[0].pk}&filtro=compatibles').json()
            self.assertNotIn(self.part.pk,[r['id_refaccion'] for r in data['refacciones']])
            row=next(r for r in self.req('get','/api/refacciones/inventario/').json() if r['id_refaccion']==self.part.pk)
            self.assertEqual((row['entradas_compras'],row['unidades_asignadas'],row['disponible']),(10,0,10))
            self.assertEqual(row['clasificacion'],'sin_clasificar')
            for query in ['id_orden=abc','id_orden=-1',f'id_orden={self.orders[0].pk}&filtro=otro']:
                self.assertEqual(self.req('get','/api/refacciones/para-orden/?'+query).status_code,400)

        def test_vehiculo_motor_opcional_no_sobrescribe_marca_modelo(self):
            result=self.req('patch',f'/api/vehiculos/{self.car.pk}/',{'motorizacion':'1.6 Turbo'})
            self.assertEqual(result.status_code,200);self.car.refresh_from_db()
            self.assertEqual((self.car.marca,self.car.modelo),(' Marca   Ficticia ',' MODELO  Demo '))
            self.assertEqual(self.req('patch',f'/api/vehiculos/{self.car.pk}/',{'motorizacion':''}).status_code,200)

        def test_stock_insuficiente_revierte_detalle_y_evidencia(self):
            self.catalog('universal')
            self.assertEqual(self.assign(cantidad=11).status_code,400)
            self.assertFalse(Refaccionesorden.objects.filter(id_refaccion=self.part).exists())
            self.assertFalse(ValidacionesCompatibilidad.objects.filter(id_refaccion=self.part).exists())
            detail=self.assign(cantidad=10).json();url=f"/api/refaccionesorden/{detail['id_refaccion_orden']}/"
            self.assertEqual(self.req('patch',url,{'cantidad':11}).status_code,400)
            self.assertEqual(Refaccionesorden.objects.get(pk=detail['id_refaccion_orden']).cantidad,10)
            self.assertEqual(ValidacionesCompatibilidad.objects.filter(id_refaccion=self.part).count(),1)
            self.assertEqual(self.req('patch',f'/api/detallecompra/{self.entry.pk}/',{'cantidad':9}).status_code,400)
            self.entry.refresh_from_db();self.assertEqual(self.entry.cantidad,10)
            self.assertEqual(self.req('delete',f'/api/detallecompra/{self.entry.pk}/').status_code,400)
            self.assertTrue(Detallecompra.objects.filter(pk=self.entry.pk).exists())

        def test_cancelar_y_reactivar_conserva_regla_stock(self):
            self.catalog('universal');self.assign(cantidad=10)
            self.assertEqual(self.req('patch',f'/api/ordenestrabajo/{self.orders[0].pk}/',{'estado':'Cancelada'}).status_code,200)
            self.assertEqual(self.assign(id_orden=self.orders[1].pk,cantidad=10).status_code,201)
            self.assertEqual(self.req('patch',f'/api/ordenestrabajo/{self.orders[0].pk}/',{'estado':'Pendiente'}).status_code,400)
            self.orders[0].refresh_from_db();self.assertEqual(self.orders[0].estado,'Cancelada')

        def test_permisos_existentes_autenticacion_y_csrf_en_api(self):
            self.client.force_authenticate(user=None)
            for method,url,data in [('get','/api/refacciones/',None),('patch',f'/api/refacciones/{self.part.pk}/',{'clasificacion':'universal'}),('get',f'/api/refacciones/para-orden/?id_orden={self.orders[0].pk}',None),('post','/api/refaccionesorden/',{})]:
                self.assertEqual(self.req(method,url,data).status_code,403)
            self.client.force_authenticate(user=self.actor)
            self.assertEqual(self.req('get','/api/refacciones/').status_code,200)
            # El permiso previo del catálogo es IsAuthenticated, sin exigir el rol Recepción.
            self.assertEqual(self.req('patch',f'/api/refacciones/{self.part.pk}/',{'clasificacion':'universal'}).status_code,200)
            strict=APIClient(enforce_csrf_checks=True,HTTP_HOST='localhost');strict.force_login(self.actor)
            self.assertEqual(strict.patch(f'/api/refacciones/{self.part.pk}/',{'clasificacion':'universal'},format='json').status_code,403)

        def test_guarda_destino_impide_escritura_con_settings_no_pruebas(self):
            with override_settings(RECEPCIONES_ENABLED=False):
                self.assertEqual(self.req('patch',f'/api/refacciones/{self.part.pk}/',{'clasificacion':'universal'}).status_code,403)
            self.part.refresh_from_db();self.assertEqual(self.part.clasificacion,'sin_clasificar')

    @contextmanager
    def committed():
        with transaction.atomic():
            lock_compatibilidad();items=fixtures(stock=1)
            actor,customer,car,orders,category,part,provider,purchase,entry=items
            part.clasificacion='universal';part.save(update_fields=['clasificacion'])
        try:
            yield items
        finally:
            with transaction.atomic():
                verify_destination(connection)
                with connection.cursor() as c:c.execute('SELECT pg_advisory_xact_lock(74201,1)')
                lock_compatibilidad()
                ValidacionesCompatibilidad.objects.filter(id_orden__in=orders).delete()
                Refaccionesorden.objects.filter(id_orden__in=orders).delete()
                entry.delete();purchase.delete();provider.delete();part.delete();category.delete()
                for order in orders:order.delete()
                car.delete();customer.delete();actor.delete()

    class RaceTests(unittest.TestCase):
        def race(self,actor,operations):
            barrier=Barrier(2)
            def worker(operation):
                try:
                    verify_destination(connections['default'])
                    with connections['default'].cursor() as c:
                        c.execute("SET lock_timeout='5s'");c.execute("SET statement_timeout='10s'")
                    client=APIClient(HTTP_HOST='localhost');client.force_authenticate(user=User.objects.get(pk=actor.pk))
                    barrier.wait(timeout=8)
                    method,url,data=operation
                    return getattr(client,method)(url,data,format='json').status_code
                finally:connections['default'].close()
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures=[pool.submit(worker,op) for op in operations]
                return [f.result(timeout=20) for f in futures]

        def test_ultimo_stock_una_sola_asignacion_y_evidencia(self):
            with committed() as items:
                actor,_,_,orders,_,part,*_=items
                result=self.race(actor,[('post','/api/refaccionesorden/',{'id_orden':order.pk,'id_refaccion':part.pk,'cantidad':1,'precio_unitario':'100.00'}) for order in orders])
                self.assertEqual(sorted(result),[201,400])
                self.assertEqual(Refaccionesorden.objects.filter(id_refaccion=part).count(),1)
                self.assertEqual(ValidacionesCompatibilidad.objects.filter(id_refaccion=part).count(),1)

        def test_reclasificacion_concurrente_no_usa_catalogo_obsoleto(self):
            with committed() as items:
                actor,_,_,orders,_,part,*_=items
                result=self.race(actor,[('patch',f'/api/refacciones/{part.pk}/',{'clasificacion':'especifica','aplicaciones':[application(modelo='Otro')]}),('post','/api/refaccionesorden/',{'id_orden':orders[0].pk,'id_refaccion':part.pk,'cantidad':1,'precio_unitario':'100.00'})])
                self.assertIn(result,[[200,201],[200,400]])
                for event in ValidacionesCompatibilidad.objects.filter(id_refaccion=part):
                    self.assertEqual(event.evidencia['refaccion']['clasificacion'],'universal')
                    self.assertEqual(event.estado,'compatible')

    before=snapshot()
    try:
        suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(CompatibilityTests),unittest.defaultTestLoader.loadTestsFromTestCase(RaceTests)])
        result=unittest.TextTestRunner(verbosity=2).run(suite)
        preserved=snapshot()==before
        print(json.dumps({'test_database_verified':True,'tests_run':result.testsRun,'passed':result.wasSuccessful(),'existing_records_preserved':preserved,'concurrency_separate_connections':True,'fictitious_records_removed':preserved}))
        return 0 if preserved and result.wasSuccessful() else 1
    finally:connections.close_all()


if __name__=='__main__':
    try:sys.exit(main())
    except Exception as exc:
        print(f'Pruebas detenidas: {type(exc).__name__}; detalles sensibles omitidos.',file=sys.stderr)
        sys.exit(1)
