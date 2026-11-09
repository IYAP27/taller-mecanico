#!/usr/bin/env python3
"""Compatibilidad real por Vite, sesión y CSRF; limpieza de fixtures ficticias."""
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
    from taller.models import (Clientes,Vehiculos,Ordenestrabajo,Refacciones,Categoriasrefacciones,
        Proveedores,Compras,Detallecompra,Refaccionesorden,ValidacionesCompatibilidad)
    from taller.compatibilidad import lock_compatibilidad
    logging.disable(logging.CRITICAL)
    def guard():
        verify_destination(connection)
        if active_pid() != pid:raise RuntimeError("El backend cambió durante la comprobación HTTP.")
    def snapshot():
        verify_destination(connection)
        result={}
        for name in ["clientes","vehiculos","ordenestrabajo","recepciones","fotosrecepcion","areastaller","ubicacionesvehiculo","movimientosvehiculo","auth_user","auth_user_groups","django_session","pagos","refaccionesorden","detallecompra","refacciones","categoriasrefacciones","aplicacionesrefaccion","validacionescompatibilidad","compras","proveedores"]:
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
    user=customer=car=category=part=provider=purchase=entry=None
    orders=[];statuses={}
    nonce=uuid.uuid4().hex[:8];password=secrets.token_urlsafe(40)
    try:
        guard();user=User.objects.create_user(username="compat_http_"+nonce,password=password)
        guard();customer=Clientes.objects.create(nombre="Cliente Ficticio Compatibilidad HTTP",telefono="5550000000")
        guard();car=Vehiculos.objects.create(id_cliente=customer,placas="C"+nonce,marca=" Marca Ficticia ",modelo="Modelo Demo",anio=2020)
        guard();order=Ordenestrabajo.objects.create(id_vehiculo=car,fecha=timezone.localdate(),motivo="Prueba ficticia HTTP",estado="Pendiente");orders.append(order.pk)
        guard();category=Categoriasrefacciones.objects.create(nombre="Ficticia HTTP "+nonce)
        guard();provider=Proveedores.objects.create(nombre="Proveedor Ficticio HTTP",telefono="5550000000",rfc="H"+nonce.upper())
        guard();purchase=Compras.objects.create(id_proveedor=provider,fecha=timezone.localdate(),referencia="Ficticia HTTP "+nonce)
        code,data=request("GET","/api/auth/sesion/");assert code==200;csrf=data["csrfToken"]
        code,data=request("POST","/api/auth/login/",{"username":user.username,"password":password});assert code==200
        csrf=data["csrfToken"];session_key=next(cookie.value for cookie in jar if cookie.name==settings.SESSION_COOKIE_NAME)
        code,_=request("GET","/api/refacciones/",anonymous=True);assert code==403;statuses["sin sesión rechazado"]=code
        code,data=request("POST","/api/refacciones/",{"id_categoria":category.pk,"nombre":"Pieza Ficticia HTTP","codigo":"HTTP-"+nonce,"precio_venta":"100.00","stock_minimo":0})
        assert code==201;part=Refacciones.objects.get(pk=data["id_refaccion"]);assert data["clasificacion"]=="sin_clasificar"
        guard();entry=Detallecompra.objects.create(id_compra=purchase,id_refaccion=part,cantidad=2,costo_unitario="50.00")
        statuses["catálogo sin clasificar creado"]=code
        base={"id_orden":order.pk,"id_refaccion":part.pk,"cantidad":1,"precio_unitario":"100.00"}
        code,_=request("POST","/api/refaccionesorden/",base);assert code==400;statuses["por verificar sin confirmación rechazado"]=code
        code,data=request("POST","/api/refaccionesorden/",{**base,"confirmar_compatibilidad":True,"observacion_compatibilidad":"Verificado con ficha ficticia HTTP"})
        assert code==201;detail=data["id_refaccion_orden"];assert data["historial_compatibilidad"][0]["estado"]=="por_verificar"
        statuses["confirmación explícita registrada"]=code
        app={"marca":"marca  ficticia","modelo":"MODELO demo","anio_inicial":2020,"anio_final":2020,"motorizacion":""}
        code,data=request("PATCH",f"/api/refacciones/{part.pk}/",{"clasificacion":"especifica","aplicaciones":[app,{**app,"modelo":"Otra aplicación","anio_inicial":2010,"anio_final":2012}]})
        assert code==200 and len(data["aplicaciones"])==2;statuses["varias aplicaciones guardadas"]=code
        code,data=request("GET",f"/api/refacciones/para-orden/?id_orden={order.pk}&filtro=compatibles")
        assert code==200 and any(p["id_refaccion"]==part.pk for p in data["refacciones"]);statuses["coincidencia y filtro compatibles"]=code
        code,data=request("PATCH",f"/api/refaccionesorden/{detail}/",{"cantidad":2})
        assert code==200 and data["historial_compatibilidad"][0]["estado"]=="compatible" and len(data["historial_compatibilidad"])==2
        statuses["edición revalidada conserva historial"]=code
        code,_=request("PATCH",f"/api/refaccionesorden/{detail}/",{"cantidad":3});assert code==400
        assert Refaccionesorden.objects.get(pk=detail).cantidad==2 and ValidacionesCompatibilidad.objects.filter(id_refaccion=part).count()==2
        statuses["stock insuficiente revierte detalle y evidencia"]=code
        code,_=request("PATCH",f"/api/refacciones/{part.pk}/",{"aplicaciones":[{**app,"modelo":"Otro Modelo"}]});assert code==200
        code,_=request("PATCH",f"/api/refaccionesorden/{detail}/",{"cantidad":1,"confirmar_compatibilidad":True,"observacion_compatibilidad":"No debe permitir incompatibilidad"});assert code==400
        statuses["incompatibilidad confirmada rechazada"]=code
        code,data=request("GET",f"/api/refaccionesorden/{detail}/");assert code==200 and len(data["historial_compatibilidad"])==2
        code,data=request("GET","/api/refacciones/inventario/")
        row=next(p for p in data if p["id_refaccion"]==part.pk);assert row["disponible"]==0 and row["unidades_asignadas"]==2
        statuses["inventario mantiene cálculo"]=code
        code,_=request("PATCH",f"/api/vehiculos/{car.pk}/",{"motorizacion":"1.6 Ficticia"});assert code==200
        statuses["motorización opcional editable"]=code
    finally:
        guard()
        with transaction.atomic():
            with connection.cursor() as c:c.execute("SELECT pg_advisory_xact_lock(74201,1)")
            lock_compatibilidad()
            ValidacionesCompatibilidad.objects.filter(id_orden_id__in=orders).delete()
            Refaccionesorden.objects.filter(id_orden_id__in=orders).delete()
            if entry:entry.delete()
            if purchase:purchase.delete()
            if provider:provider.delete()
            if part:part.delete()
            if category:category.delete()
            Ordenestrabajo.objects.filter(pk__in=orders).delete()
            if car:car.delete()
            if customer:customer.delete()
            if session_key:Session.objects.filter(session_key=session_key).delete()
            if user:user.delete()
    preserved=snapshot()==before
    assert preserved
    print(json.dumps({"test_database_verified":True,"backend_uses_settings_test":True,"vite_proxy":True,"authenticated_csrf":True,"checks":statuses,"existing_records_preserved":preserved,"fictitious_records_removed":True},ensure_ascii=False))


if __name__=="__main__":
    try:main()
    except Exception as exc:
        print(f"Verificación HTTP detenida: {type(exc).__name__}; detalles sensibles omitidos.",file=sys.stderr)
        sys.exit(1)
