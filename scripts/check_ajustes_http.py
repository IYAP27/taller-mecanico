#!/usr/bin/env python3
"""Correcciones y devoluciones por Vite: sesión/CSRF, saldos y stock ficticios."""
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
        Diagnosticos,Recepciones,UbicacionesVehiculo,MovimientosVehiculo,EjecucionesOrden,Detalleorden,Pagos,AjustesEjecucion,AjustesCargo,MovimientosInventarioAjuste)
    from taller.ejecucion_service import lock_execution
    from taller.models import Mecanicos
    logging.disable(logging.CRITICAL)
    def guard():
        verify_destination(connection)
        if active_pid() != pid:raise RuntimeError("El backend cambió durante la comprobación HTTP.")
    def snapshot():
        verify_destination(connection)
        result={}
        for name in ["mecanicos","clientes","vehiculos","ordenestrabajo","recepciones","fotosrecepcion","areastaller","ubicacionesvehiculo","movimientosvehiculo","auth_user","auth_user_groups","django_session","pagos","refaccionesorden","detallecompra","refacciones","categoriasrefacciones","aplicacionesrefaccion","validacionescompatibilidad","compras","proveedores","servicios","detalleorden","diagnosticos","presupuestos","partidaspresupuesto","decisionespresupuesto","eventospresupuesto","ejecucionesorden","ajustesejecucion","ajustescargo","movimientosinventarioajuste"]:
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
    user=customer=car=category=part=service=provider=purchase=entry=None
    orders=[];statuses={}
    nonce=uuid.uuid4().hex[:8];password=secrets.token_urlsafe(40)
    try:
        guard();user=User.objects.create_user(username="ajuste_http_"+nonce,password=password)
        guard();user.groups.add(Group.objects.get(name="Recepción"))
        guard();customer=Clientes.objects.create(nombre="Cliente Ficticio Ejecución HTTP",telefono="5550000000")
        guard();car=Vehiculos.objects.create(id_cliente=customer,placas="E"+nonce,marca="Marca Ficticia",modelo="Modelo Demo",anio=2020)
        guard();category=Categoriasrefacciones.objects.create(nombre="Ejecución HTTP "+nonce)
        guard();part=Refacciones.objects.create(id_categoria=category,nombre="Refacción Ficticia HTTP",codigo="E-"+nonce,precio_venta="5.60",stock_minimo=0,clasificacion="universal")
        guard();service=Servicios.objects.create(descripcion="Servicio Ficticio HTTP",costo_base="12.34")
        guard();provider=Proveedores.objects.create(nombre="Proveedor Ficticio HTTP",telefono="5550000000",rfc="E"+nonce.upper())
        guard();purchase=Compras.objects.create(id_proveedor=provider,fecha=timezone.localdate(),referencia="Ficticia HTTP "+nonce)
        guard();entry=Detallecompra.objects.create(id_compra=purchase,id_refaccion=part,cantidad=2,costo_unitario="1.00")
        code,data=request("GET","/api/auth/sesion/");assert code==200;csrf=data["csrfToken"]
        code,_=request("GET","/api/ejecuciones/?id_orden=1",anonymous=True);assert code==403;statuses["sin sesión rechazado"]=code
        code,data=request("POST","/api/auth/login/",{"username":user.username,"password":password});assert code==200
        csrf=data["csrfToken"];session_key=next(cookie.value for cookie in jar if cookie.name==settings.SESSION_COOKIE_NAME)
        code,data=request("POST","/api/recepciones/",{"id_vehiculo":car.pk,"entregado_por":"Persona Ficticia","motivo":"Prueba ficticia HTTP","kilometraje":0,"combustible":"1/2"})
        assert code==201;order_id=data["id_orden"];orders.append(order_id)
        guard();mechanic=Mecanicos.objects.create(nombre='Mecánico Ficticio HTTP',telefono='5550000001',especialidad='Pruebas')
        code,_=request('POST',f'/api/ordenestrabajo/{order_id}/asignar-mecanico/',{'id_mecanico':mechanic.pk});assert code==200
        code,location=request("GET",f"/api/ordenestrabajo/{order_id}/ubicacion/");assert code==200
        code,budget=request("POST","/api/presupuestos/",{"id_orden":order_id,"partidas":[{"tipo":"servicio","id_servicio":service.pk,"cantidad":2},{"tipo":"refaccion","id_refaccion":part.pk,"cantidad":3}]});assert code==201
        code,budget=request("POST",f"/api/presupuestos/{budget['id_presupuesto']}/emitir/",{"revision":budget["revision"]});assert code==200
        code,budget=request("POST",f"/api/presupuestos/{budget['id_presupuesto']}/decision/",{"revision":budget["revision"],"decision":"Autorizado","persona":"Persona Ficticia","medio":"telefono"});assert code==200
        service_line,part_line=budget["partidas"]
        code,summary=request("GET",f"/api/ordenestrabajo/{order_id}/resumen/");assert code==200 and summary["total_orden"]=="0.00"
        statuses["cotización y autorización no generan cargos"]=code
        payload={"id_orden":order_id,"id_partida":service_line["id_partida"],"cantidad":1,"clave_operacion":str(uuid.uuid4())}
        code,result=request("POST","/api/ejecuciones/",payload);assert code==201;first_execution=result["ejecucion"]
        code,replay=request("POST","/api/ejecuciones/",payload);assert code==200 and replay["repetida"] and replay["ejecucion"]==first_execution
        statuses["reintento recupera un solo cargo"]=code
        code,result=request("POST","/api/ejecuciones/",{"id_orden":order_id,"id_partida":part_line["id_partida"],"cantidad":2,"clave_operacion":str(uuid.uuid4())});assert code==201
        code,_=request("POST","/api/ejecuciones/",{"id_orden":order_id,"id_partida":part_line["id_partida"],"cantidad":1,"clave_operacion":str(uuid.uuid4())});assert code==400
        statuses["stock insuficiente rechazado"]=code
        part_execution=result["ejecucion"]
        guard();Pagos.objects.create(id_orden_id=order_id,fecha=timezone.localdate(),monto="23.54",metodo="Efectivo")
        invariant=snapshot()
        original=list(EjecucionesOrden.objects.filter(id_orden_id=order_id).values())
        op={"id_orden":order_id,"id_ejecucion":first_execution["id_ejecucion"],"tipo":"correccion_servicio","cantidad":1,"motivo":"Servicio registrado por error ficticio","clave_operacion":str(uuid.uuid4())}
        code,first=request("POST","/api/ajustes-ejecucion/",op);assert code==201 and first["ajuste"]["importe"]=="12.34" and first["ajuste"]["movimiento_inventario"] is None
        code,replay=request("POST","/api/ajustes-ejecucion/",op);assert code==200 and replay["repetida"] and replay["ajuste"]==first["ajuste"]
        statuses["corrección servicio y replay sin duplicar"]=code
        correction={"id_orden":order_id,"id_ejecucion":part_execution["id_ejecucion"],"tipo":"correccion_pieza","cantidad":1,"motivo":"Pieza realmente no usada ficticia","clave_operacion":str(uuid.uuid4())}
        code,_=request("POST","/api/ajustes-ejecucion/",correction);assert code==400;statuses["pieza no utilizada exige confirmación"]=code
        code,corrected=request("POST","/api/ajustes-ejecucion/",{**correction,"confirmar_no_utilizada":True});assert code==201 and corrected["ajuste"]["movimiento_inventario"]["cantidad_disponible"]==1
        statuses["corrección administrativa reintegra disponible"]=code
        code,_=request("PATCH",f"/api/refacciones/{part.pk}/",{"precio_venta":"999.99"});assert code==200
        returned={"id_orden":order_id,"id_ejecucion":part_execution["id_ejecucion"],"tipo":"devolucion_fisica","cantidad":1,"motivo":"Devolución dañada ficticia","condicion":"danada","clave_operacion":str(uuid.uuid4())}
        code,damaged=request("POST","/api/ajustes-ejecucion/",returned);assert code==201 and damaged["ajuste"]["importe"]=="5.60" and damaged["ajuste"]["movimiento_inventario"]["cantidad_disponible"]==0
        statuses["devolución dañada reduce cargo sin reintegrar stock"]=code
        code,_=request("POST","/api/ajustes-ejecucion/",{**returned,"clave_operacion":str(uuid.uuid4())});assert code==409;statuses["unidad ya ajustada no se devuelve otra vez"]=code
        code,inventory=request("GET","/api/refacciones/inventario/");assert code==200
        stock=next(r for r in inventory if r["id_refaccion"]==part.pk)
        assert (stock["disponible"],stock["unidades_reintegradas"],stock["unidades_no_reutilizables"])==(1,1,1)
        code,last=request("POST","/api/ejecuciones/",{"id_orden":order_id,"id_partida":part_line["id_partida"],"cantidad":1,"clave_operacion":str(uuid.uuid4())});assert code==201
        returned["id_ejecucion"]=last["ejecucion"]["id_ejecucion"];returned["condicion"]="apta";returned["clave_operacion"]=str(uuid.uuid4())
        code,usable=request("POST","/api/ajustes-ejecucion/",returned);assert code==201 and usable["ajuste"]["movimiento_inventario"]["cantidad_disponible"]==1
        statuses["devolución apta reintegra una vez"]=code
        code,_=request("POST","/api/ejecuciones/",{"id_orden":order_id,"id_partida":part_line["id_partida"],"cantidad":1,"clave_operacion":str(uuid.uuid4())});assert code==409
        statuses["ajustar no reabre cantidad autorizada"]=code
        code,summary=request("GET",f"/api/ordenestrabajo/{order_id}/resumen/")
        assert code==200 and summary["total_bruto"]=="29.14" and summary["total_ajustes"]=="29.14" and summary["total_orden"]=="0.00"
        assert summary["pagos_recibidos"]=="23.54" and summary["saldo_a_favor"]=="23.54" and summary["saldo_favor_pendiente_resolver"]
        statuses["saldo a favor pendiente sin modificar pagos ni reembolsar"]=code
        for execution in original:assert EjecucionesOrden.objects.filter(pk=execution["id_ejecucion"]).values().get()==execution
        code,_=request("PATCH",f"/api/ajustes-ejecucion/{first['ajuste']['id_ajuste']}/",{"cantidad":2});assert code==405
        code,_=request("DELETE",f"/api/detalleorden/{first_execution['id_cargo']}/");assert code==405
        code,_=request("PATCH",f"/api/ordenestrabajo/{order_id}/",{"estado":"Cancelada"});assert code==400
        statuses["historial protegido y cancelación sigue bloqueada"]=code
        code,state=request("GET",f"/api/ejecuciones/?id_orden={order_id}");assert code==200
        line=next(p for p in state["versiones"][0]["partidas"] if p["tipo"]=="refaccion")
        assert (line["ejecutada"],line["revertida"],line["ejecutada_neta"],line["pendiente"])==(3,3,0,0)
        code,inventory=request("GET","/api/refacciones/inventario/");stock=next(r for r in inventory if r["id_refaccion"]==part.pk)
        assert (stock["disponible"],stock["unidades_reintegradas"],stock["unidades_no_reutilizables"])==(1,2,1)
        code,after=request("GET",f"/api/ordenestrabajo/{order_id}/ubicacion/");assert code==200 and after==location
        now=snapshot()
        for name in ['pagos','recepciones','fotosrecepcion','ubicacionesvehiculo','movimientosvehiculo']:assert now[name]==invariant[name]
        statuses["stock e importes netos sin doble conteo y ubicación conservada"]=code
    finally:
        guard()
        with transaction.atomic():
            lock_execution()
            operations=AjustesEjecucion.objects.filter(id_orden_id__in=orders)
            MovimientosInventarioAjuste.objects.filter(ajuste__in=operations).delete();AjustesCargo.objects.filter(ajuste__in=operations).delete();operations.delete()
            Pagos.objects.filter(id_orden_id__in=orders).delete()
            Refaccionesorden.objects.filter(id_orden_id__in=orders).delete();Detalleorden.objects.filter(id_orden_id__in=orders).delete()
            EjecucionesOrden.objects.filter(id_orden_id__in=orders).delete()
            for budget in Presupuestos.objects.filter(id_orden_id__in=orders).order_by('-version'):
                DecisionesPresupuesto.objects.filter(presupuesto=budget).delete();EventosPresupuesto.objects.filter(presupuesto=budget).delete()
                PartidasPresupuesto.objects.filter(presupuesto=budget).delete();budget.delete()
            Diagnosticos.objects.filter(id_orden_id__in=orders).delete()
            UbicacionesVehiculo.objects.filter(id_orden_id__in=orders).delete();MovimientosVehiculo.objects.filter(id_orden_id__in=orders).delete()
            Recepciones.objects.filter(id_orden_id__in=orders).delete();Ordenestrabajo.objects.filter(pk__in=orders).delete()
            if entry:entry.delete()
            if purchase:purchase.delete()
            if provider:provider.delete()
            if part:part.delete()
            if category:category.delete()
            if service:service.delete()
            if car:car.delete()
            if customer:customer.delete()
            if session_key:Session.objects.filter(session_key=session_key).delete()
            if mechanic:mechanic.delete()
            if user:user.delete()
    preserved=snapshot()==before;assert preserved
    print(json.dumps({"test_database_verified":True,"backend_uses_settings_test":True,"vite_proxy":True,"authenticated_csrf":True,"checks":statuses,"existing_records_preserved":preserved,"fictitious_records_removed":True},ensure_ascii=False))


if __name__=="__main__":
    try:main()
    except Exception as exc:
        print(f"Verificación HTTP detenida: {type(exc).__name__}; detalles sensibles omitidos.",file=sys.stderr);sys.exit(1)
