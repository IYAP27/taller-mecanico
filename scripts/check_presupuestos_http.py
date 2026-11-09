#!/usr/bin/env python3
"""Presupuesto por Vite con sesión/CSRF, recepción y ubicación reales ficticias."""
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
        match = re.search(r"pid=(\d+)", out)
        if match is None:
            raise RuntimeError("Inicia el backend del proyecto en 8000 con config.settings_test.")
        return int(match.group(1))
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
        Proveedores,Compras,Detallecompra,Refaccionesorden,ValidacionesCompatibilidad,
        Presupuestos,PartidasPresupuesto,DecisionesPresupuesto,EventosPresupuesto,Servicios,
        Diagnosticos,Recepciones,UbicacionesVehiculo,MovimientosVehiculo)
    from taller.presupuesto_service import lock_budgets
    logging.disable(logging.CRITICAL)
    def guard():
        verify_destination(connection)
        if active_pid() != pid:raise RuntimeError("El backend cambió durante la comprobación HTTP.")
    def snapshot():
        verify_destination(connection)
        result={}
        for name in ["clientes","vehiculos","ordenestrabajo","recepciones","fotosrecepcion","areastaller","ubicacionesvehiculo","movimientosvehiculo","auth_user","auth_user_groups","django_session","pagos","refaccionesorden","detallecompra","refacciones","categoriasrefacciones","aplicacionesrefaccion","validacionescompatibilidad","compras","proveedores","servicios","detalleorden","diagnosticos","presupuestos","partidaspresupuesto","decisionespresupuesto","eventospresupuesto"]:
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
    user=customer=car=category=part=service=None
    orders=[];statuses={}
    nonce=uuid.uuid4().hex[:8];password=secrets.token_urlsafe(40)
    try:
        guard();user=User.objects.create_user(username="pres_http_"+nonce,password=password)
        guard();user.groups.add(Group.objects.get(name="Recepción"))
        guard();customer=Clientes.objects.create(nombre="Cliente Ficticio Presupuesto HTTP",telefono="5550000000")
        guard();car=Vehiculos.objects.create(id_cliente=customer,placas="Q"+nonce,marca="Marca Ficticia",modelo="Modelo Demo",anio=2020)
        guard();category=Categoriasrefacciones.objects.create(nombre="Presupuesto HTTP "+nonce)
        guard();part=Refacciones.objects.create(id_categoria=category,nombre="Refacción Ficticia HTTP",codigo="Q-"+nonce,precio_venta="0.20",stock_minimo=0,clasificacion="universal")
        guard();service=Servicios.objects.create(descripcion="Servicio Ficticio HTTP",costo_base="0.10")
        code,data=request("GET","/api/auth/sesion/");assert code==200;csrf=data["csrfToken"]
        code,_=request("GET","/api/presupuestos/",anonymous=True);assert code==403;statuses["sin sesión rechazado"]=code
        code,data=request("POST","/api/auth/login/",{"username":user.username,"password":password});assert code==200
        csrf=data["csrfToken"];session_key=next(cookie.value for cookie in jar if cookie.name==settings.SESSION_COOKIE_NAME)
        code,data=request("POST","/api/recepciones/",{"id_vehiculo":car.pk,"entregado_por":"Persona Ficticia","motivo":"Prueba ficticia HTTP","kilometraje":0,"combustible":"1/2"})
        assert code==201;order_id=data["id_orden"];orders.append(order_id);statuses["recepción crea orden vinculada"]=code
        code,reception=request("GET",f"/api/ordenestrabajo/{order_id}/recepcion/");assert code==200 and reception["recepcion"] is not None
        code,location=request("GET",f"/api/ordenestrabajo/{order_id}/ubicacion/");assert code==200 and location["situacion"]=="en_taller"
        code,summary=request("GET",f"/api/ordenestrabajo/{order_id}/resumen/");assert code==200 and summary["total_orden"]=="0.00"
        invariant=snapshot()
        code,data=request("POST","/api/diagnosticos/",{"id_orden":order_id,"descripcion":"Hallazgo ficticio HTTP","trabajo_recomendado":"Trabajo ficticio HTTP","fecha":"1900-01-01","usuario":0})
        assert code==201 and data["usuario"]==user.pk and data["fecha"]!="1900-01-01";statuses["diagnóstico con fecha y usuario del servidor"]=code
        code,data=request("POST","/api/presupuestos/",{"id_orden":order_id,"partidas":[{"tipo":"servicio","id_servicio":service.pk,"cantidad":3},{"tipo":"refaccion","id_refaccion":part.pk,"cantidad":9}]})
        assert code==201 and data["total"]=="2.10" and data["partidas"][1]["disponible_actual"]==0
        first=data;statuses["borrador decimal sin existencias"]=code
        code,data=request("POST",f"/api/presupuestos/{first['id_presupuesto']}/emitir/",{"revision":first["revision"]})
        assert code==200 and data["estado"]=="Pendiente de autorización";first=data;statuses["emisión"]=code
        code,_=request("PATCH",f"/api/presupuestos/{first['id_presupuesto']}/",{"revision":first["revision"],"partidas":[]});assert code==409
        statuses["edición emitida rechazada"]=code
        code,data=request("POST",f"/api/presupuestos/{first['id_presupuesto']}/decision/",{"revision":first["revision"],"decision":"Autorizado","persona":"Persona Ficticia HTTP","medio":"whatsapp"})
        assert code==200 and data["estado"]=="Autorizado";first=data;statuses["autorización manual"]=code
        code,_=request("POST",f"/api/presupuestos/{first['id_presupuesto']}/decision/",{"revision":first["revision"],"decision":"Rechazado","persona":"Persona Ficticia HTTP","medio":"telefono"})
        assert code==409;statuses["decisión contradictoria rechazada"]=code
        code,second=request("POST",f"/api/presupuestos/{first['id_presupuesto']}/nueva-version/",{});assert code==201 and second["version"]==2
        code,data=request("GET",f"/api/presupuestos/{first['id_presupuesto']}/");assert code==200 and data["estado"]=="Autorizado"
        code,second=request("PUT",f"/api/presupuestos/{second['id_presupuesto']}/",{"revision":second["revision"],"partidas":[{"tipo":"servicio","id_servicio":service.pk,"cantidad":1,"precio_unitario":"12.34","descripcion":"Nueva descripción ficticia"}]})
        assert code==200 and second["total"]=="12.34"
        code,second=request("POST",f"/api/presupuestos/{second['id_presupuesto']}/emitir/",{"revision":second["revision"]});assert code==200
        code,old=request("GET",f"/api/presupuestos/{first['id_presupuesto']}/")
        assert code==200 and old["estado"]=="Sustituido" and old["total"]=="2.10" and old["partidas"]==first["partidas"] and old["decision"]==first["decision"]
        statuses["nueva versión conserva anterior e historial"]=code
        code,second=request("POST",f"/api/presupuestos/{second['id_presupuesto']}/decision/",{"revision":second["revision"],"decision":"Rechazado","persona":"Persona Ficticia HTTP","medio":"presencial"})
        assert code==200 and second["estado"]=="Rechazado";statuses["rechazo manual"]=code
        code,after=request("GET",f"/api/ordenestrabajo/{order_id}/resumen/");assert code==200 and after==summary
        code,after=request("GET",f"/api/ordenestrabajo/{order_id}/ubicacion/");assert code==200 and after==location
        code,data=request("GET","/api/refacciones/inventario/");assert code==200 and next(r for r in data if r["id_refaccion"]==part.pk)["disponible"]==0
        now=snapshot()
        for name in ['ordenestrabajo','refaccionesorden','detalleorden','detallecompra','pagos','recepciones','fotosrecepcion','ubicacionesvehiculo','movimientosvehiculo']:
            assert invariant[name]==now[name]
        statuses["stock cargos pagos recepción ubicación y estado conservados"]=200
    finally:
        guard()
        with transaction.atomic():
            lock_budgets()
            for budget in Presupuestos.objects.filter(id_orden_id__in=orders).order_by('-version'):
                DecisionesPresupuesto.objects.filter(presupuesto=budget).delete();EventosPresupuesto.objects.filter(presupuesto=budget).delete()
                PartidasPresupuesto.objects.filter(presupuesto=budget).delete();budget.delete()
            Diagnosticos.objects.filter(id_orden_id__in=orders).delete()
            UbicacionesVehiculo.objects.filter(id_orden_id__in=orders).delete();MovimientosVehiculo.objects.filter(id_orden_id__in=orders).delete()
            Recepciones.objects.filter(id_orden_id__in=orders).delete();Ordenestrabajo.objects.filter(pk__in=orders).delete()
            if part:part.delete()
            if category:category.delete()
            if service:service.delete()
            if car:car.delete()
            if customer:customer.delete()
            if session_key:Session.objects.filter(session_key=session_key).delete()
            if user:user.delete()
    preserved=snapshot()==before;assert preserved
    print(json.dumps({"test_database_verified":True,"backend_uses_settings_test":True,"vite_proxy":True,"authenticated_csrf":True,"checks":statuses,"existing_records_preserved":preserved,"fictitious_records_removed":True},ensure_ascii=False))


if __name__=="__main__":
    try:main()
    except Exception as exc:
        print(f"Verificación HTTP detenida: {type(exc).__name__}; detalles sensibles omitidos.",file=sys.stderr)
        sys.exit(1)
