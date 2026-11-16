"""Perfil explícito para contenedores locales; no admite un destino PostgreSQL externo."""
import os
from django.core.exceptions import ImproperlyConfigured
from .settings_demo import *  # noqa: F403

if (os.environ.get('TALLER_DEMO_LOCAL_TEST') != 'true'
        or DATABASES['default']['HOST'] != 'postgres'  # noqa: F405
        or DATABASES['default']['NAME'] != 'taller_demo_local'  # noqa: F405
        or DEMO_DOMAIN != 'taller.localhost'):  # noqa: F405
    raise ImproperlyConfigured('El ensayo local requiere su indicador, dominio y PostgreSQL aislado de Compose.')

# Solo el transporte entre estos contenedores locales. El navegador mantiene HTTPS.
DATABASES['default']['OPTIONS']['sslmode'] = 'disable'  # noqa: F405
CSRF_TRUSTED_ORIGINS = ['https://taller.localhost:8443']
STORAGES['recepciones'] = {'BACKEND': 'taller.recepcion_storage.PrivateReceptionStorage'}  # noqa: F405
