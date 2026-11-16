#!/usr/bin/env python3
"""Crea una configuración local privada sin mostrar secretos ni sobrescribir archivos."""
import argparse
import json
import os
from pathlib import Path
import secrets
import uuid
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


def exclusive(path, content):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as output:
        output.write(content)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, required=True)
    args = parser.parse_args()
    folder = args.directory.expanduser().resolve()
    if folder.is_relative_to(ROOT) or folder.exists() or (ROOT / '.env').exists():
        raise SystemExit('Usa un directorio privado NUEVO fuera del repositorio. No se sobrescribe .env existente.')
    folder.mkdir(mode=0o700, parents=True)
    project = 'taller-demo-local-' + uuid.uuid4().hex[:8]
    password = secrets.token_urlsafe(32)
    config = dict(dotenv_values(ROOT / 'backend/.env.demo.example'))
    config.update(TALLER_DEMO_ENABLED='true', TALLER_DEMO_LOCAL_TEST='true', TALLER_DEMO_ID=str(uuid.uuid4()),
        DEMO_DOMAIN='taller.localhost', DJANGO_SECRET_KEY=secrets.token_urlsafe(64),
        DEMO_DB_HOST='postgres', DEMO_DB_PORT='5432', DEMO_DB_NAME='taller_demo_local',
        DEMO_DB_USER='taller_demo', DEMO_DB_PASSWORD=password,
        SUPABASE_URL='https://unused.example.invalid', SUPABASE_STORAGE_KEY='sb_secret_local_no_remote_service',
        SUPABASE_STORAGE_BUCKET='unused-local-test')
    exclusive(folder / 'backend.env', ''.join(f'{name}={value}\n' for name, value in config.items() if value is not None))
    exclusive(folder / 'postgres.password', password)
    credentials = {role: {'username': 'demo_' + role, 'password': secrets.token_urlsafe(24)}
                   for role in ['recepcion', 'cobros', 'consulta']}
    exclusive(folder / 'accesos-demo.json', json.dumps(credentials, indent=2) + '\n')
    exclusive(ROOT / '.env', f'COMPOSE_FILE=compose.demo.yaml:compose.demo.local.yaml\nCOMPOSE_PROJECT_NAME={project}\nDEMO_ENV_FILE={folder}/backend.env\nDEMO_PRIVATE_DIR={folder}\nDEMO_DOMAIN=taller.localhost\n')
    print(json.dumps({'private_directory': str(folder), 'project': project, 'secrets_printed': False,
                      'backend_env_permissions': '0600', 'local_only': True}))


if __name__ == '__main__':
    main()
