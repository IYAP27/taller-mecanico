#!/bin/sh
set -eu
python -B manage.py check --settings=config.settings_demo_local
python -B manage.py collectstatic --noinput --settings=config.settings_demo_local
exec gunicorn config.wsgi_demo_local:application --bind 0.0.0.0:8000 --workers 2 --threads 2 --timeout 120 --error-logfile - --access-logfile /dev/null
