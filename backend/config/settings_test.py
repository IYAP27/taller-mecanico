"""Solo regresiones aisladas bajo pg_virtualenv; nunca lee secretos Supabase."""
import atexit
import os
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory
import uuid
from django.core.exceptions import ImproperlyConfigured
from .settings_base import *  # noqa: F403

_cluster = Path(os.environ.get('PG_CLUSTER_CONF_ROOT','/no-cluster')).resolve()
if not str(_cluster).startswith('/tmp/pg_virtualenv.') or not _cluster.is_dir():
    raise ImproperlyConfigured('Las regresiones requieren pg_virtualenv -t; no usan bases existentes.')
if os.environ.get('PGHOST') not in ('localhost','127.0.0.1'):
    raise ImproperlyConfigured('El clúster de regresión debe estar en loopback.')
for _key in ('PGDATABASE','PGUSER','PGPASSWORD','PGPORT'):
    if not os.environ.get(_key):raise ImproperlyConfigured('Falta la configuración del clúster temporal.')
DATABASES={'default':{'ENGINE':'django.db.backends.postgresql','NAME':os.environ['PGDATABASE'],
    'USER':os.environ['PGUSER'],'PASSWORD':os.environ['PGPASSWORD'],'HOST':os.environ['PGHOST'],
    'PORT':os.environ['PGPORT'],'OPTIONS':{'sslmode':'prefer','connect_timeout':5,'prepare_threshold':None}}}
SECRET_KEY=secrets.token_urlsafe(64)
DEBUG=False
ALLOWED_HOSTS=['localhost','testserver','127.0.0.1']
TALLER_ENVIRONMENT='demo'
TALLER_DEMO_ID=os.environ.setdefault('TALLER_TEST_ID',str(uuid.uuid4()))
RECEPCIONES_ENABLED=True
_temp=TemporaryDirectory(prefix='taller-regression-media-')
atexit.register(_temp.cleanup)
RECEPCIONES_PRIVATE_ROOT=Path(_temp.name)
RECEPCIONES_OPERATIONS_ROOT=RECEPCIONES_PRIVATE_ROOT/'operations'
RECEPCIONES_TIME_ZONE=TIME_ZONE  # noqa: F405
STORAGES={'default':{'BACKEND':'django.core.files.storage.FileSystemStorage'},
    'staticfiles':{'BACKEND':'django.contrib.staticfiles.storage.StaticFilesStorage'},
    'recepciones':{'BACKEND':'storage_test_double.PrivateReceptionStorage'}}
FILE_UPLOAD_HANDLERS=['taller.recepcion_uploads.ReceptionUploadLimits',
    'django.core.files.uploadhandler.MemoryFileUploadHandler','django.core.files.uploadhandler.TemporaryFileUploadHandler']
DATA_UPLOAD_MAX_NUMBER_FILES=12
DATA_UPLOAD_MAX_MEMORY_SIZE=2*1024*1024
EMAIL_BACKEND='django.core.mail.backends.dummy.EmailBackend'
PUBLIC_REGISTRATION_ENABLED=False
