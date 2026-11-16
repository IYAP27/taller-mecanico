#!/usr/bin/env python3
"""Prueba destructiva SOLO del contenedor local taller-render-prueba.
Requiere el proxy TLS y archivo privado preparados en la prueba anterior.
Crea un vehículo/recepción ficticios y simula una carga interrumpida; usa Supabase.
No reinstala, no borra datos del taller, no elimina volúmenes anteriores.
"""
import json,os,secrets,shlex,socket,ssl,subprocess,sys,time,http.client
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPSHandler,build_opener,ProxyHandler,HTTPCookieProcessor
from dotenv import dotenv_values
sys.path.insert(0,str(Path(__file__).resolve().parent))
from demo_http_runtime import HTTPSClient
from PIL import Image
from io import BytesIO
ROOT=Path(__file__).resolve().parents[1]
PRIVATE=Path.home()/'.config/taller-demo-supabase'
FOLDER=PRIVATE/'render-image-test'
DOMAIN='render.taller.localhost'; ORIGIN='https://'+DOMAIN
APP='taller-render-prueba'; TLS='taller-render-tls-prueba'; NETWORK='taller-render-prueba'

def docker(*args):
 r=subprocess.run(['sg','docker','-c',shlex.join(['docker',*args])],cwd=ROOT,text=True,capture_output=True)
 if r.returncode:raise RuntimeError('Docker: '+str(args[0])+' no completó la operación (salida privada omitida).')
 return r.stdout

def write(name,value):
 p=FOLDER/name
 fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'w') as f:f.write(value)
 return p

class LocalConnection(http.client.HTTPSConnection):
 def connect(self):
  assert self.host==DOMAIN and self.port in (None,443)
  raw=socket.create_connection(('127.0.0.1',443),self.timeout)
  self.sock=self._context.wrap_socket(raw,server_hostname=DOMAIN)
class LocalHandler(HTTPSHandler):
 def https_open(self,req):return self.do_open(LocalConnection,req,context=self._context)


