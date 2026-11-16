"""Diario confirmado en una conexión independiente ANTES de subir objetos.

No tiene FK a la recepción aún sin confirmar: debe sobrevivir a su rollback.
La transacción de recepción conserva el bloqueo 74202 hasta commit/rollback.
"""
from copy import deepcopy
from dataclasses import dataclass
import json
import uuid

from django.conf import settings
from django.core.files.storage import storages
from django.db import connection, transaction
from django.db.utils import load_backend

from .models import FotosRecepcion, OperacionesArchivosRecepcion
from .recepcion_permissions import verify_test_database
from .recepcion_storage import validate_key
from .recepcion_uploads import MAX_PHOTOS


@dataclass(frozen=True)
class DatabaseJournal:
    operation: uuid.UUID

    @property
    def stem(self):
        return self.operation.hex


def create(operation, token, keys):
    verify_test_database()
    if not connection.in_atomic_block:
        raise ValueError('El diario requiere la transacción de recepción y su bloqueo.')
    if not 0 <= token <= 2147483647 or not 1 <= len(keys) <= MAX_PHOTOS:
        raise ValueError('Diario inválido.')
    for key in keys:
        validate_key(key)
    if len(keys) != len(set(keys)):
        raise ValueError('Claves duplicadas en el diario.')
    ref = DatabaseJournal(uuid.UUID(str(operation)))
    # Otra conexión confirma la intención incluso si la recepción revierte.
    writer = load_backend(connection.settings_dict['ENGINE']).DatabaseWrapper(
        deepcopy(connection.settings_dict), alias='recepcion_journal_writer')
    try:
        writer.ensure_connection()
        writer.set_autocommit(True)
        with writer.cursor() as cursor:
            cursor.execute('SELECT identificador::text FROM public.taller_demo_entorno WHERE singleton=true')
            row = cursor.fetchone()
            if not row or row[0] != settings.TALLER_DEMO_ID:
                raise ValueError('La conexión del diario no corresponde a esta demo.')
            cursor.execute('INSERT INTO public.operacionesarchivosrecepcion (operacion, entorno, bloqueo, claves) VALUES (%s,%s,%s,%s::jsonb)',
                           [ref.operation, settings.TALLER_DEMO_ID, token, json.dumps(keys)])
    finally:
        writer.close()
    return ref


def clear(ref):
    verify_test_database()
    OperacionesArchivosRecepcion.objects.filter(pk=ref.operation, entorno=settings.TALLER_DEMO_ID).delete()


@transaction.atomic
def recover(ref):
    verify_test_database()
    row = OperacionesArchivosRecepcion.objects.select_for_update().filter(pk=ref.operation).first()
    if row is None:
        return True
    if str(row.entorno) != settings.TALLER_DEMO_ID:
        raise ValueError('El diario pertenece a otra demo.')
    keys = row.claves
    if not isinstance(keys, list) or not 1 <= len(keys) <= MAX_PHOTOS or len(set(keys)) != len(keys):
        raise ValueError('Diario inválido.')
    for key in keys:
        validate_key(key)
    with connection.cursor() as cursor:
        cursor.execute('SELECT pg_try_advisory_xact_lock(%s,%s)', [74202, row.bloqueo])
        if not cursor.fetchone()[0]:
            return False
    referenced = set(FotosRecepcion.objects.filter(clave__in=keys).values_list('clave', flat=True))
    for key in keys:
        if key not in referenced:
            storages['recepciones'].delete(key)
    # Solo después de TODAS las eliminaciones. Si falla, rollback conserva el diario.
    row.delete()
    return True
