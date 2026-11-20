#!/usr/bin/env python3
"""Solo PostgreSQL temporal: simulación, idempotencia, preservación, rollback y concurrencia."""
import json,uuid,unittest
from io import StringIO
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import patch
from test_db_guard import test_configuration,verify_destination,reset_fixture_database

def main():
    test_configuration()
    from django.conf import settings
    from django.contrib.auth.models import User
    from django.core.management import call_command
    from django.core.management.base import CommandError
    from django.db import connection,connections
    from django.test import override_settings
    from rest_framework.test import APIClient
    from taller.models import Clientes,Vehiculos
    from psycopg import sql
    def ejecutar(*args):
        out=StringIO();call_command('completar_demo',*args,stdout=out);return json.loads(out.getvalue())
    def snapshot(excluir=()):
        verify_destination(connection)
        with connection.cursor() as c:
            c.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
            tablas=[r[0] for r in c.fetchall() if r[0] not in excluir]
            result={}
            for tabla in tablas:
                c.execute(sql.SQL("SELECT count(*),md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text)::text,'[]')) FROM {} t").format(sql.Identifier(tabla)))
                result[tabla]=c.fetchone()
            return result
    class Tests(unittest.TestCase):
        def setUp(self):verify_destination(connection);reset_fixture_database()
        def poblar(self,cantidad_clientes,cantidad_vehiculos):
            verify_destination(connection)
            clientes=[Clientes.objects.create(nombre='HISTORICO FICTICIO '+str(i),telefono='NO CONTACTAR') for i in range(cantidad_clientes)]
            for i in range(cantidad_vehiculos):Vehiculos.objects.create(id_cliente=clientes[i%len(clientes)],placas=f'HIST-{i:04d}',marca='Ficticia',modelo='Histórico',anio=2020)
        def test_vacia_simular_aplicar_repetir_y_sin_otros_cambios(self):
            antes=snapshot();plan=ejecutar();self.assertEqual(plan['faltantes'],{'clientes':50,'vehiculos':50});self.assertEqual(snapshot(),antes)
            otros=snapshot(['clientes','vehiculos']);r=ejecutar('--aplicar');self.assertEqual(r['finales'],{'clientes':50,'vehiculos':50});self.assertGreater(r['clientes_con_varios_vehiculos_nuevos'],0)
            self.assertEqual(snapshot(['clientes','vehiculos']),otros)
            completo=snapshot();self.assertEqual(ejecutar('--aplicar')['creados'],{'clientes':0,'vehiculos':0});self.assertEqual(snapshot(),completo)
            self.assertEqual(Vehiculos.objects.values('placas').distinct().count(),50)
            self.assertFalse(Clientes.objects.exclude(rfc__isnull=True).exists())
            self.assertFalse(Clientes.objects.exclude(correo__endswith='@example.invalid').exists())
            self.assertFalse(Vehiculos.objects.filter(id_cliente__isnull=True).exists())
        def test_parcial_conserva_todos_los_valores_anteriores(self):
            self.poblar(10,13)
            clientes=list(Clientes.objects.order_by('pk').values());autos=list(Vehiculos.objects.order_by('pk').values())
            ids_c=[c['id_cliente'] for c in clientes];ids_v=[v['id_vehiculo'] for v in autos]
            plan=ejecutar('--simular');self.assertEqual(plan['faltantes'],{'clientes':40,'vehiculos':37})
            r=ejecutar('--aplicar');self.assertEqual(r['creados'],plan['faltantes'])
            self.assertEqual(list(Clientes.objects.filter(pk__in=ids_c).order_by('pk').values()),clientes)
            self.assertEqual(list(Vehiculos.objects.filter(pk__in=ids_v).order_by('pk').values()),autos)
            self.assertEqual(ejecutar('--aplicar')['creados'],{'clientes':0,'vehiculos':0})
        def test_superior_al_minimo_no_cambia_nada(self):
            self.poblar(53,57);antes=snapshot();self.assertEqual(ejecutar('--aplicar')['creados'],{'clientes':0,'vehiculos':0});self.assertEqual(snapshot(),antes)
        def test_faltantes_independientes(self):
            for clientes,vehiculos,esperado in [(52,3,{'clientes':0,'vehiculos':47}),(4,52,{'clientes':46,'vehiculos':0})]:
                reset_fixture_database();self.poblar(clientes,vehiculos)
                self.assertEqual(ejecutar('--aplicar')['creados'],esperado)
        def test_identidad_incorrecta_y_error_revierten_sin_secretos(self):
            antes=snapshot()
            with override_settings(TALLER_DEMO_ID=str(uuid.uuid4())):
                with self.assertRaises(CommandError):ejecutar('--aplicar')
            self.assertEqual(snapshot(),antes)
            with patch('taller.management.commands.completar_demo.crear_vehiculo',side_effect=RuntimeError('SECRETO_FICTICIO_NO_PUBLICAR')):
                with self.assertRaises(CommandError) as err:ejecutar('--aplicar')
                self.assertNotIn('SECRETO_FICTICIO',str(err.exception))
            self.assertEqual(snapshot(),antes)
        def test_concurrencia_no_sobrepuebla(self):
            barrier=Barrier(2)
            def work(_):
                connections.close_all()
                try:barrier.wait(timeout=10);return ejecutar('--aplicar')['creados']
                finally:connections.close_all()
            with ThreadPoolExecutor(max_workers=2) as pool:resultados=list(pool.map(work,[0,1]))
            self.assertEqual(sum(r['clientes'] for r in resultados),50);self.assertEqual(sum(r['vehiculos'] for r in resultados),50)
        def test_colision_de_placa_ignora_mayusculas_y_regenera(self):
            self.poblar(50,49)
            Vehiculos.objects.filter(pk=Vehiculos.objects.order_by('pk').first().pk).update(placas='demo-aaaaaaaaaa')
            with patch('taller.management.commands.completar_demo.uuid.uuid4',side_effect=[SimpleNamespace(hex='a'*32),SimpleNamespace(hex='b'*32)]):
                self.assertEqual(ejecutar('--aplicar')['creados'],{'clientes':0,'vehiculos':1})
            self.assertEqual(Vehiculos.objects.filter(placas__iexact='DEMO-AAAAAAAAAA').count(),1)
            self.assertTrue(Vehiculos.objects.filter(placas='DEMO-BBBBBBBBBB').exists())
        def test_api_selectores_y_colecciones_completas(self):
            ejecutar('--aplicar')
            user=User.objects.create_superuser(username='FICTICIO_VERIFICACION_DEMO',password=None)
            api=APIClient(HTTP_HOST='localhost');api.force_authenticate(user=user)
            clientes=api.get('/api/clientes/');autos=api.get('/api/vehiculos/')
            self.assertEqual(clientes.status_code,200);self.assertEqual(autos.status_code,200)
            self.assertEqual(len(clientes.json()),50);self.assertEqual(len(autos.json()),50)
            self.assertTrue(all(v['id_cliente'] in {c['id_cliente'] for c in clientes.json()} for v in autos.json()))
    result=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    verify_destination(connection);reset_fixture_database()
    print(json.dumps({'tests_run':result.testsRun,'ok':result.wasSuccessful()}))
    if not result.wasSuccessful():raise SystemExit(1)
if __name__=='__main__':main()
