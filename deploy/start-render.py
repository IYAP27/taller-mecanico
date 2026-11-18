"""Supervisa ambos procesos; el arranque no instala ni siembra la base."""
import os
import json
from pathlib import Path
import pwd
import re
import signal
import subprocess
import sys
import time


def main():
    port = os.environ.get('PORT', '10000')
    if not port.isdecimal() or not 1024 <= int(port) <= 65535 or int(port) == 8000:
        raise SystemExit('PORT debe estar entre 1024 y 65535 y ser distinto de 8000.')
    os.environ['PORT'] = port
    revision = os.environ.get('RENDER_GIT_COMMIT', '')
    if not re.fullmatch(r'[0-9a-fA-F]{40}', revision):
        os.environ['RENDER_GIT_COMMIT'] = 'local'
    # Los diarios viven en PostgreSQL; este directorio es temporal y prescindible.
    journal = Path('/tmp/taller-recepciones')
    if journal.parent.is_symlink() or journal.is_symlink():
        raise SystemExit('El directorio privado no admite enlaces simbólicos.')
    os.environ['DEMO_PRIVATE_ROOT'] = str(journal)
    os.environ['DEMO_STATIC_ROOT'] = '/app/backend/staticfiles'
    journal.mkdir(parents=True, exist_ok=True, mode=0o700)
    # setuid no cambia HOME. libpq intentaría leer certificados bajo /root,
    # inaccesibles al usuario de la aplicación, incluso con sslmode=require.
    os.environ['HOME'] = pwd.getpwuid(os.getuid()).pw_dir
    journal.chmod(0o700)
    for command in [('check',), ('check_demo_access',), ('check_demo_storage',),
                    ('cleanup_recepcion_files',),
                    ('collectstatic', '--noinput')]:
        result = subprocess.run([sys.executable, '-B', str(Path(__file__).with_name('render-command.py')), command[0]], capture_output=True)
        try:
            diagnostic = json.loads(result.stdout)
        except (ValueError, UnicodeDecodeError):
            diagnostic = {'stage': command[0], 'status': 'error', 'category': 'DIAGNOSTIC_UNAVAILABLE', 'variables': []}
        if result.returncode or diagnostic.get('status') != 'ok':
            # El hijo solo genera datos permitidos; jamás volcar stderr ni un traceback.
            print(json.dumps(diagnostic), flush=True)
            raise SystemExit(f'Falló la etapa {command[0]}; consultar el diagnóstico seguro anterior.')
        print(f'{command[0]}: correcto', flush=True)
        if command[0] == 'cleanup_recepcion_files':
            print(json.dumps(diagnostic), flush=True)
    processes = []

    def stop(*args):
        for process in processes:
            if process.poll() is None:
                process.terminate()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        processes.append(subprocess.Popen(['gunicorn', 'config.wsgi_render:application',
            '--bind', '127.0.0.1:8000', '--workers', '1', '--threads', '1', '--timeout', '120',
            '--error-logfile', '-', '--access-logfile', '/dev/null']))
        processes.append(subprocess.Popen(['caddy', 'run', '--config', '/app/Caddyfile', '--adapter', 'caddyfile']))
        while all(process.poll() is None for process in processes):
            time.sleep(0.25)
    finally:
        stop()
        for process in processes:
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
    # Un hijo que termina no debe dejar el contenedor aparentemente sano.
    return 1


if __name__ == '__main__':
    sys.exit(main())
