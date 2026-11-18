#!/usr/bin/env python3
"""Configuración HTTPS y contrato Storage con respuestas simuladas; sin red ni BD."""
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import secrets
import sys
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))


def test_environment():
    return {'TALLER_DEMO_ENABLED': 'true', 'TALLER_DEMO_ID': str(uuid.uuid4()),
            'DJANGO_SECRET_KEY': secrets.token_urlsafe(64), 'DEMO_DOMAIN': 'demo.example.invalid',
            'DEMO_DB_HOST': 'database.example.invalid', 'DEMO_DB_NAME': 'postgres', 'DEMO_DB_PORT': '5432',
            'DEMO_DB_USER': 'demo_ficticio', 'DEMO_DB_PASSWORD': 'not-a-real-password',
            'SUPABASE_URL': 'https://storage.example.invalid', 'SUPABASE_STORAGE_KEY': 'sb_secret_ficticia_no_valida',
            'SUPABASE_STORAGE_BUCKET': 'taller-demo-fotos', 'DJANGO_SETTINGS_MODULE': 'config.settings_demo',
            'DJANGO_DEMO_ENV_FILE': ''}


def main():
    os.environ.update(test_environment())
    import django
    django.setup()
    from django.conf import settings
    from django.core.management import call_command
    from django.core.exceptions import SuspiciousFileOperation
    from django.test import Client
    from taller.supabase_storage import SupabasePrivateStorage
    from taller.demo_environment import verify_demo_database
    from rest_framework.exceptions import PermissionDenied

    key = 'recepciones/1/' + 'a' * 32 + '.png'

    class ConfigTests(unittest.TestCase):
        def test_check_deploy(self):
            from django.core.checks import run_checks
            issues = run_checks(include_deployment_checks=True)
            # Demo temporal: no inscribir el dominio en listas permanentes de precarga HSTS.
            self.assertEqual({issue.id for issue in issues}, {'security.W021'})
            call_command('check', deploy=True, fail_level='ERROR', stdout=StringIO(), stderr=StringIO())
            self.assertFalse(settings.DEBUG)
            self.assertTrue(settings.SESSION_COOKIE_SECURE and settings.CSRF_COOKIE_SECURE)
            self.assertEqual(settings.CSRF_TRUSTED_ORIGINS, ['https://demo.example.invalid'])

        def test_https_csrf_registro_y_fotos_anonimas(self):
            c = Client(enforce_csrf_checks=True, HTTP_HOST='demo.example.invalid')
            self.assertEqual(c.get('/api/auth/sesion/').status_code, 301)
            r = c.get('/api/auth/sesion/', secure=True)
            self.assertEqual(r.status_code, 200)
            self.assertFalse(r.json()['registro_publico'])
            csrf = r.json()['csrfToken']
            self.assertTrue(r.cookies[settings.CSRF_COOKIE_NAME]['secure'])
            self.assertTrue(r.cookies[settings.CSRF_COOKIE_NAME]['httponly'])
            self.assertEqual(c.post('/api/auth/login/', '{}', content_type='application/json', secure=True).status_code, 403)
            self.assertEqual(c.post('/api/auth/login/', '{}', content_type='application/json', secure=True,
                HTTP_X_CSRFTOKEN=csrf, HTTP_ORIGIN='https://otro.example.invalid').status_code, 403)
            self.assertEqual(c.post('/api/auth/registro/', '{}', content_type='application/json', secure=True,
                HTTP_X_CSRFTOKEN=csrf, HTTP_ORIGIN='https://demo.example.invalid').status_code, 403)
            with patch('taller.recepciones.storages') as storage:
                self.assertEqual(c.get('/api/recepciones/1/fotos/1/contenido/', secure=True).status_code, 403)
                storage.__getitem__.assert_not_called()

        def test_identidad_de_base_es_obligatoria(self):
            cursor = Mock()
            cursor.__enter__ = Mock(return_value=cursor)
            cursor.__exit__ = Mock(return_value=False)
            fake = Mock()
            fake.cursor.return_value = cursor
            for marker in [None, 'otro-entorno']:
                cursor.fetchone.side_effect = [('postgres',), (None,)] if marker is None else [('postgres',), ('taller_demo_entorno',), (marker,)]
                with patch('taller.demo_environment.connection', fake), self.assertRaises(PermissionDenied):
                    verify_demo_database()
            cursor.fetchone.side_effect = [('postgres',), ('taller_demo_entorno',), (settings.TALLER_DEMO_ID,)]
            with patch('taller.demo_environment.connection', fake):
                verify_demo_database()

    class StorageTests(unittest.TestCase):
        def setUp(self):
            self.storage = SupabasePrivateStorage()

        def test_privado_sin_urls_ni_rutas_arbitrarias(self):
            with self.assertRaises(NotImplementedError): self.storage.url(key)
            for invalid in ['../archivo', '/etc/passwd', key + '/../../otro', 'recepciones/1/otro.jpg']:
                with self.assertRaises(SuspiciousFileOperation): self.storage.exists(invalid)
            with patch.object(self.storage, '_request', return_value=b'{"public":true}'), self.assertRaises(OSError):
                self.storage.open(key)

        def test_lectura_privada_y_subida_sin_sobrescribir(self):
            calls = []
            def respond(method, route, *args, **kwargs):
                calls.append((method, route))
                if route.startswith('/bucket/'): return b'{"public":false}'
                if method == 'GET' and route.startswith('/object/info/'): raise FileNotFoundError()
                return b'contenido-ficticio'
            with patch.object(self.storage, '_request', side_effect=respond):
                self.assertEqual(self.storage.save(key, BytesIO(b'foto-ficticia')), key)
                self.assertEqual(self.storage.open(key).read(), b'contenido-ficticio')
            self.assertIn(('POST', '/object/taller-demo-fotos/' + key), calls)
            self.assertIn(('GET', '/object/authenticated/taller-demo-fotos/' + key), calls)
            with patch.object(self.storage, 'exists', return_value=True), self.assertRaises(FileExistsError):
                self.storage.save(key, BytesIO(b'otra'))

        def test_headers_backend_y_no_upsert(self):
            self.storage.opener = Mock()
            self.storage.opener.open.return_value = BytesIO(b'{}')
            self.storage._request('POST', '/object/taller-demo-fotos/' + key, b'foto', 'image/png')
            request = self.storage.opener.open.call_args.args[0]
            self.assertEqual(request.get_header('X-upsert'), 'false')
            self.assertEqual(request.get_header('Apikey'), settings.SUPABASE_STORAGE_KEY)
            self.assertIsNone(request.get_header('Authorization'))

        def test_service_role_legada_usa_bearer_solo_para_jwt(self):
            from django.test import override_settings
            with override_settings(SUPABASE_STORAGE_KEY='eyJ.ficticia.no_valida'):
                storage = SupabasePrivateStorage()
                storage.opener = Mock()
                storage.opener.open.return_value = BytesIO(b'{}')
                storage._request('GET', '/bucket/ficticio')
                self.assertEqual(storage.opener.open.call_args.args[0].get_header('Authorization'), 'Bearer eyJ.ficticia.no_valida')

        def test_fallos_y_faltantes_no_se_ocultan(self):
            for status, body, error_type in [(404, b'{}', FileNotFoundError), (400, b'{"statusCode":"404"}', FileNotFoundError), (403, b'{}', OSError), (409, b'{}', FileExistsError), (500, b'{}', OSError)]:
                error = HTTPError('https://storage.example.invalid', status, 'ficticio', {}, BytesIO(body))
                with patch.object(self.storage.opener, 'open', side_effect=error), self.assertRaises(error_type):
                    self.storage._request('GET', '/object/test')
            with patch.object(self.storage.opener, 'open', side_effect=URLError('ficticio')), self.assertRaises(OSError):
                self.storage._request('GET', '/object/test')

    suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(ConfigTests), unittest.defaultTestLoader.loadTestsFromTestCase(StorageTests)])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print(json.dumps({'no_database_or_storage_connections': True, 'tests_run': result.testsRun, 'passed': result.wasSuccessful()}))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(main())
