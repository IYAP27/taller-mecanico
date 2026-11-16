"""Supervisa ambos procesos; el arranque no instala ni siembra la base."""
import os
from pathlib import Path
import pwd
import signal
import subprocess
import sys
import time


def main():
    port = os.environ.get('PORT', '10000')
    if not port.isdecimal() or not 1024 <= int(port) <= 65535 or int(port) == 8000:
        raise SystemExit('PORT debe estar entre 1024 y 65535 y ser distinto de 8000.')
    os.environ['PORT'] = port
    # Esta ruta debe estar en el disco persistente de Render para conservar diarios.
    journal = Path(os.environ.get('DEMO_PRIVATE_ROOT', '/var/data/taller/private_media'))
    if journal != Path('/var/data/taller/private_media'):
        raise SystemExit('En Render usa DEMO_PRIVATE_ROOT=/var/data/taller/private_media y un disco en /var/data/taller.')
    if journal.parent.is_symlink() or journal.is_symlink():
        raise SystemExit('El directorio privado no admite enlaces simbólicos.')
    os.environ['DEMO_PRIVATE_ROOT'] = str(journal)
    os.environ['DEMO_STATIC_ROOT'] = '/app/backend/staticfiles'
    journal.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.getuid() == 0:
        # El volumen puede ocultar los permisos preparados durante el build.
        # Solo se cambian estas dos rutas, nunca se recorre el volumen.
        os.chown(journal.parent, 10001, 10001)
        os.chown(journal, 10001, 10001)
        os.setgroups([])
        os.setgid(10001)
        os.setuid(10001)
    # setuid no cambia HOME. libpq intentaría leer certificados bajo /root,
    # inaccesibles al usuario de la aplicación, incluso con sslmode=require.
    os.environ['HOME'] = pwd.getpwuid(os.getuid()).pw_dir
    journal.chmod(0o700)
    for command in [('check',), ('check_demo_access',), ('check_demo_storage',),
                    ('collectstatic', '--noinput')]:
        result = subprocess.run([sys.executable, '-B', 'manage.py', *command,
                                 '--settings=config.settings_render'], capture_output=True)
        if result.returncode:
            raise SystemExit(f'Falló {command[0]}; revisar configuración privada, identidad y permisos. Detalles omitidos.')
        print(f'{command[0]}: correcto', flush=True)
    processes = []

    def stop(*args):
        for process in processes:
            if process.poll() is None:
                process.terminate()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        processes.append(subprocess.Popen(['gunicorn', 'config.wsgi_render:application',
            '--bind', '127.0.0.1:8000', '--workers', '2', '--threads', '2', '--timeout', '120',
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
