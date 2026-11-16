"""Entrada exclusiva de la demo, independiente del arranque local."""
import os
from django.core.wsgi import get_wsgi_application

os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings_demo'
application = get_wsgi_application()
