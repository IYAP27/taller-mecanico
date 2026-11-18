#!/usr/bin/env python3
"""Catálogo y comparación en PostgreSQL aislado; ejecución/stock se comprueban en check_ejecucion.py."""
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
            'ejecucionesorden','aplicacionesrefaccion','validacionescompatibilidad','refaccionesorden','proveedores',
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
            result=evaluar(self.part,self.car)
            self.assertEqual(result['estado'],'compatible')
            self.assertIn('especificaciones',result['motivo'])

        def test_especifica_varias_aplicaciones_y_normalizacion(self):
            data=self.catalog(apps=[application(marca='   mArCa   ficticia ',modelo=' modelo    demo '),application(marca='Otra',modelo='Otro',anio_inicial=2000,anio_final=2005)])
            self.assertEqual(len(data['aplicaciones']),2)
            self.assertEqual(data['aplicaciones'][0]['marca'],'MARCA FICTICIA')
            self.assertEqual(evaluar(self.part,self.car)['estado'],'compatible')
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

    before=snapshot()
    try:
        suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(CompatibilityTests)])
        result=unittest.TextTestRunner(verbosity=2).run(suite)
        preserved=snapshot()==before
        print(json.dumps({'test_database_verified':True,'tests_run':result.testsRun,'passed':result.wasSuccessful(),'existing_records_preserved':preserved,'execution_concurrency_checked_in':'scripts/check_ejecucion.py','fictitious_records_removed':preserved}))
        return 0 if preserved and result.wasSuccessful() else 1
    finally:connections.close_all()


if __name__=='__main__':
    try:sys.exit(main())
    except Exception as exc:
        print(f'Pruebas detenidas: {type(exc).__name__}; detalles sensibles omitidos.',file=sys.stderr)
        sys.exit(1)
