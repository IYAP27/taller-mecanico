#!/usr/bin/env python3
"""Instalación y flujo real en pg_virtualenv; jamás usa las bases del proyecto."""
import copy
from contextlib import ExitStack
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
import uuid
from check_demo_config import demo_env

ROOT = Path(__file__).resolve().parents[1]


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--http', action='store_true', help='También sirve React y la API por HTTPS local real, sin Docker.')
    args = parser.parse_args()
    cluster = Path(os.environ.get('PG_CLUSTER_CONF_ROOT', '/no-es-un-cluster-temporal')).resolve()
    if not str(cluster).startswith('/tmp/pg_virtualenv.') or not cluster.exists():
        raise RuntimeError('Ejecutar únicamente dentro de pg_virtualenv -t.')
    pg = {key: os.environ[key] for key in ['PGHOST', 'PGPORT', 'PGUSER', 'PGPASSWORD', 'PGDATABASE']}
    from dotenv import dotenv_values
    template = dotenv_values(ROOT / 'backend/.env.demo.example')
    os.environ.update({name: value for name, value in template.items() if value is not None})
    os.environ.update(demo_env())
    sys.path.insert(0, str(ROOT / 'backend'))
    from config import settings_demo
    from django.conf import settings
    values = {key: getattr(settings_demo, key) for key in dir(settings_demo) if key.isupper()}
    values['DATABASES'] = copy.deepcopy(values['DATABASES'])
    # Excepción exclusiva del ensayo: proceso/cluster desechable, no Supabase ni bases locales.
    values['DATABASES']['default'].update(NAME=pg['PGDATABASE'], HOST=pg['PGHOST'], PORT=pg['PGPORT'], USER=pg['PGUSER'], PASSWORD=pg['PGPASSWORD'])
    values['DATABASES']['default']['OPTIONS']['sslmode'] = 'prefer'
    with TemporaryDirectory(prefix='taller-demo-storage-') as temporary, ExitStack() as cleanup:
        values['RECEPCIONES_PRIVATE_ROOT'] = Path(temporary)
        values['RECEPCIONES_OPERATIONS_ROOT'] = Path(temporary) / 'operations'
        values['STATIC_ROOT'] = Path(temporary) / 'static'
        settings.configure(**values)
        import django
        django.setup()
        from django.core.management import call_command, CommandError
        from django.db import connection
        from django.core.files.storage import storages
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.contrib.auth.models import User
        from rest_framework.test import APIClient
        from PIL import Image
        from taller.demo_environment import verify_demo_database
        from taller.recepcion_storage import PrivateReceptionStorage
        from taller.models import (Clientes, Vehiculos, Servicios, Refacciones, Mecanicos, AreasTaller,
                                  Detalleorden, Refaccionesorden, MovimientosVehiculo, UbicacionesVehiculo)
        from taller.presupuesto_service import availability

        output = StringIO()
        # Simular los roles y grants iniciales de Data API de un proyecto Supabase.
        with connection.cursor() as cursor:
            for role in ['anon', 'authenticated', 'service_role']:
                cursor.execute('CREATE ROLE ' + role + ' NOLOGIN')
            cursor.execute('ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO anon,authenticated,service_role')
            cursor.execute('ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO anon,authenticated,service_role')
            cursor.execute('ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT EXECUTE ON FUNCTIONS TO anon,authenticated,service_role')
            cursor.execute('CREATE FUNCTION public.fixture_preexistente() RETURNS integer LANGUAGE sql AS $$ SELECT 1 $$')
        try:
            call_command('bootstrap_demo', stdout=output)
            raise AssertionError('No debe instalarse sobre funciones preexistentes.')
        except CommandError:
            pass
        with connection.cursor() as cursor:
            cursor.execute('DROP FUNCTION public.fixture_preexistente()')
        call_command('bootstrap_demo', stdout=output)
        verify_demo_database()
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM pg_tables WHERE schemaname='public' AND NOT rowsecurity")
            assert cursor.fetchone()[0] == 0, 'Falta RLS en tablas de demo.'
            cursor.execute("SELECT count(*) FROM django_migrations WHERE app IN ('auth','admin','contenttypes','sessions')")
            assert cursor.fetchone()[0] > 0, 'Faltan migraciones reales de Django.'
            cursor.execute("SELECT has_table_privilege('anon','public.clientes','SELECT'), has_table_privilege('authenticated','public.auth_user','SELECT'), has_function_privilege('service_role','public.normalizar_compatibilidad(text)','EXECUTE')")
            assert cursor.fetchone() == (False, False, False), 'Data API conserva permisos sobre la aplicación.'
        try:
            call_command('bootstrap_demo', stdout=output)
            raise AssertionError('No debe reinstalarse sobre una base existente.')
        except CommandError:
            pass
        call_command('seed_demo_data', stdout=output)
        before = (Clientes.objects.count(), Vehiculos.objects.count(), Refacciones.objects.count())
        call_command('seed_demo_data', stdout=output)
        assert before == (Clientes.objects.count(), Vehiculos.objects.count(), Refacciones.objects.count())
        passwords = {}
        for role in ['recepcion', 'cobros', 'consulta']:
            passwords[role] = secrets.token_urlsafe(24)
            with patch('taller.management.commands.create_demo_user.getpass', return_value=passwords[role]), \
                 patch('taller.management.commands.create_demo_user.sys.stdin.isatty', return_value=True):
                call_command('create_demo_user', username='demo_' + role, rol=role, stdout=output)
        assert not User.objects.filter(is_staff=True).exists()
        storages._storages['recepciones'] = PrivateReceptionStorage()
        if args.http:
            from demo_http_runtime import live_demo
            APIClient = cleanup.enter_context(live_demo(ROOT, temporary))
        checks = 0

        def check(condition, message):
            nonlocal checks
            assert condition, message
            checks += 1

        def session(role):
            client = APIClient(enforce_csrf_checks=True, HTTP_HOST=settings.DEMO_DOMAIN)
            token = client.get('/api/auth/sesion/', secure=True).json()['csrfToken']
            response = client.post('/api/auth/login/', {'username': 'demo_' + role, 'password': passwords[role]}, format='json', secure=True, HTTP_X_CSRFTOKEN=token, HTTP_ORIGIN='https://' + settings.DEMO_DOMAIN)
            check(response.status_code == 200 and bool(response.cookies[settings.SESSION_COOKIE_NAME]['secure']), f'Login HTTPS de cuenta demo fallido: {response.status_code}.')
            return client

        def post(client, route, data, status=201, multipart=False):
            token = client.get('/api/auth/sesion/', secure=True).json()['csrfToken']
            r = client.post(route, data, format='multipart' if multipart else 'json', secure=True, HTTP_X_CSRFTOKEN=token, HTTP_ORIGIN='https://' + settings.DEMO_DOMAIN)
            check(r.status_code == status, f'Respuesta inesperada de {route}: {r.status_code} (esperado {status}).')
            return r.json()

        receiver, cashier, viewer = [session(role) for role in ['recepcion', 'cobros', 'consulta']]
        check(receiver.get('/api/inicio/', secure=True).json()['recibir_vehiculo']['permitido'], 'Recepción sin acceso a Inicio.')
        car, part, service = Vehiculos.objects.first(), Refacciones.objects.first(), Servicios.objects.first()
        stream = BytesIO()
        Image.new('RGB', (32, 32), 'red').save(stream, 'PNG')
        reception = post(receiver, '/api/recepciones/', {'id_vehiculo': car.pk, 'id_area': AreasTaller.objects.first().pk,
            'entregado_por': 'Persona Demo Ficticia', 'motivo': 'Demostración completa', 'kilometraje': 100,
            'combustible': '1/2', 'fotos': SimpleUploadedFile('ficticia.png', stream.getvalue(), content_type='image/png')}, multipart=True)
        order = reception['id_orden']
        photo_url = reception['fotos'][0]['contenido_url']
        for client in [viewer, cashier, APIClient(HTTP_HOST=settings.DEMO_DOMAIN)]:
            check(client.get(photo_url, secure=True).status_code == 403, 'Foto visible sin permiso.')
        photo_response = receiver.get(photo_url, secure=True)
        check(photo_response.status_code == 200, 'Foto no disponible para Recepción.')
        if args.http:
            with Image.open(BytesIO(photo_response.content)) as photo:
                check(photo.format == 'PNG' and photo.size == (32, 32), 'La respuesta HTTPS no contiene la fotografía recibida.')
            check(photo_response.headers.get('Cache-Control') == 'private, no-store', 'La fotografía no tiene caché privada.')
        search = receiver.get('/api/buscar/', {'q': car.placas.replace('-', '').lower()}, secure=True).json()['resultados']
        check(any(row['tipo'] == 'orden' and row['id'] == order for row in search), 'Buscador sin la nueva orden.')
        post(receiver, '/api/diagnosticos/', {'id_orden': order, 'descripcion': 'Hallazgo ficticio', 'trabajo_recomendado': 'Servicio y pieza ficticios'})
        post(receiver, f'/api/ordenestrabajo/{order}/asignar-mecanico/', {'id_mecanico': Mecanicos.objects.first().pk}, 200)
        budget = post(receiver, '/api/presupuestos/', {'id_orden': order, 'partidas': [
            {'tipo': 'servicio', 'id_servicio': service.pk, 'cantidad': 1}, {'tipo': 'refaccion', 'id_refaccion': part.pk, 'cantidad': 1}]})
        budget = post(receiver, f"/api/presupuestos/{budget['id_presupuesto']}/emitir/", {'revision': budget['revision']}, 200)
        budget = post(receiver, f"/api/presupuestos/{budget['id_presupuesto']}/decision/", {'revision': budget['revision'], 'decision': 'Autorizado', 'persona': 'Persona Demo Ficticia', 'medio': 'presencial'}, 200)
        check(availability([part.pk])[part.pk] == 5, 'Cotizar/autorización alteró stock.')
        for line in budget['partidas']:
            data = {'id_orden': order, 'id_partida': line['id_partida'], 'cantidad': 1, 'clave_operacion': str(uuid.uuid4())}
            post(receiver, '/api/ejecuciones/', data)
            post(receiver, '/api/ejecuciones/', data, 200)
        check(availability([part.pk])[part.pk] == 4, 'Stock descontado más de una vez.')
        check(Detalleorden.objects.filter(id_orden=order).count() == 1 and Refaccionesorden.objects.filter(id_orden=order).count() == 1, 'Cargos duplicados.')
        post(receiver, '/api/ciclo-ordenes/', {'id_orden': order, 'tipo': 'terminar', 'clave_operacion': str(uuid.uuid4())})
        payment = {'id_orden': order, 'clave_operacion': str(uuid.uuid4()), 'monto': budget['total'], 'metodo': 'Efectivo'}
        post(receiver, '/api/pagos/', payment, 403)
        post(viewer, '/api/pagos/', payment, 403)
        post(cashier, '/api/pagos/', payment)
        post(cashier, '/api/pagos/', payment, 200)
        post(receiver, '/api/ciclo-ordenes/', {'id_orden': order, 'tipo': 'entregar', 'clave_operacion': str(uuid.uuid4()), 'recibe_nombre': 'Persona Demo Ficticia'})
        check(not UbicacionesVehiculo.objects.filter(id_orden=order).exists(), 'La entrega no liberó el área.')
        check(MovimientosVehiculo.objects.filter(id_orden=order, tipo='salida').count() == 1, 'La entrega duplicó la salida.')
        reloaded = session('recepcion')
        summary = reloaded.get(f'/api/ordenestrabajo/{order}/resumen/', secure=True).json()
        check(summary['saldo_pendiente'] == '0.00' and summary['saldo_a_favor'] == '0.00', 'Saldo no liquidado tras recargar.')
        check(reloaded.get('/api/ciclo-ordenes/', {'id_orden': order}, secure=True).json()['entregada'], 'Entrega no persistida.')
        reloaded_photo = reloaded.get(photo_url, secure=True)
        check(reloaded_photo.status_code == 200, 'Foto perdida al recargar.')
        if args.http:
            check(reloaded_photo.content == photo_response.content, 'Cambió la fotografía al iniciar otra sesión.')
        connection.close()
        print(json.dumps({'isolated_postgresql_cluster': True, 'bootstrap_from_empty_verified': True,
            'duplicate_bootstrap_rejected': True, 'seed_idempotent': True, 'checks': checks,
            'full_order_flow_https_csrf': True, 'photos_local_test_double_not_supabase': True,
            'live_http_test': args.http,
            'original_and_test_databases_untouched': True}))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        import traceback
        frames = [(Path(f.filename).name, f.lineno) for f in traceback.extract_tb(exc.__traceback__)]
        print(json.dumps({'error_type': type(exc).__name__, 'location': frames,
                          'check': str(exc) if isinstance(exc, AssertionError) else 'detalles omitidos'}), file=sys.stderr)
        sys.exit(1)
