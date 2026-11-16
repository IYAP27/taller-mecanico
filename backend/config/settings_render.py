"""Un único servicio Render detrás de su terminación HTTPS."""
import os

if not os.environ.get('DEMO_DOMAIN', '').strip() and os.environ.get('RENDER_EXTERNAL_HOSTNAME', '').strip():
    os.environ['DEMO_DOMAIN'] = os.environ['RENDER_EXTERNAL_HOSTNAME'].strip()

from .settings_demo import *  # noqa: F403,F401,E402

# Caddy reconstruye X-Forwarded-Proto; Gunicorn solo escucha en loopback.
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
RECEPCIONES_JOURNAL_DATABASE = True
# Solo temporales de solicitud; ninguna limpieza durable depende de /tmp.
RECEPCIONES_PRIVATE_ROOT = Path('/tmp/taller-recepciones')  # noqa: F405
RECEPCIONES_OPERATIONS_ROOT = RECEPCIONES_PRIVATE_ROOT / 'operations'
FILE_UPLOAD_TEMP_DIR = '/tmp'
