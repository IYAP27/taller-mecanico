"""Verifica base efectiva e identidad estable de la instalación Supabase."""
from django.conf import settings
from django.db import connection
from rest_framework.exceptions import PermissionDenied


def verify_demo_connection():
    if (getattr(settings, 'TALLER_ENVIRONMENT', None) != 'demo'
            or not getattr(settings, 'TALLER_DEMO_ID', None)
            or not getattr(settings, 'RECEPCIONES_ENABLED', False)):
        raise PermissionDenied('Esta operación requiere la configuración explícita de demo.')
    with connection.cursor() as cursor:
        cursor.execute('SELECT current_database()')
        if cursor.fetchone()[0] != settings.DATABASES['default']['NAME']:
            raise PermissionDenied('La conexión efectiva difiere del destino de demo.')


def verify_demo_database():
    verify_demo_connection()
    with connection.cursor() as cursor:
        cursor.execute("SELECT to_regclass('public.taller_demo_entorno')")
        if cursor.fetchone()[0] is None:
            raise PermissionDenied('La base no fue inicializada como demo; operaciones bloqueadas.')
        cursor.execute('SELECT identificador::text FROM public.taller_demo_entorno WHERE singleton = true')
        row = cursor.fetchone()
        if not row or row[0] != settings.TALLER_DEMO_ID:
            raise PermissionDenied('La identidad de esta base no corresponde a la demo configurada.')
