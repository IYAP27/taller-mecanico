#!/usr/bin/env python3
"""Verifica Caddy/Gunicorn reales en loopback; conserva una orden ficticia completa."""
from io import BytesIO
import json
from pathlib import Path
import re
import shlex
import ssl
import subprocess
import sys
import uuid
from urllib.parse import urlencode
from dotenv import dotenv_values
from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from demo_http_runtime import HTTPSClient

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = 'https://taller.localhost:8443'


def docker(*args):
    result = subprocess.run(['sg', 'docker', '-c', shlex.join(['docker', *args])], cwd=ROOT,
                            capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError('Falló una operación Docker; detalles privados omitidos.')
    return result.stdout


def main():
    local = dotenv_values(ROOT / '.env')
    folder = Path(local['DEMO_PRIVATE_DIR'])
    config = dotenv_values(folder / 'backend.env')
    credentials = json.loads((folder / 'accesos-demo.json').read_text())
    assert config['TALLER_DEMO_LOCAL_TEST'] == 'true' and config['DEMO_DB_HOST'] == 'postgres'
    assert config['DEMO_DB_NAME'] == 'taller_demo_local'
    assert (folder.stat().st_mode & 0o777) == 0o700
    for name in ['backend.env', 'postgres.password', 'accesos-demo.json']:
        assert ((folder / name).stat().st_mode & 0o777) == 0o600
    containers = {}
    for service in ['web', 'backend', 'postgres']:
        identifier = docker('compose', 'ps', '-q', service).strip()
        assert identifier, 'Un servicio local no está en ejecución.'
        containers[service] = json.loads(docker('inspect', identifier))[0]
    published = containers['web']['HostConfig']['PortBindings']
    assert set(published) == {'80/tcp', '443/tcp'}
    assert all(p['HostIp'] == '127.0.0.1' for rows in published.values() for p in rows)
    assert not containers['backend']['HostConfig']['PortBindings']
    assert not containers['postgres']['HostConfig']['PortBindings']
    web_env = dict(item.split('=', 1) for item in containers['web']['Config']['Env'])
    assert not any(name.startswith(('SUPABASE_', 'DEMO_DB_', 'DJANGO_SECRET')) for name in web_env)
    check_code = "import django,json;django.setup();from taller.demo_environment import verify_demo_database;from django.conf import settings;from pathlib import Path;verify_demo_database();assert settings.SETTINGS_MODULE=='config.settings_demo_local';assert b'gunicorn' in Path('/proc/1/cmdline').read_bytes();print(json.dumps({'db':settings.DATABASES['default']['NAME'],'identity_verified':True,'gunicorn_pid_1':True}))"
    db = json.loads(docker('compose', 'exec', '-T', 'backend', 'python', '-c', check_code))
    ca = folder / 'caddy-root.crt'
    docker('compose', 'cp', 'web:/data/caddy/pki/authorities/local/root.crt', str(ca))
    ca.chmod(0o600)
    context = ssl.create_default_context(cafile=str(ca))
    checks = 0

    def check(condition, message):
        nonlocal checks
        assert condition, message
        checks += 1

    def client():
        return HTTPSClient(ORIGIN, context, connect_localhost=True)

    anonymous = client()
    page = anonymous.get('/')
    check(page.status_code == 200 and b'<div id="root"></div>' in page.content, 'React no se sirve por HTTPS.')
    assets = re.findall(rb'(?:src|href)="(/assets/[^"]+)"', page.content)
    public = [page.content]
    for asset in assets:
        result = anonymous.get(asset.decode())
        check(result.status_code == 200, 'Falta un asset de React.')
        public.append(result.content)
    check(bool(assets), 'El HTML no referencia assets compilados.')
    private_values = [config[key] for key in ['DJANGO_SECRET_KEY', 'DEMO_DB_PASSWORD', 'SUPABASE_STORAGE_KEY']]
    check(all(value.encode() not in content for value in private_values for content in public), 'Hay un secreto en un archivo público.')
    check(anonymous.get('/static/admin/css/base.css').status_code == 200, 'Falta un estático de Django.')
    for route in ['/.env', '/private_media/foto.png', '/media/foto.png']:
        check(anonymous.get(route).status_code == 404, 'Una ruta privada es pública.')
    session = anonymous.get('/api/auth/sesion/')
    check(session.status_code == 200 and not session.json()['autenticado'], 'La API no responde bajo Caddy.')
    csrf = session.json()['csrfToken']
    check(anonymous.post('/api/auth/login/', credentials['recepcion'], format='json').status_code == 403, 'CSRF no protege el login.')
    check(anonymous.post('/api/auth/login/', credentials['recepcion'], format='json', HTTP_X_CSRFTOKEN=csrf,
        HTTP_ORIGIN='https://otro.example.invalid').status_code == 403, 'Se aceptó un origen ajeno.')

    def login(role):
        c = client()
        token = c.get('/api/auth/sesion/').json()['csrfToken']
        result = c.post('/api/auth/login/', credentials[role], format='json', HTTP_X_CSRFTOKEN=token, HTTP_ORIGIN=ORIGIN)
        check(result.status_code == 200 and result.json()['autenticado'], 'Falló el login real de una cuenta de demo.')
        cookie = result.cookies['__Host-taller_demo_session']
        check(bool(cookie['secure']) and bool(cookie['httponly']) and cookie['samesite'] == 'Lax', 'La cookie de sesión no conserva su protección.')
        return c

    def get(c, route):
        result = c.get(route)
        check(result.status_code == 200, f'Falló una consulta de la demo: {route}.')
        return result.json()

    def post(c, route, data, expected=201, multipart=False):
        token = get(c, '/api/auth/sesion/')['csrfToken']
        result = c.post(route, data, format='multipart' if multipart else 'json', HTTP_X_CSRFTOKEN=token, HTTP_ORIGIN=ORIGIN)
        check(result.status_code == expected, f'Respuesta inesperada en {route}: {result.status_code}, esperado {expected}.')
        return result.json()

    receiver, cashier, reader = [login(role) for role in ['recepcion', 'cobros', 'consulta']]
    check(get(receiver, '/api/inicio/')['recibir_vehiculo']['permitido'], 'Recepción no tiene su acceso en Inicio.')
    check(not get(cashier, '/api/inicio/')['recibir_vehiculo']['permitido'], 'Cobros obtuvo permiso de recepción.')
    check(not get(receiver, '/api/auth/sesion/')['permisos_cobros']['cobrar'], 'Recepción obtuvo permisos financieros.')
    car = next(row for row in get(receiver, '/api/vehiculos/') if row['placas'] == 'DEMO-001')
    area = get(receiver, '/api/areas/')[0]
    service = get(receiver, '/api/servicios/')[0]
    part = get(receiver, '/api/refacciones/')[0]
    mechanic = get(receiver, '/api/mecanicos/')[0]
    def stock():
        return next(row['disponible'] for row in get(receiver, '/api/refacciones/inventario/') if row['id_refaccion'] == part['id_refaccion'])
    before_stock = stock()
    check(before_stock > 0, 'La base ficticia ya no tiene stock para otro ensayo.')
    picture = BytesIO()
    Image.new('RGB', (48, 32), 'red').save(picture, 'PNG')
    reception = post(receiver, '/api/recepciones/', {'id_vehiculo': car['id_vehiculo'], 'id_area': area['id_area'],
        'entregado_por': 'Persona Ficticia Contenedores', 'motivo': 'Prueba Docker local', 'kilometraje': 100, 'combustible': '1/2',
        'fotos': SimpleUploadedFile('ficticia.png', picture.getvalue(), content_type='image/png')}, multipart=True)
    order = reception['id_orden']
    photo_url = reception['fotos'][0]['contenido_url']
    check(photo_url.startswith('/api/recepciones/'), 'La foto usa una URL externa.')
    photo = receiver.get(photo_url)
    check(photo.status_code == 200, 'Recepción no pudo consultar la fotografía.')
    with Image.open(BytesIO(photo.content)) as image:
        check(image.format == 'PNG' and image.size == (48, 32), 'La respuesta no contiene la foto recibida.')
    check(photo.headers.get('Cache-Control') == 'private, no-store', 'La foto permite caché pública.')
    for denied in [anonymous, cashier, reader]:
        check(denied.get(photo_url).status_code == 403, 'La foto fue accesible sin permiso.')
    for query in ['DEMO001', 'DEMO-001', f'#{order}', reception['folio']]:
        results = get(receiver, '/api/buscar/?' + urlencode({'q': query}))['resultados']
        check(any(row['tipo'] == 'orden' and row['id'] == order for row in results), 'El buscador no encuentra la orden ficticia.')
    post(receiver, '/api/diagnosticos/', {'id_orden': order, 'descripcion': 'Hallazgo ficticio Docker', 'trabajo_recomendado': 'Servicio y pieza ficticios'})
    post(receiver, f'/api/ordenestrabajo/{order}/asignar-mecanico/', {'id_mecanico': mechanic['id_mecanico']}, 200)
    budget = post(receiver, '/api/presupuestos/', {'id_orden': order, 'partidas': [
        {'tipo': 'servicio', 'id_servicio': service['id_servicio'], 'cantidad': 1}, {'tipo': 'refaccion', 'id_refaccion': part['id_refaccion'], 'cantidad': 1}]})
    budget = post(receiver, f"/api/presupuestos/{budget['id_presupuesto']}/emitir/", {'revision': budget['revision']}, 200)
    budget = post(receiver, f"/api/presupuestos/{budget['id_presupuesto']}/decision/", {'revision': budget['revision'], 'decision': 'Autorizado', 'persona': 'Persona Ficticia', 'medio': 'presencial'}, 200)
    check(stock() == before_stock, 'Cotizar o autorizar consumió inventario.')
    for line in budget['partidas']:
        execution = {'id_orden': order, 'id_partida': line['id_partida'], 'cantidad': 1, 'clave_operacion': str(uuid.uuid4())}
        post(receiver, '/api/ejecuciones/', execution)
        post(receiver, '/api/ejecuciones/', execution, 200)
    check(stock() == before_stock - 1, 'El stock no se descontó una sola vez.')
    post(receiver, '/api/ciclo-ordenes/', {'id_orden': order, 'tipo': 'terminar', 'clave_operacion': str(uuid.uuid4())})
    post(receiver, '/api/ciclo-ordenes/', {'id_orden': order, 'tipo': 'entregar', 'clave_operacion': str(uuid.uuid4()), 'recibe_nombre': 'Persona Ficticia'}, 409)
    payment = {'id_orden': order, 'clave_operacion': str(uuid.uuid4()), 'monto': budget['total'], 'metodo': 'Efectivo'}
    post(receiver, '/api/pagos/', payment, 403)
    post(reader, '/api/pagos/', payment, 403)
    post(cashier, '/api/pagos/', payment)
    post(cashier, '/api/pagos/', payment, 200)
    post(receiver, '/api/ciclo-ordenes/', {'id_orden': order, 'tipo': 'entregar', 'clave_operacion': str(uuid.uuid4()), 'recibe_nombre': 'Persona Ficticia'})
    fresh = login('recepcion')
    check(fresh.get(photo_url).content == photo.content, 'La foto no permanece al volver a iniciar sesión.')
    cycle = get(fresh, f'/api/ciclo-ordenes/?id_orden={order}')
    check(cycle['entregada'] and cycle['resumen']['saldo_pendiente'] == '0.00' and cycle['resumen']['saldo_a_favor'] == '0.00', 'La entrega o saldos no permanecen.')
    location = get(fresh, f'/api/ordenestrabajo/{order}/ubicacion/')
    check(location['situacion'] == 'fuera', 'El vehículo sigue dentro tras entregar.')
    check(sum(row['tipo'] == 'salida' for row in location['historial']) == 1, 'La salida física se duplicó.')
    report = {'origin': ORIGIN, 'checks': checks, 'container_images_used': True, 'caddy_tls_verified': True,
        'gunicorn_pid_1': True, 'database': db['db'], 'database_identity_verified': True,
        'loopback_only': True, 'backend_secrets_not_public': True, 'photo_permissions_verified': True,
        'order_id': order, 'reception_folio': reception['folio'], 'full_flow_completed': True,
        'supabase_used': False, 'containers_left_running': True}
    (folder / 'verificacion.json').write_text(json.dumps(report, indent=2) + '\n')
    (folder / 'verificacion.json').chmod(0o600)
    print(json.dumps(report))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        import traceback
        frames = [(Path(frame.filename).name, frame.lineno) for frame in traceback.extract_tb(exc.__traceback__)]
        print(json.dumps({'error_type': type(exc).__name__, 'location': frames,
            'check': str(exc) if isinstance(exc, AssertionError) else 'detalles privados omitidos'}), file=sys.stderr)
        sys.exit(1)
