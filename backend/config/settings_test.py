"""Configuración explícita para una copia de pruebas en el mismo servidor."""

import copy
import os
import re
import secrets
import json

from django.conf.global_settings import STORAGES as DEFAULT_STORAGES
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

from .settings import *  # noqa: F403

load_dotenv(BASE_DIR / ".env.pruebas", override=False)  # noqa: F405

_test_name = os.environ.get("DB_TEST_NAME", "")
if not re.fullmatch(r"taller_pruebas_[a-z0-9_]+", _test_name) or len(_test_name) > 63:
    raise ImproperlyConfigured(
        "DB_TEST_NAME debe identificar una base existente con prefijo taller_pruebas_."
    )
if _test_name == DATABASES["default"]["NAME"]:  # noqa: F405
    raise ImproperlyConfigured("La base de pruebas debe ser distinta de la original.")

RECEPCIONES_ORIGINAL_DATABASE = DATABASES["default"]["NAME"]  # noqa: F405
DATABASES = copy.deepcopy(DATABASES)  # noqa: F405
DATABASES["default"]["NAME"] = _test_name

# No compartir la firma ni las cookies de sesión con el entorno original.
# La clave opcional se guarda solo en el entorno local, nunca en el repositorio.
SECRET_KEY = os.environ.setdefault("DJANGO_TEST_SECRET_KEY", secrets.token_urlsafe(64))
SESSION_COOKIE_NAME = "taller_pruebas_sessionid"
CSRF_COOKIE_NAME = "taller_pruebas_csrftoken"
EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"

# Fotografías privadas: sin MEDIA_URL ni rutas estáticas públicas.
RECEPCIONES_ENABLED = True
RECEPCIONES_PRIVATE_ROOT = BASE_DIR / "private_media"  # noqa: F405
RECEPCIONES_OPERATIONS_ROOT = RECEPCIONES_PRIVATE_ROOT / "operations"
RECEPCIONES_TIME_ZONE = "America/Mexico_City"
STORAGES = copy.deepcopy(DEFAULT_STORAGES)
STORAGES["recepciones"] = {
    "BACKEND": os.environ.get("RECEPCIONES_STORAGE_BACKEND", "taller.recepcion_storage.PrivateReceptionStorage"),
    "OPTIONS": json.loads(os.environ.get("RECEPCIONES_STORAGE_OPTIONS", "{}")),
}
if not isinstance(STORAGES["recepciones"]["OPTIONS"], dict):
    raise ImproperlyConfigured("RECEPCIONES_STORAGE_OPTIONS debe ser un objeto JSON.")
FILE_UPLOAD_HANDLERS = [
    "taller.recepcion_uploads.ReceptionUploadLimits",
    "django.core.files.uploadhandler.MemoryFileUploadHandler",
    "django.core.files.uploadhandler.TemporaryFileUploadHandler",
]
DATA_UPLOAD_MAX_NUMBER_FILES = 12
