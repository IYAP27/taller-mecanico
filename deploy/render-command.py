"""Ejecuta comprobaciones con salida estructurada y sin excepciones en crudo."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import re
import sys

COMMANDS = {'check', 'check_demo_access', 'check_demo_storage',
            'cleanup_recepcion_files', 'collectstatic'}


def classify(error):
    report = {}
    if isinstance(error, ModuleNotFoundError):
        return {'category': 'DEPENDENCY_MISSING'}
    # Solo tipos, códigos y nombres permitidos; nunca str(error) en la salida.
    from config.demo_errors import DemoConfigurationError, VARIABLES
    from django.core.exceptions import ImproperlyConfigured
    from django.core.management.base import CommandError, SystemCheckError
    from django.db import OperationalError
    from rest_framework.exceptions import PermissionDenied
    if isinstance(error, DemoConfigurationError):
        report.update(category='CONFIG_' + error.reason,
                      variables=[error.variable] if error.variable in VARIABLES else [])
    elif isinstance(error, SystemCheckError):
        report.update(category='DJANGO_SYSTEM_CHECK', check_ids=sorted(set(
            re.findall(r'\(([a-z_]+\.[EW][0-9]{3})\)', str(error)))))
    elif isinstance(error, OperationalError):
        message = str(error).lower()  # Solo clasificar; no imprimir ni devolver.
        category, variables = 'DATABASE_CONNECTION', ['DEMO_DB_HOST', 'DEMO_DB_PORT']
        if 'password authentication failed' in message:
            category, variables = 'DATABASE_AUTH', ['DEMO_DB_USER', 'DEMO_DB_PASSWORD']
        elif 'translate host' in message or 'resolve' in message:
            category, variables = 'DATABASE_DNS', ['DEMO_DB_HOST']
        elif 'network is unreachable' in message or 'no route to host' in message:
            category, variables = 'DATABASE_NETWORK', ['DEMO_DB_HOST', 'DEMO_DB_PORT']
        elif 'timeout' in message:
            category = 'DATABASE_TIMEOUT'
        elif 'certificate' in message or 'ssl' in message:
            category = 'DATABASE_TLS'
        report.update(category=category, variables=variables)
    elif isinstance(error, PermissionDenied):
        report.update(category='DEMO_IDENTITY_OR_PERMISSION', variables=['TALLER_DEMO_ID', 'DEMO_DB_NAME'])
    elif isinstance(error, ImproperlyConfigured):
        report.update(category='CONFIG_INVALID')
    elif isinstance(error, CommandError):
        report.update(category='COMMAND_CHECK_FAILED')
    elif isinstance(error, ModuleNotFoundError):
        report.update(category='DEPENDENCY_MISSING')
    return report


def main():
    stage = sys.argv[1] if len(sys.argv) == 2 and sys.argv[1] in COMMANDS else 'invalid_command'
    report = {'stage': stage, 'status': 'error', 'category': 'UNEXPECTED_ERROR', 'variables': []}
    captured = StringIO()
    try:
        if stage not in COMMANDS:
            raise ValueError('Invalid command')
        sys.path.insert(0, str(Path.cwd()))
        os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings_render'
        with redirect_stdout(captured), redirect_stderr(captured):
            import django
            from django.core.management import call_command
            django.setup()
            call_command(stage, *(['--noinput'] if stage == 'collectstatic' else []))
        report.update(status='ok', category='OK')
        if stage == 'cleanup_recepcion_files':
            counts = re.search(r'Operaciones revisadas: ([0-9]+)\. Pendientes o activas: ([0-9]+)\.', captured.getvalue())
            if counts:
                report.update(recovered=int(counts[1]), pending=int(counts[2]))
    except Exception as error:
        try:
            report.update(classify(error))
        except Exception:
            pass  # Incluso un fallo del diagnóstico mantiene el mensaje seguro.
    print(json.dumps(report), flush=True)
    return 0 if report['status'] == 'ok' else 1


if __name__ == '__main__':
    sys.exit(main())
