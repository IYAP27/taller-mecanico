#!/usr/bin/env python3
"""Carga accesos ficticios al PostgreSQL local por stdin, sin claves en argumentos/salida."""
import json
from pathlib import Path
import shlex
import subprocess
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
CODE = '''
import json,os,sys,django
django.setup()
from django.conf import settings
from django.contrib.auth.models import User,Group
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from taller.demo_environment import verify_demo_database
assert settings.SETTINGS_MODULE=='config.settings_demo_local'
assert os.environ.get('TALLER_DEMO_LOCAL_TEST')=='true'
verify_demo_database()
values=json.load(sys.stdin)
assert set(values)=={'recepcion','cobros','consulta'}
with transaction.atomic():
 for role,data in values.items():
  assert data['username']=='demo_'+role
  user=User.objects.filter(username=data['username']).first()
  if user:
   assert user.check_password(data['password']) and not user.is_staff and not user.is_superuser
  else:
   user=User(username=data['username'],is_staff=False,is_superuser=False)
   validate_password(data['password'],user)
   user.set_password(data['password']);user.save()
   if role in ('recepcion','cobros'):
    user.groups.add(Group.objects.get(name='Recepción' if role=='recepcion' else 'Cobros demo'))
print('Tres cuentas ficticias preparadas sin privilegios de administrador.')
'''


if __name__ == '__main__':
    config = dotenv_values(ROOT / '.env')
    folder = Path(config['DEMO_PRIVATE_DIR'])
    accounts = json.loads((folder / 'accesos-demo.json').read_text())
    cmd = ['docker', 'compose', 'run', '--rm', '-T', '--no-deps', 'backend', 'python', '-c', CODE]
    result = subprocess.run(['sg', 'docker', '-c', shlex.join(cmd)], cwd=ROOT,
                            input=json.dumps(accounts), text=True, capture_output=True)
    if result.returncode:
        raise SystemExit('No se pudieron preparar las cuentas; detalles privados omitidos.')
    print('Tres cuentas ficticias preparadas. Credenciales conservadas únicamente en el archivo privado.')
