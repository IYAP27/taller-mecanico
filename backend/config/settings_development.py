"""Desarrollo loopback con la misma base/Storage Supabase y secretos externos."""
import os
from django.core.exceptions import ImproperlyConfigured
from .settings_render import *  # noqa: F403,F401

if os.environ.get('TALLER_LOCAL_DEVELOPMENT') != 'true':
    raise ImproperlyConfigured('El perfil de desarrollo exige TALLER_LOCAL_DEVELOPMENT=true.')
ALLOWED_HOSTS=['localhost','127.0.0.1']
CSRF_TRUSTED_ORIGINS=['http://localhost:5173','http://127.0.0.1:5173',
                     'http://localhost:8000','http://127.0.0.1:8000']
SECURE_SSL_REDIRECT=False
SECURE_PROXY_SSL_HEADER=None
SESSION_COOKIE_NAME='taller_dev_session'
CSRF_COOKIE_NAME='taller_dev_csrf'
SESSION_COOKIE_SECURE=False
CSRF_COOKIE_SECURE=False
# DEBUG permanece False: no exponer secretos en páginas de excepción.
