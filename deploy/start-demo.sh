#!/bin/sh
set -eu
# Las tablas se inicializan con un comando separado y revisable, nunca al arrancar.
python -B manage.py check --settings=config.settings_demo
python -B manage.py collectstatic --noinput --settings=config.settings_demo
exec gunicorn config.wsgi_demo:application --bind 0.0.0.0:8000 --workers 2 --threads 2 --timeout 120 --error-logfile - --access-logfile /dev/null
