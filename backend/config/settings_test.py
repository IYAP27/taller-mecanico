"""Configuración explícita para una copia de pruebas en el mismo servidor."""

import copy
import os
import re
import secrets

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

DATABASES = copy.deepcopy(DATABASES)  # noqa: F405
DATABASES["default"]["NAME"] = _test_name

# No compartir la firma ni las cookies de sesión con el entorno original.
# La clave opcional se guarda solo en el entorno local, nunca en el repositorio.
SECRET_KEY = os.environ.setdefault("DJANGO_TEST_SECRET_KEY", secrets.token_urlsafe(64))
SESSION_COOKIE_NAME = "taller_pruebas_sessionid"
CSRF_COOKIE_NAME = "taller_pruebas_csrftoken"
EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"
