#!/usr/bin/env python3
"""Regresión del diario PostgreSQL SOLO dentro de pg_virtualenv -t."""
import copy
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
import uuid
from check_demo_config import demo_env

ROOT = Path(__file__).resolve().parents[1]


def main():
    cluster = Path(os.environ.get('PG_CLUSTER_CONF_ROOT', '/no-temporal')).resolve()
    assert str(cluster).startswith('/tmp/pg_virtualenv.') and cluster.exists()
    pg = {key: os.environ[key] for key in ['PGHOST','PGPORT','PGUSER','PGPASSWORD','PGDATABASE']}
    os.environ.update(demo_env())
    sys.path.insert(0,str(ROOT/'backend'))
    from config import settings_demo
    from django.conf import settings
    values = {key:getattr(settings_demo,key) for key in dir(settings_demo) if key.isupper()}
    values['DATABASES']=copy.deepcopy(values['DATABASES'])
    values['DATABASES']['default'].update(NAME=pg['PGDATABASE'],HOST=pg['PGHOST'],PORT=pg['PGPORT'],USER=pg['PGUSER'],PASSWORD=pg['PGPASSWORD'])
    values['DATABASES']['default']['OPTIONS']['sslmode']='prefer'
    values['RECEPCIONES_JOURNAL_DATABASE']=True
    with TemporaryDirectory(prefix='taller-journal-') as directory:
        values.update(RECEPCIONES_PRIVATE_ROOT=Path(directory),RECEPCIONES_OPERATIONS_ROOT=Path(directory)/'operations')
        settings.configure(**values)
        import django;django.setup()
        from django.core.management import call_command
        from django.core.exceptions import SuspiciousFileOperation
        from django.core.files.storage import storages
        from django.db import connection,transaction
        from taller.models import OperacionesArchivosRecepcion
        from taller.recepcion_journal_db import create,recover,DatabaseJournal
        call_command('bootstrap_demo',stdout=StringIO())
        key='recepciones/999/'+uuid.uuid4().hex+'.png'
        def create_locked():
            operation=uuid.uuid4();token=operation.int%2147483647
            with transaction.atomic():
                with connection.cursor() as c:c.execute('SELECT pg_advisory_xact_lock(74202,%s)',[token])
                ref=create(operation.hex,token,[key])
                transaction.set_rollback(True)
            return ref
        ref=create_locked()
        assert OperacionesArchivosRecepcion.objects.filter(pk=ref.operation).exists(), 'Rollback eliminó intención durable'
        storage=Mock()
        with patch.dict(storages._storages,{'recepciones':storage}):
            storage.delete.side_effect=OSError('fallo ficticio')
            try:recover(ref);raise AssertionError('Se ocultó fallo Storage')
            except OSError:pass
            assert OperacionesArchivosRecepcion.objects.filter(pk=ref.operation).exists()
            storage.delete.side_effect=None
            # Un entorno ajeno y una clave fuera de directorio jamás se procesan.
            OperacionesArchivosRecepcion.objects.filter(pk=ref.operation).update(entorno=uuid.uuid4())
            try:recover(ref);raise AssertionError('Se aceptó otro entorno')
            except ValueError:pass
            OperacionesArchivosRecepcion.objects.filter(pk=ref.operation).update(entorno=settings.TALLER_DEMO_ID,claves=['../ajeno.png'])
            storage.delete.reset_mock()
            try:recover(ref);raise AssertionError('Se aceptó clave ajena')
            except SuspiciousFileOperation:pass
            storage.delete.assert_not_called()
            OperacionesArchivosRecepcion.objects.filter(pk=ref.operation).update(claves=[key])
            token=OperacionesArchivosRecepcion.objects.get(pk=ref.operation).bloqueo
            def threaded_recover():
                try:return recover(ref)
                finally:connection.close()
            with transaction.atomic():
                with connection.cursor() as c:c.execute('SELECT pg_advisory_xact_lock(74202,%s)',[token])
                with ThreadPoolExecutor(max_workers=1) as pool:
                    assert pool.submit(threaded_recover).result(timeout=10) is False
                storage.delete.assert_not_called()
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures=[pool.submit(threaded_recover) for _ in range(2)]
                assert all(f.result(timeout=10) for f in futures)
            storage.delete.assert_called_once_with(key)
            assert not OperacionesArchivosRecepcion.objects.filter(pk=ref.operation).exists()
            assert recover(ref), 'Reintento no idempotente'
        assert not list(Path(directory).rglob('*.json'))
        print('Diario PostgreSQL: rollback, fallo Storage, entorno, rutas, bloqueo activo, concurrencia y reintento aprobados; cero diarios locales.')


if __name__=='__main__':main()
