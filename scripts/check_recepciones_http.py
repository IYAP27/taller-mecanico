#!/usr/bin/env python3
"""Prueba con sesión/CSRF y Vite activos; solo fixtures propias en .env.pruebas."""
from io import BytesIO
from http.cookiejar import CookieJar
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import Request, build_opener, HTTPCookieProcessor
import uuid

from test_db_guard import test_configuration, verify_destination


def main():
    cfg, expected, original = test_configuration()
    def backend_pid():
        output = subprocess.run(["ss","-ltnp","( sport = :8000 )"],capture_output=True,check=True).stdout.decode()
        return int(re.search(r"pid=(\d+)",output).group(1))
    pid = backend_pid()
    env = dict(v.split("=",1) for v in Path(f"/proc/{pid}/environ").read_bytes().decode(errors="replace").split("\0") if "=" in v)
    if env.get("DJANGO_SETTINGS_MODULE") != "config.settings_test" or env.get("DB_TEST_NAME",expected) != expected:
        raise RuntimeError("El servidor activo no usa la configuración esperada de pruebas.")
    # No basta el módulo: verificar los parámetros efectivos del proceso activo.
    from config import settings as local_original
    for variable, key in [("DB_NAME","NAME"),("DB_USER","USER"),("DB_PASSWORD","PASSWORD"),("DB_HOST","HOST"),("DB_PORT","PORT")]:
        if env.get(variable,local_original.DATABASES["default"][key]) != local_original.DATABASES["default"][key]:
            raise RuntimeError("La configuración efectiva del proceso difiere de la verificada.")
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings_test"
    import django
    django.setup()
    from django.conf import settings
    from django.contrib.auth.models import User, Group
    from django.contrib.sessions.models import Session
    from django.core.files.storage import storages
    from django.db import connection, transaction
    from django.utils import timezone
    from psycopg import sql
    from PIL import Image
    from taller.models import Clientes, Vehiculos, Mecanicos, Ordenestrabajo, Recepciones, FotosRecepcion, UbicacionesVehiculo, MovimientosVehiculo
    from taller.recepcion_files import create_journal, recover_journal

    logging.disable(logging.CRITICAL)
    def guard():
        verify_destination(connection)
        if backend_pid() != pid:
            raise RuntimeError("Cambió el proceso de backend durante la prueba.")
    def snapshot():
        guard()
        result = {}
        for name in ["clientes","vehiculos","mecanicos","ordenestrabajo","recepciones","fotosrecepcion","auth_user","auth_user_groups","django_session","pagos","refaccionesorden","detallecompra","areastaller","ubicacionesvehiculo","movimientosvehiculo"]:
            with connection.cursor() as cursor:
                cursor.execute(sql.SQL("SELECT count(*),md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text)::text,'[]')) FROM {} t").format(sql.Identifier(name)))
                result[name] = cursor.fetchone()
        return result
    jar = CookieJar()
    opener = build_opener(HTTPCookieProcessor(jar))
    anonymous = build_opener()
    csrf = None
    session_key = None
    def send(method, path, data=None, files=None, anonymous_request=False, port=5173, include_csrf=True):
        if method != "GET":guard()
        headers = {"Accept":"application/json","Origin":"http://localhost:5173"}
        if csrf and include_csrf:headers["X-CSRFToken"] = csrf
        body = None
        if files is not None:
            boundary = "taller" + uuid.uuid4().hex
            headers["Content-Type"] = "multipart/form-data; boundary=" + boundary
            chunks = []
            for name, value in data.items():
                chunks.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
            for name, raw, mime in files:
                chunks.extend([f'--{boundary}\r\nContent-Disposition: form-data; name="fotos"; filename="{name}"\r\nContent-Type: {mime}\r\n\r\n'.encode(),raw,b"\r\n"])
            chunks.append(f"--{boundary}--\r\n".encode())
            body = b"".join(chunks)
        elif data is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(data).encode()
        try:
            response = (anonymous if anonymous_request else opener).open(Request(f"http://127.0.0.1:{port}"+path,data=body,headers=headers,method=method),timeout=20)
        except HTTPError as exc:
            response = exc
        with response:
            return response.status,response.read(),{k.lower():v for k,v in response.headers.items()}

    before = snapshot()
    nonce = secrets.token_hex(5)
    user = customer = vehicle = mechanic = None
    reception_id = order_id = legacy_id = None
    keys = []
    statuses = {}
    try:
        guard()
        password = secrets.token_urlsafe(40)
        user = User.objects.create_user(username="receptor_http_"+nonce,password=password)
        guard(); user.groups.add(Group.objects.get(name="Recepción"))
        guard(); customer = Clientes.objects.create(nombre="Cliente Ficticio HTTP",telefono="5550000000")
        guard(); vehicle = Vehiculos.objects.create(id_cliente=customer,placas="F-"+nonce,marca="Ficticia",modelo="Prueba",anio=2020)
        guard(); mechanic = Mecanicos.objects.create(nombre="Mecánico Ficticio",telefono="5550000001",especialidad="Pruebas")
        guard(); legacy = Ordenestrabajo.objects.create(id_vehiculo=vehicle,id_mecanico=None,fecha=timezone.localdate(),motivo="Orden anterior ficticia HTTP",estado="Pendiente")
        legacy_id = legacy.pk
        status,raw,_ = send("GET","/api/auth/sesion/"); assert status == 200
        csrf = json.loads(raw)["csrfToken"]
        status,raw,_ = send("POST","/api/auth/login/",{"username":user.username,"password":password}); assert status == 200
        login = json.loads(raw); csrf = login["csrfToken"]
        assert login["permisos_recepcion"] == {"crear":True,"consultar":True}
        session_key = next(c.value for c in jar if c.name == settings.SESSION_COOKIE_NAME)
        payload = {"id_vehiculo":str(vehicle.pk),"entregado_por":"Persona Ficticia","motivo":"Falla ficticia HTTP","kilometraje":"54321","combustible":"3/4","fotos_descripciones":json.dumps(["Frente ficticio","Costado ficticio"])}
        files = []
        for fmt,ext,mime in [("JPEG","jpg","image/jpeg"),("WEBP","webp","image/webp")]:
            out = BytesIO()
            with Image.new("RGB",(24,16),"blue") as image:image.save(out,format=fmt)
            files.append(("ficticia."+ext,out.getvalue(),mime))
        status,_,_ = send("POST","/api/recepciones/",payload,include_csrf=False)
        assert status == 403; statuses["POST sin CSRF"] = status
        status,raw,_ = send("POST","/api/recepciones/",payload,files=files)
        assert status == 201
        data = json.loads(raw); reception_id = data["id_recepcion"]; order_id = data["id_orden"]
        assert data["usuario_recibe"] == user.pk and len(data["fotos"]) == 2
        statuses["POST recepción y fotos"] = status
        keys = list(FotosRecepcion.objects.filter(id_recepcion_id=reception_id).values_list("clave",flat=True))
        for id_, expected_receipt in [(order_id,True),(legacy_id,False)]:
            status,raw,_ = send("GET",f"/api/ordenestrabajo/{id_}/recepcion/")
            assert status == 200 and bool(json.loads(raw)["recepcion"]) == expected_receipt
        statuses["GET recepción y orden anterior"] = 200
        status,raw,_ = send("PATCH",f"/api/ordenestrabajo/{order_id}/",{"id_mecanico":mechanic.pk})
        assert status == 200 and json.loads(raw)["id_mecanico"] == mechanic.pk
        statuses["PATCH asignar mecánico"] = status
        for item in data["fotos"]:
            status,raw,headers = send("GET",item["contenido_url"])
            assert status == 200 and headers["cache-control"] == "private, no-store"
            with Image.open(BytesIO(raw)) as image:assert image.size == (24,16)
            statuses["GET foto privada autenticada"] = status
            status,_,_ = send("GET",item["contenido_url"],anonymous_request=True)
            assert status == 403; statuses["GET foto sin sesión"] = status
        for key in keys:
            assert storages["recepciones"].exists(key)
            status,_,_ = send("GET","/@fs"+str(Path(settings.RECEPCIONES_PRIVATE_ROOT)/key),anonymous_request=True)
            assert status in (403,404); statuses["GET archivo directo Vite"] = status
            status,_,_ = send("GET","/private_media/"+key,anonymous_request=True,port=8000)
            assert status == 404; statuses["GET archivo directo Django"] = status
        counts = (Ordenestrabajo.objects.count(),Recepciones.objects.count(),FotosRecepcion.objects.count())
        invalid = {**payload,"fotos_descripciones":json.dumps(["Archivo falso"])}
        status,_,_ = send("POST","/api/recepciones/",invalid,files=[("falsa.png",b"no es una imagen","image/png")])
        assert status == 400 and counts == (Ordenestrabajo.objects.count(),Recepciones.objects.count(),FotosRecepcion.objects.count())
        statuses["POST contenido falso sin filas parciales"] = status
        status,_,_ = send("POST","/api/auth/logout/",{}); assert status == 200
    finally:
        # Limpiar nuestras fixtures de la copia aunque el autoreloader haya
        # cambiado de PID; la limpieza directa nunca se envía al servidor HTTP.
        verify_destination(connection)
        journal = None
        with transaction.atomic():
            verify_destination(connection)
            if reception_id is not None:
                keys = list(FotosRecepcion.objects.filter(id_recepcion_id=reception_id).values_list("clave",flat=True))
                operation = uuid.uuid4().hex
                token = int.from_bytes(hashlib.sha256(operation.encode()).digest()[:4],"big") & 0x7fffffff
                with connection.cursor() as cursor:cursor.execute("SELECT pg_advisory_xact_lock(%s,%s)",[74202,token])
                if keys:journal = create_journal(operation,token,keys)
                FotosRecepcion.objects.filter(id_recepcion_id=reception_id).delete()
                Recepciones.objects.filter(pk=reception_id,usuario_recibe=user).delete()
            for id_ in (order_id,legacy_id):
                if id_ is not None:
                    UbicacionesVehiculo.objects.filter(id_orden_id=id_).delete()
                    MovimientosVehiculo.objects.filter(id_orden_id=id_).delete()
                    Ordenestrabajo.objects.filter(pk=id_,id_vehiculo=vehicle).delete()
            if vehicle:vehicle.delete()
            if customer:customer.delete()
            if mechanic:mechanic.delete()
            if session_key:Session.objects.filter(session_key=session_key).delete()
            if user:user.delete()
        if journal:assert recover_journal(journal)
    preserved = snapshot() == before
    assert preserved and all(not storages["recepciones"].exists(key) for key in keys)
    print(json.dumps({"database":expected,"http_checks":statuses,"existing_records_preserved":preserved,"fictitious_records_sessions_photos_removed":True},ensure_ascii=False))
    connection.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Verificación HTTP detenida: {type(exc).__name__}; detalles sensibles omitidos.",file=sys.stderr)
        sys.exit(1)
