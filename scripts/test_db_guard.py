"""Crea únicamente el esquema de regresión en un pg_virtualenv vacío y verificado."""
import os
from pathlib import Path
import sys
from io import StringIO
import hashlib
import sqlparse

ROOT=Path(__file__).resolve().parents[1]
class UnsafeDatabase(Exception):pass


def verify_destination(connection):
    cluster=Path(os.environ.get('PG_CLUSTER_CONF_ROOT','/no-cluster')).resolve()
    if not str(cluster).startswith('/tmp/pg_virtualenv.') or not cluster.exists():
        raise UnsafeDatabase('Se requiere el clúster aislado de pg_virtualenv.')
    with connection.cursor() as c:
        c.execute("SELECT current_database(),current_setting('data_directory')")
        name,directory=c.fetchone()
    if name!=os.environ.get('PGDATABASE') or not Path(directory).resolve().is_relative_to(cluster.parent if cluster.name=='postgresql' else cluster):
        raise UnsafeDatabase('El servidor no pertenece al clúster temporal esperado; no se escribe.')
    return name


def test_configuration():
    sys.path.insert(0,str(ROOT/'backend'))
    os.environ['DJANGO_SETTINGS_MODULE']='config.settings_test'
    import django
    django.setup()
    from django.conf import settings
    from django.db import connection,transaction
    from django.core.management import call_command
    from regression_roles import setup_roles
    from schema_tools import business_schema
    verify_destination(connection)
    with connection.cursor() as c:
        c.execute("SELECT to_regclass('public.taller_demo_entorno')")
        existing=c.fetchone()[0]
    if existing is None:
        with transaction.atomic():
            with connection.cursor() as c:
                c.execute("SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind IN ('r','p','S','v','m')")
                if c.fetchone()[0]:raise UnsafeDatabase('El clúster no está vacío; no se sobrescribe.')
            call_command('migrate',interactive=False,verbosity=0,stdout=StringIO())
            source=(ROOT/'database/schema.sql').read_text()
            derived=(ROOT/'database/business_schema.sql').read_text()
            if derived!=business_schema(source):raise UnsafeDatabase('El esquema derivado no coincide con la referencia.')
            with connection.cursor() as c:
                c.execute('SET LOCAL check_function_bodies=false')
                for statement in sqlparse.split(derived):c.execute(statement)
                c.execute('CREATE TABLE public.taller_demo_entorno(singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),identificador uuid NOT NULL,esquema_sha256 text NOT NULL,semilla_cargada boolean NOT NULL DEFAULT false)')
                c.execute('INSERT INTO public.taller_demo_entorno(singleton,identificador,esquema_sha256) VALUES(true,%s,%s)',[settings.TALLER_DEMO_ID,hashlib.sha256(source.encode()).hexdigest()])
            setup_roles()
    from taller.demo_environment import verify_demo_database
    verify_demo_database()
    return settings.DATABASES['default'],settings.DATABASES['default']['NAME'],'no-base-original'


def reset_fixture_database():
    from django.db import connection
    from psycopg import sql
    verify_destination(connection)
    with connection.cursor() as c:
        c.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename NOT LIKE 'auth_%' AND tablename NOT LIKE 'django_%' AND tablename<>'taller_demo_entorno'")
        tables=[r[0] for r in c.fetchall()]+['auth_user','auth_user_groups','auth_user_user_permissions','django_session','django_admin_log']
        c.execute(sql.SQL('TRUNCATE {} RESTART IDENTITY RESTRICT').format(sql.SQL(',').join(sql.Identifier('public',t) for t in tables)))
