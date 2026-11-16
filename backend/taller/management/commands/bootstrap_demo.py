"""Instalación inicial, sin --fake ni DDL duplicado, únicamente en una base vacía."""
import hashlib
from pathlib import Path
import sqlparse

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from psycopg import sql

from taller.demo_environment import verify_demo_connection, verify_demo_database
from taller.demo_schema import business_schema
from taller.demo_setup import setup_roles


class Command(BaseCommand):
    help = 'Inicializa una base demo VACÍA: Django, DDL de negocio actual, identidad y permisos.'

    @transaction.atomic
    def handle(self, **options):
        verify_demo_connection()
        root = Path(settings.BASE_DIR).parent
        source = (root / 'database/schema.sql').read_text()
        generated = (root / 'database/demo_schema.sql').read_text()
        if business_schema(source) != generated:
            raise CommandError('demo_schema.sql no coincide con schema.sql; genera y revisa el archivo antes de instalar.')
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_advisory_xact_lock(74209, 1)')
            cursor.execute("SELECT (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','S','f')) + (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public')")
            if cursor.fetchone()[0]:
                raise CommandError('El esquema public contiene objetos. No se modifica: usa un proyecto/base nuevos y vacíos.')
            cursor.execute('CREATE TABLE public.taller_demo_entorno (singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton), identificador uuid NOT NULL UNIQUE, esquema_sha256 text NOT NULL, semilla_cargada boolean NOT NULL DEFAULT false)')
            cursor.execute('INSERT INTO public.taller_demo_entorno(singleton,identificador,esquema_sha256) VALUES(true,%s,%s)',
                           [settings.TALLER_DEMO_ID, hashlib.sha256(source.encode()).hexdigest()])
        call_command('migrate', interactive=False, verbosity=0)
        with connection.cursor() as cursor:
            cursor.execute('SET LOCAL check_function_bodies = false')
            for statement in sqlparse.split(generated):
                cursor.execute(statement)
        setup_roles()
        # Defensa adicional a deshabilitar Data API en el panel de Supabase.
        with connection.cursor() as cursor:
            cursor.execute('SET CONSTRAINTS ALL IMMEDIATE')
            cursor.execute("SELECT rolname FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')")
            roles = [sql.SQL('PUBLIC')] + [sql.Identifier(row[0]) for row in cursor.fetchall()]
            for role in roles:
                for kind in ['TABLES', 'SEQUENCES', 'FUNCTIONS']:
                    cursor.execute(sql.SQL('REVOKE ALL ON ALL {} IN SCHEMA public FROM {}').format(sql.SQL(kind), role))
                    cursor.execute(sql.SQL('ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON {} FROM {}').format(sql.SQL(kind), role))
            cursor.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'")
            for (table,) in cursor.fetchall():
                cursor.execute(sql.SQL('ALTER TABLE public.{} ENABLE ROW LEVEL SECURITY').format(sql.Identifier(table)))
        verify_demo_database()
        self.stdout.write('Demo inicializada con Django y esquema 001–009. Sin usuarios ni datos del taller. No repitas los SQL de cambios.')
