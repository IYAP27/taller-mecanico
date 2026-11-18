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
from check_cloud_config import test_environment

ROOT = Path(__file__).resolve().parents[1]


def main():
    from test_db_guard import test_configuration
    test_configuration()
    from django.conf import settings
    from django.db import connection, transaction
    from django.core.files.storage import storages
    from django.core.exceptions import SuspiciousFileOperation
    from taller.models import OperacionesArchivosRecepcion
    from taller.recepcion_journal_db import create, recover, DatabaseJournal
    with TemporaryDirectory(prefix='taller-journal-') as directory:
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
