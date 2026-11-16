#!/usr/bin/env python3
"""Ensayo API real con perfil Render; crea UNA recepción ficticia con foto.

No prueba Docker ni el proxy. No instala, reinicia ni limpia la base.
"""
import argparse
from io import BytesIO
import json
import os
from pathlib import Path
import sys
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--env-file', type=Path, required=True)
    parser.add_argument('--accounts-file', type=Path, required=True)
    args = parser.parse_args()
    load_dotenv(args.env_file, override=True)
    os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings_render'
    os.environ['DEMO_PRIVATE_ROOT'] = str(args.env_file.parent / 'private_media')
    sys.path.insert(0, str(ROOT / 'backend'))
    import django
    django.setup()
    from django.conf import settings
    from django.core.management import call_command
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.test import Client
    from PIL import Image
    from taller.models import FotosRecepcion
    call_command('check_demo_access')
    call_command('check_demo_storage')
    credentials = json.loads(args.accounts_file.read_text())
    origin = 'https://' + settings.DEMO_DOMAIN

    def client():
        return Client(enforce_csrf_checks=True, HTTP_HOST=settings.DEMO_DOMAIN)

    def login(role):
        c = client()
        r = c.get('/api/auth/sesion/', secure=True)
        token = r.json()['csrfToken']
        r = c.post('/api/auth/login/', credentials[role], content_type='application/json',
                   secure=True, HTTP_X_CSRFTOKEN=token, HTTP_ORIGIN=origin)
        assert r.status_code == 200 and r.json()['autenticado'], 'Login fallido.'
        cookie = r.cookies[settings.SESSION_COOKIE_NAME]
        assert cookie['secure'] and cookie['httponly'] and cookie['samesite'] == 'Lax'
        return c

    anonymous = client()
    assert anonymous.post('/api/auth/login/', credentials['recepcion'],
                          content_type='application/json', secure=True).status_code == 403
    receiver, reader = login('recepcion'), login('consulta')
    # Conservar las fotos existentes y comprobar que no se sobrescriben.
    old_photos = set(FotosRecepcion.objects.values_list('pk', 'clave'))
    cars = receiver.get('/api/vehiculos/', secure=True)
    assert cars.status_code == 200
    car = next(row for row in cars.json() if row['placas'] == 'DEMO-002')
    image = BytesIO()
    Image.new('RGB', (48, 32), 'red').save(image, 'PNG')
    token = receiver.get('/api/auth/sesion/', secure=True).json()['csrfToken']
    r = receiver.post('/api/recepciones/', {
        'id_vehiculo': car['id_vehiculo'], 'entregado_por': 'Persona Ficticia Render',
        'motivo': 'Validación del perfil Render con Supabase', 'kilometraje': 100,
        'combustible': '1/2', 'fotos': SimpleUploadedFile('ficticia.png', image.getvalue(), 'image/png'),
    }, secure=True, HTTP_X_CSRFTOKEN=token, HTTP_ORIGIN=origin)
    assert r.status_code == 201, f'Recepción: HTTP {r.status_code}.'
    data = r.json()
    route = data['fotos'][0]['contenido_url']

    def photo_bytes(c):
        response = c.get(route, secure=True)
        assert response.status_code == 200, f'Foto: HTTP {response.status_code}.'
        assert response['Cache-Control'] == 'private, no-store'
        return b''.join(response.streaming_content)

    photo = photo_bytes(receiver)
    with Image.open(BytesIO(photo)) as decoded:
        assert decoded.size == (48, 32) and decoded.format == 'PNG'
    assert photo_bytes(login('recepcion')) == photo
    assert reader.get(route, secure=True).status_code == 403
    assert anonymous.get(route, secure=True).status_code == 403
    assert old_photos.issubset(set(FotosRecepcion.objects.values_list('pk', 'clave')))
    print(json.dumps({'perfil': 'config.settings_render', 'login_csrf': True,
        'cookies_seguras': True, 'orden_creada': data['id_orden'], 'foto_supabase': True,
        'reapertura': True, 'sin_permiso_403': True, 'anonimo_403': True,
        'fotos_anteriores_conservadas': True, 'contenedor_probado': False}))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print('Verificación detenida:', type(error).__name__)
        if isinstance(error, AssertionError):
            print(str(error))
        raise SystemExit(1)
