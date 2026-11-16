#!/usr/bin/env python3
"""Flujo real por Vite con sesión/CSRF y fixtures ficticias limpiadas al terminar."""
from http.cookiejar import CookieJar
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
from ciclo_test_helpers import finish_http


def main():
    cfg, expected, _ = test_configuration()
    def active_pid():
        out = subprocess.run(["ss","-ltnp","( sport = :8000 )"],capture_output=True,check=True).stdout.decode()
        return int(re.search(r"pid=(\d+)",out).group(1))
    pid = active_pid()
    env = dict(item.split("=",1) for item in Path(f"/proc/{pid}/environ").read_bytes().decode(errors="replace").split("\0") if "=" in item)
    if env.get("DJANGO_SETTINGS_MODULE") != "config.settings_test" or env.get("DB_TEST_NAME",expected) != expected:
        raise RuntimeError("El backend activo no corresponde a la copia de pruebas.")
    from config import settings as local_original
    for name, key in [("DB_NAME","NAME"),("DB_USER","USER"),("DB_PASSWORD","PASSWORD"),("DB_HOST","HOST"),("DB_PORT","PORT")]:
        if env.get(name,local_original.DATABASES["default"][key]) != local_original.DATABASES["default"][key]:
            raise RuntimeError("La configuración efectiva del backend difiere de la verificada.")
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings_test"
    import django
    django.setup()
    from django.conf import settings
    from django.contrib.auth.models import User,Group
    from django.contrib.sessions.models import Session
    from django.db import connection,transaction
    from django.utils import timezone
    from psycopg import sql
    from taller.models import Clientes,Vehiculos,Ordenestrabajo,Recepciones,AreasTaller,UbicacionesVehiculo,MovimientosVehiculo
    from taller.models import OperacionesOrden
    from taller.ubicacion_service import lock_yard
    from taller.models import Mecanicos
    logging.disable(logging.CRITICAL)
    def guard():
        verify_destination(connection)
        if active_pid() != pid:raise RuntimeError("El backend cambió durante la comprobación HTTP.")
    def snapshot():
        verify_destination(connection)
        result={}
        for name in ["mecanicos","clientes","vehiculos","ordenestrabajo","recepciones","fotosrecepcion","areastaller","ubicacionesvehiculo","movimientosvehiculo","auth_user","auth_user_groups","django_session","pagos","refaccionesorden","detallecompra"]:
            with connection.cursor() as c:
                c.execute(sql.SQL("SELECT count(*),md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text)::text,'[]')) FROM {} t").format(sql.Identifier(name)))
                result[name]=c.fetchone()
        return result
    before=snapshot()
    jar=CookieJar();opener=build_opener(HTTPCookieProcessor(jar));anon=build_opener()
    csrf=None;session_key=None
    def request(method,path,data=None,anonymous=False):
        if method!="GET":guard()
        headers={"Accept":"application/json","Origin":"http://localhost:5173"}
        if csrf:headers["X-CSRFToken"]=csrf
        body=None
        if data is not None:headers["Content-Type"]="application/json";body=json.dumps(data).encode()
        try:
            response=(anon if anonymous else opener).open(Request("http://127.0.0.1:5173"+path,data=body,headers=headers,method=method),timeout=15)
        except HTTPError as exc:response=exc
        with response:
            raw=response.read()
            return response.status,json.loads(raw) if raw else None
    mechanic=None
    user=customer=None;vehicles=[];orders=[];areas=[];statuses={}
    nonce=uuid.uuid4().hex[:8];password=secrets.token_urlsafe(40)
    try:
        guard();user=User.objects.create_user(username="areas_http_"+nonce,password=password)
        guard();user.groups.add(Group.objects.get(name="Recepción"))
        guard();customer=Clientes.objects.create(nombre="Cliente Ficticio Áreas HTTP",telefono="5550000000")
        for i in range(2):
            guard();vehicles.append(Vehiculos.objects.create(id_cliente=customer,placas=f"H{i}{nonce}",marca="Ficticia",modelo="Prueba",anio=2020))
        guard();legacy=Ordenestrabajo.objects.create(id_vehiculo=vehicles[1],id_mecanico=None,fecha=timezone.localdate(),motivo="Orden anterior ficticia HTTP",estado="Pendiente");orders.append(legacy.pk)
        code,data=request("GET","/api/auth/sesion/");assert code==200;csrf=data["csrfToken"]
        code,data=request("POST","/api/auth/login/",{"username":user.username,"password":password});assert code==200
        csrf=data["csrfToken"];session_key=next(cookie.value for cookie in jar if cookie.name==settings.SESSION_COOKIE_NAME)
        code,_=request("GET","/api/areas/",anonymous=True);assert code==403;statuses["GET áreas sin sesión"]=code
        for label,active in [("A",True),("B",True),("Inactiva",False)]:
            code,data=request("POST","/api/areas/",{"nombre":f"Área Ficticia HTTP {label} {nonce}","capacidad":1,"activo":active})
            assert code==201;areas.append(data["id_area"])
        statuses["POST catálogo ficticio"]=201
        base={"entregado_por":"Persona Ficticia HTTP","motivo":"Ingreso ficticio HTTP","kilometraje":0,"combustible":"1/2"}
        code,data=request("POST","/api/recepciones/",{**base,"id_vehiculo":vehicles[0].pk,"id_area":areas[0]});assert code==201
        order1=data["id_orden"];orders.append(order1);statuses["POST recepción con área"]=code
        guard();mechanic=Mecanicos.objects.create(nombre='Mecánico Ficticio HTTP',telefono='5550000001',especialidad='Pruebas')
        code,_=request('POST',f'/api/ordenestrabajo/{order1}/asignar-mecanico/',{'id_mecanico':mechanic.pk});assert code==200
        code,data=request("GET",f"/api/areas/{areas[0]}/");assert code==200 and data["ocupacion"]==1 and data["disponibles"]==0 and data["vehiculos"][0]["id_orden"]==order1
        statuses["GET capacidad y vehículos presentes"]=code
        count=Ordenestrabajo.objects.count()
        for area in [areas[0],areas[2]]:
            code,_=request("POST","/api/recepciones/",{**base,"id_vehiculo":vehicles[1].pk,"id_area":area});assert code==409
            assert Ordenestrabajo.objects.count()==count
        statuses["POST recepción llena/inactiva sin orden parcial"]=409
        code,data=request("POST","/api/recepciones/",{**base,"id_vehiculo":vehicles[1].pk});assert code==201
        order2=data["id_orden"];orders.append(order2);statuses["POST recepción sin área"]=code
        code,data=request("GET","/api/areas/sin-asignar/");assert code==200 and any(row["id_orden"]==order2 for row in data)
        code,data=request("GET","/api/areas/tablero/");assert code==200
        assert any(item["id_orden"]==order1 for area in data["areas"] for item in area["vehiculos"]) and any(item["id_orden"]==order2 for item in data["sin_asignar"])
        statuses["GET tablero coherente"]=code
        code,data=request("GET",f"/api/ordenestrabajo/{legacy.pk}/ubicacion/");assert code==200 and data["situacion"]=="sin_registro" and data["historial"]==[]
        statuses["GET orden anterior sin ubicación inventada"]=code
        code,data=request("POST",f"/api/ordenestrabajo/{order1}/mover/",{"accion":"mover","id_area":areas[1],"observacion":"Traslado ficticio HTTP"});assert code==201
        assert data["historial"][0]["origen"]==areas[0] and data["area_actual"]["id_area"]==areas[1]
        statuses["POST traslado e historial"]=code
        code,_=request("PATCH",f"/api/areas/{areas[1]}/",{"activo":False});assert code==409
        statuses["PATCH desactivar ocupada"]=code
        code,_=finish_http(request,order1);assert code==201
        code,data=request("GET",f"/api/areas/{areas[1]}/");assert code==200 and data["ocupacion"]==1
        code,data=request("POST",f"/api/ordenestrabajo/{order1}/mover/",{"accion":"salida","observacion":"Salida ficticia HTTP"});assert code==201
        assert data["situacion"]=="fuera" and data["orden"]["estado"]=="Terminada" and len(data["historial"])==3
        statuses["POST salida conserva reparación e historial"]=code
        code,_=request("PATCH",f"/api/areas/{areas[1]}/",{"activo":False});assert code==200
        code,_=request("DELETE",f"/api/areas/{areas[1]}/");assert code==409
        statuses["DELETE área con historial"]=code
        code,_=request("POST",f"/api/ordenestrabajo/{order2}/mover/",{"accion":"mover","id_area":areas[0]});assert code==201
        code,_=request("POST",f"/api/ordenestrabajo/{order2}/mover/",{"accion":"salida"});assert code==201
        code,_=request("POST","/api/auth/logout/",{});assert code==200
    finally:
        verify_destination(connection)
        with transaction.atomic():
            lock_yard()
            OperacionesOrden.objects.filter(id_orden_id__in=orders).delete()
            UbicacionesVehiculo.objects.filter(id_orden_id__in=orders).delete()
            MovimientosVehiculo.objects.filter(id_orden_id__in=orders).delete()
            Recepciones.objects.filter(id_orden_id__in=orders,usuario_recibe=user).delete()
            Ordenestrabajo.objects.filter(pk__in=orders).delete()
            AreasTaller.objects.filter(pk__in=areas).delete()
            for vehicle in vehicles:vehicle.delete()
            if customer:customer.delete()
            if session_key:Session.objects.filter(session_key=session_key).delete()
            if mechanic:mechanic.delete()
            if user:user.delete()
    preserved=snapshot()==before
    assert preserved
    print(json.dumps({"database":expected,"http_checks":statuses,"existing_records_preserved":preserved,"fictitious_areas_receipts_orders_sessions_removed":True},ensure_ascii=False))
    connection.close()


if __name__=="__main__":
    try:main()
    except Exception as exc:
        print(f"Verificación HTTP detenida: {type(exc).__name__}; detalles sensibles omitidos.",file=sys.stderr)
        sys.exit(1)