def main():
 checks=[]
 def check(ok,message):
  assert ok,message
  checks.append(message)
 def exec_code(code):return json.loads(docker('exec',APP,'python','-c',code))
 def recreate():
  info=json.loads(docker('inspect',APP))[0]
  assert info['Config']['Image'] in ('taller-render:demo','taller-render:free')
  if info['State']['Running']:docker('stop',APP)
  docker('rm',APP)  # Solo contenedor de esta prueba; no elimina volúmenes.
  docker('run','-d','--name',APP,'--network',NETWORK,'--env-file',str(FOLDER/'backend.docker.env'),'taller-render:free')
 def client():
  c=HTTPSClient(ORIGIN,ssl.create_default_context(cafile=str(FOLDER/'caddy-root.crt')))
  c.opener=build_opener(ProxyHandler({}),LocalHandler(context=ssl.create_default_context(cafile=str(FOLDER/'caddy-root.crt'))),HTTPCookieProcessor(c.cookies))
  return c
 def ready():
  for _ in range(60):
   try:
    if client().get('/api/auth/sesion/').status_code==200:return
   except Exception:pass
   time.sleep(1)
  raise RuntimeError('La imagen Free no respondió por HTTPS.')
 credentials=json.loads((PRIVATE/'accesos-demo.json').read_text())
 def login(role):
  c=client();token=c.get('/api/auth/sesion/').json()['csrfToken']
  r=c.post('/api/auth/login/',credentials[role],format='json',HTTP_X_CSRFTOKEN=token,HTTP_ORIGIN=ORIGIN)
  check(r.status_code==200 and r.json()['autenticado'],'Login con CSRF '+role)
  check(r.cookies['__Host-taller_demo_session']['secure'],'Cookie Secure '+role)
  return c
 def post(c,url,body,multipart=False):
  token=c.get('/api/auth/sesion/').json()['csrfToken']
  r=c.post(url,body,format='multipart' if multipart else 'json',HTTP_X_CSRFTOKEN=token,HTTP_ORIGIN=ORIGIN)
  check(r.status_code==201,'Creación '+url+' HTTP '+str(r.status_code))
  return r.json()
 # No descartar diarios de archivos del ensayo anterior.
 info=json.loads(docker('inspect',APP))[0]
 if info['State']['Running']:
  assert docker('exec',APP,'python','-c',"from pathlib import Path;assert not list(Path('/var/data/taller/private_media/operations').glob('*.json'));print('ok')").strip()=='ok'
 recreate();ready()
 original_id=json.loads(docker('inspect',APP))[0]['Id']
 check(not json.loads(docker('inspect',APP))[0]['Mounts'],'Arranque sin ningún volumen o bind mount')
 check(client().get('/').status_code==200,'React disponible por HTTPS')
 anonymous=client()
 check(anonymous.post('/api/auth/login/',credentials['recepcion'],format='json').status_code==403,'Login sin CSRF: 403')
 receiver,reader=login('recepcion'),login('consulta')
 prior=receiver.get('/api/ordenestrabajo/3/recepcion/').json()['recepcion']['fotos'][0]['contenido_url']
 old_bytes=receiver.get(prior).content
 cars=receiver.get('/api/vehiculos/').json();source=next(x for x in cars if x['placas']=='DEMO-002')
 car=post(receiver,'/api/vehiculos/',{'id_cliente':source['id_cliente'],'placas':'FREE-'+secrets.token_hex(3).upper(),'marca':'Marca Ficticia','modelo':'Prueba Render Free','anio':2022})
 pic=BytesIO();Image.new('RGB',(48,32),'red').save(pic,'PNG')
 from django.core.files.uploadedfile import SimpleUploadedFile
 reception=post(receiver,'/api/recepciones/',{'id_vehiculo':car['id_vehiculo'],'entregado_por':'Persona Ficticia Free','motivo':'Ensayo sin disco persistente','kilometraje':100,'combustible':'1/2','fotos':SimpleUploadedFile('ficticia.png',pic.getvalue(),'image/png')},True)
 photo_url=reception['fotos'][0]['contenido_url'];photo=receiver.get(photo_url)
 check(photo.status_code==200,'Carga y consulta real en Storage privado')
 check(photo.headers.get('Cache-Control')=='private, no-store','Foto sin caché pública')
 check(reader.get(photo_url).status_code==403,'Sin permiso: 403')
 check(anonymous.get(photo_url).status_code==403,'Sin sesión: 403')
 common="""import django,json,uuid;django.setup()
from taller.demo_environment import verify_demo_database
verify_demo_database()
from taller.models import OperacionesArchivosRecepcion,FotosRecepcion,Recepciones
from taller.recepcion_journal_db import create,DatabaseJournal,recover
from django.db import connection,transaction
from django.core.files.storage import storages
"""
 check(exec_code(common+"print(json.dumps(OperacionesArchivosRecepcion.objects.count()))")==0,'Carga exitosa retira el diario PostgreSQL')
 # Mantener la transacción abierta y luego matar el contenedor entero.
 crash_code=common+"""
from io import BytesIO
from PIL import Image
from django.core.files.base import ContentFile
from threading import Event
operation=uuid.uuid4();token=int(operation.int % 2147483647)
orphan='recepciones/999/'+uuid.uuid4().hex+'.png'
keep=FotosRecepcion.objects.get(id_recepcion__id_orden_id=3).clave
with transaction.atomic():
 with connection.cursor() as c:c.execute('SELECT pg_advisory_xact_lock(74202,%s)',[token])
 journal=create(operation.hex,token,[orphan,keep])
 data=BytesIO();Image.new('RGB',(48,32),'red').save(data,'PNG')
 storages['recepciones'].save(orphan,ContentFile(data.getvalue()))
 print(json.dumps({'operation':str(operation),'orphan':orphan,'keep':keep}),flush=True)
 Event().wait(300)
"""
 args=['docker','exec',APP,'python','-u','-c',crash_code]
 worker=subprocess.Popen(['sg','docker','-c',shlex.join(args)],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 payload=worker.stdout.readline()
 assert payload, 'No se preparó la carga interrumpida.'
 crash=json.loads(payload)
 op=crash['operation']
 check(exec_code(common+f"print(json.dumps(recover(DatabaseJournal(uuid.UUID('{op}')))))")==False,'Recuperación no toca una carga activa')
 docker('kill',APP);worker.communicate(timeout=20)
 # La intención debe persistir pese al rollback y fallo al eliminar Storage.
 failure=common+f"""
from unittest.mock import patch
from taller.recepcion_files import compensate
ref=DatabaseJournal(uuid.UUID('{op}'))
assert OperacionesArchivosRecepcion.objects.filter(pk=ref.operation).exists()
assert storages['recepciones'].exists('{crash['orphan']}')
with patch.object(storages['recepciones'],'delete',side_effect=OSError('fallo controlado')) as delete:
 assert compensate(ref) is False
 delete.assert_called_once()
assert OperacionesArchivosRecepcion.objects.filter(pk=ref.operation).exists()
print(json.dumps(True))
"""
 check(json.loads(docker('run','--rm','--network',NETWORK,'--env-file',str(FOLDER/'backend.docker.env'),'taller-render:free','python','-c',failure)),'Rollback y fallo de Storage conservan el diario confirmado')
 recreate();ready()
 info=json.loads(docker('inspect',APP))[0]
 check(info['Id']!=original_id and not info['Mounts'],'Contenedor recreado sin recuperar su sistema de archivos')
 recovery=common+f"""
assert not OperacionesArchivosRecepcion.objects.filter(pk=uuid.UUID('{op}')).exists()
assert not storages['recepciones'].exists('{crash['orphan']}')
assert storages['recepciones'].exists('{crash['keep']}')
print(json.dumps(True))
"""
 check(exec_code(recovery),'Arranque recupera diario, elimina huérfana y conserva foto referenciada')
 check(receiver.get('/api/auth/sesion/').json()['autenticado'],'Sesión sobrevive a la recreación')
 check(receiver.get(photo_url).content==photo.content,'Foto nueva permanece tras recrear el contenedor')
 check(receiver.get(prior).content==old_bytes,'Foto de orden 3 conservada')
 check(login('recepcion').get(photo_url).status_code==200,'Nuevo login y consulta tras recuperación')
 print(json.dumps({'checks':len(checks),'passed':True,'url':ORIGIN,'new_order':reception['id_orden'],'no_volumes':True,'crash_recovery':True,'checks_detail':checks},ensure_ascii=False),flush=True)
 report=FOLDER/'verificacion-free.json';report.write_text(json.dumps({'checks':checks,'order':reception['id_orden'],'url':ORIGIN},ensure_ascii=False,indent=2));report.chmod(0o600)

if __name__=='__main__':
 try:main()
 except Exception as error:
  print('Prueba detenida:',type(error).__name__)
  if isinstance(error,(AssertionError,RuntimeError)):print(str(error))
  raise SystemExit(1)
