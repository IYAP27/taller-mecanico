"""Configuración compartida de la instalación nube; secretos solo desde el entorno."""
import os
import re
import uuid
from pathlib import Path

from dotenv import load_dotenv
from .settings_base import *  # noqa: F403
from .demo_errors import DemoConfigurationError

if os.environ.get('DJANGO_DEMO_ENV_FILE'):
    load_dotenv(os.environ['DJANGO_DEMO_ENV_FILE'], override=False)


def required(name):
    value = os.environ.get(name, '').strip()
    if not value:
        raise DemoConfigurationError(name, 'MISSING')
    return value


if required('TALLER_DEMO_ENABLED') != 'true':
    raise DemoConfigurationError('TALLER_DEMO_ENABLED', 'INVALID')
TALLER_ENVIRONMENT = 'demo'
try:
    TALLER_DEMO_ID = str(uuid.UUID(required('TALLER_DEMO_ID')))
except ValueError:
    raise DemoConfigurationError('TALLER_DEMO_ID', 'INVALID') from None
SECRET_KEY = required('DJANGO_SECRET_KEY')
if len(SECRET_KEY) < 50 or len(set(SECRET_KEY)) < 5:
    raise DemoConfigurationError('DJANGO_SECRET_KEY', 'WEAK')
DEBUG = False
DEMO_DOMAIN = required('DEMO_DOMAIN')
if not re.fullmatch(r'[a-zA-Z0-9](?:[a-zA-Z0-9.-]*[a-zA-Z0-9])?', DEMO_DOMAIN) or '.' not in DEMO_DOMAIN:
    raise DemoConfigurationError('DEMO_DOMAIN', 'INVALID')
ALLOWED_HOSTS = [DEMO_DOMAIN]
CSRF_TRUSTED_ORIGINS = [f'https://{DEMO_DOMAIN}']
DATABASES = {'default': {
    'ENGINE': 'django.db.backends.postgresql',
    'NAME': required('DEMO_DB_NAME'), 'USER': required('DEMO_DB_USER'),
    'PASSWORD': required('DEMO_DB_PASSWORD'), 'HOST': required('DEMO_DB_HOST'),
    'PORT': os.environ.get('DEMO_DB_PORT', '5432'),
    'CONN_MAX_AGE': 60, 'CONN_HEALTH_CHECKS': True, 'DISABLE_SERVER_SIDE_CURSORS': True,
    'OPTIONS': {'sslmode': 'require', 'connect_timeout': 10, 'prepare_threshold': None},
}}
if DATABASES['default']['NAME'].startswith('taller_pruebas_'):
    raise DemoConfigurationError('DEMO_DB_NAME', 'UNSAFE_TARGET')
if DATABASES['default']['PORT'] != '5432':
    raise DemoConfigurationError('DEMO_DB_PORT', 'INVALID')
SESSION_ENGINE = 'django.contrib.sessions.backends.db'
SESSION_COOKIE_NAME = '__Host-taller_demo_session'
CSRF_COOKIE_NAME = '__Host-taller_demo_csrf'
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = CSRF_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_AGE = 8 * 60 * 60
SECURE_SSL_REDIRECT = True
# Solo el proxy interno alcanza Gunicorn; Caddy sobrescribe estos encabezados.
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
USE_X_FORWARDED_HOST = False
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
SECURE_HSTS_SECONDS = 3600
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = False
X_FRAME_OPTIONS = 'DENY'
EMAIL_BACKEND = 'django.core.mail.backends.dummy.EmailBackend'
PUBLIC_REGISTRATION_ENABLED = False
STATIC_URL = '/static/'
STATIC_ROOT = Path(os.environ.get('DEMO_STATIC_ROOT', BASE_DIR / 'staticfiles'))  # noqa: F405
RECEPCIONES_ENABLED = True
RECEPCIONES_PRIVATE_ROOT = Path(os.environ.get('DEMO_PRIVATE_ROOT', BASE_DIR / 'private_media'))  # noqa: F405
RECEPCIONES_OPERATIONS_ROOT = RECEPCIONES_PRIVATE_ROOT / 'operations'
RECEPCIONES_TIME_ZONE = TIME_ZONE  # noqa: F405
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    'recepciones': {'BACKEND': 'taller.supabase_storage.SupabasePrivateStorage'},
}
SUPABASE_URL = required('SUPABASE_URL')
SUPABASE_STORAGE_KEY = required('SUPABASE_STORAGE_KEY')
SUPABASE_STORAGE_BUCKET = required('SUPABASE_STORAGE_BUCKET')
FILE_UPLOAD_HANDLERS = [
    'taller.recepcion_uploads.ReceptionUploadLimits',
    'django.core.files.uploadhandler.MemoryFileUploadHandler',
    'django.core.files.uploadhandler.TemporaryFileUploadHandler',
]
DATA_UPLOAD_MAX_NUMBER_FILES = 12
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
FILE_UPLOAD_PERMISSIONS = 0o600
REST_FRAMEWORK = {'DEFAULT_AUTHENTICATION_CLASSES': ['rest_framework.authentication.SessionAuthentication'],
                  'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.IsAuthenticated']}
