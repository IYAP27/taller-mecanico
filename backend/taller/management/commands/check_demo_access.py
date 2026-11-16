"""Auditoría de catálogos, sin consultar registros ni alterar permisos."""
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from taller.demo_environment import verify_demo_database


class Command(BaseCommand):
    help = 'Comprueba identidad demo, RLS y ausencia de privilegios de roles Data API.'

    @transaction.atomic
    def handle(self, **options):
        with connection.cursor() as cursor:
            cursor.execute('SET TRANSACTION READ ONLY')
        verify_demo_database()
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*), count(*) FILTER (WHERE NOT c.relrowsecurity) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind IN ('r','p')")
            tables, unprotected = cursor.fetchone()
            if tables < 47 or unprotected:
                raise CommandError('Esquema incompleto o tablas public sin RLS; no se modificaron permisos.')
            cursor.execute("SELECT count(*) FROM pg_roles r CROSS JOIN pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE r.rolname IN ('anon','authenticated','service_role') AND n.nspname='public' AND c.relkind IN ('r','p') AND has_table_privilege(r.oid,c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')")
            table_grants = cursor.fetchone()[0]
            cursor.execute("SELECT count(*) FROM pg_roles r CROSS JOIN pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE r.rolname IN ('anon','authenticated','service_role') AND n.nspname='public' AND has_function_privilege(r.oid,p.oid,'EXECUTE')")
            function_grants = cursor.fetchone()[0]
            cursor.execute("SELECT count(*) FROM pg_roles r CROSS JOIN pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE r.rolname IN ('anon','authenticated','service_role') AND n.nspname='public' AND c.relkind='S' AND has_sequence_privilege(r.oid,c.oid,'USAGE,SELECT,UPDATE')")
            sequence_grants = cursor.fetchone()[0]
            if table_grants or function_grants or sequence_grants:
                raise CommandError('Hay privilegios efectivos de Data API en public; revisar antes de publicar. No se cambiaron grants.')
        self.stdout.write('Identidad demo correcta; tablas public con RLS y sin privilegios efectivos para anon/authenticated/service_role en tablas, funciones y secuencias. Solo lectura.')
