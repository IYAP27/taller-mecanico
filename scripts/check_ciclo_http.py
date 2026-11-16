#!/usr/bin/env python3
"""Cierre y entrega por Vite: sesión/CSRF, estados, finanzas y presencia ficticios."""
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
    from django.contrib.auth.models import User,Group,Permission
    from django.contrib.sessions.models import Session
    from django.db import connection,transaction
    from django.utils import timezone
    from psycopg import sql
    from taller.models import (Clientes,Vehiculos,Ordenestrabajo,Refacciones,Categoriasrefacciones,
        Proveedores,Compras,Detallecompra,Refaccionesorden,ValidacionesCompatibilidad,
        Presupuestos,PartidasPresupuesto,DecisionesPresupuesto,EventosPresupuesto,Servicios,
        Diagnosticos,Recepciones,UbicacionesVehiculo,MovimientosVehiculo,EjecucionesOrden,Detalleorden,Pagos,AjustesEjecucion,AjustesCargo,MovimientosInventarioAjuste)
    from taller.models import OperacionesCobro,RegistrosCobro,AnulacionesPago,Reembolsos,AplicacionesReembolso,OperacionesOrden,AreasTaller
    from taller.ejecucion_service import lock_execution
    from taller.models import Mecanicos
    logging.disable(logging.CRITICAL)
    def guard():
        verify_destination(connection)
        if active_pid() != pid:raise RuntimeError("El backend cambió durante la comprobación HTTP.")
    def snapshot():
        verify_destination(connection)
        result={}
        for name in ["mecanicos","clientes","vehiculos","ordenestrabajo","recepciones","fotosrecepcion","areastaller","ubicacionesvehiculo","movimientosvehiculo","auth_user","auth_user_groups","django_session","pagos","refaccionesorden","detallecompra","refacciones","categoriasrefacciones","aplicacionesrefaccion","validacionescompatibilidad","compras","proveedores","servicios","detalleorden","diagnosticos","presupuestos","partidaspresupuesto","decisionespresupuesto","eventospresupuesto","ejecucionesorden","ajustesejecucion","ajustescargo","movimientosinventarioajuste","operacionescobro","registroscobro","anulacionespago","reembolsos","aplicacionesreembolso","auth_user_user_permissions","operacionesorden"]:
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
    user=customer=car=service=category=part=provider=purchase=entry=None
    orders=[];areas=[];statuses={}
    nonce=uuid.uuid4().hex[:8];password=secrets.token_urlsafe(40)
    def operation(order,kind,**extra):
        payload={'id_orden':order,'tipo':kind,'clave_operacion':str(uuid.uuid4()),**extra}
        if kind=='cancelar':payload.setdefault('motivo','Cancelación ficticia HTTP')
        if kind=='entregar':payload.setdefault('recibe_nombre','Persona Ficticia')
        code,body=request('POST','/api/ciclo-ordenes/',payload)
        return code,body,payload
    try:
        guard();user=User.objects.create_user(username='ciclo_http_'+nonce,password=password)
        guard();user.groups.add(Group.objects.get(name='Recepción'))
        guard();user.user_permissions.add(*Permission.objects.filter(content_type__app_label='taller',content_type__model='pagos',codename__in=['view_pagos','add_pagos','anular_pagos','reembolsar_pagos']))
        guard();customer=Clientes.objects.create(nombre='Cliente Ficticio Ciclo HTTP',telefono='5550000000')
        guard();car=Vehiculos.objects.create(id_cliente=customer,placas='L'+nonce,marca='Marca Ficticia',modelo='Modelo Demo',anio=2020)
        guard();service=Servicios.objects.create(descripcion='Servicio Ficticio Ciclo HTTP',costo_base='25.00')
        code,data=request('GET','/api/auth/sesion/');assert code==200;csrf=data['csrfToken']
        code,_=request('GET','/api/ciclo-ordenes/?id_orden=1',anonymous=True);assert code==403;statuses['sin sesión rechazado']=code
        code,data=request('POST','/api/auth/login/',{'username':user.username,'password':password});assert code==200;csrf=data['csrfToken']
        session_key=next(cookie.value for cookie in jar if cookie.name==settings.SESSION_COOKIE_NAME)
        code,area=request('POST','/api/areas/',{'nombre':'Área Ficticia Ciclo HTTP '+nonce,'capacidad':1,'activo':True});assert code==201;areas.append(area['id_area'])
        reception={'id_vehiculo':car.pk,'id_area':area['id_area'],'entregado_por':'Persona Ficticia','motivo':'Ciclo HTTP ficticio','kilometraje':0,'combustible':'1/2'}
        code,data=request('POST','/api/recepciones/',reception);assert code==201;order=data['id_orden'];orders.append(order)
        guard();mechanic=Mecanicos.objects.create(nombre='Mecánico Ficticio HTTP',telefono='5550000001',especialidad='Pruebas')
        code,_=request('POST',f'/api/ordenestrabajo/{order}/asignar-mecanico/',{'id_mecanico':mechanic.pk});assert code==200
        code,b=request('POST','/api/presupuestos/',{'id_orden':order,'partidas':[{'tipo':'servicio','id_servicio':service.pk,'cantidad':2}]});assert code==201
        code,b=request('POST',f"/api/presupuestos/{b['id_presupuesto']}/emitir/",{'revision':b['revision']});assert code==200
        code,b=request('POST',f"/api/presupuestos/{b['id_presupuesto']}/decision/",{'revision':b['revision'],'decision':'Autorizado','persona':'Persona Ficticia','medio':'telefono'});assert code==200
        line=b['partidas'][0]
        code,_=request('POST','/api/ejecuciones/',{'id_orden':order,'id_partida':line['id_partida'],'cantidad':1,'clave_operacion':str(uuid.uuid4())});assert code==201
        code,_,_=operation(order,'terminar');assert code==409;statuses['pendientes requieren revisión explícita']=code
        saved_csrf=csrf;csrf=None;code,_,_=operation(order,'terminar');assert code==403;csrf=saved_csrf;statuses['CSRF requerido']=code
        review=[{'id_partida':line['id_partida'],'cantidad':1,'motivo':'Cliente deja trabajo sin ejecutar ficticio'}]
        code,closed,op=operation(order,'terminar',confirmar_pendientes=True,pendientes_sin_ejecutar=review,observacion='Reparación terminada ficticia');assert code==201
        assert closed['operacion']['usuario']==user.pk and closed['operacion']['fecha'] and closed['operacion']['contexto']['pendientes_sin_ejecutar']==review
        code,replay=request('POST','/api/ciclo-ordenes/',op);assert code==200 and replay['repetida'] and replay['operacion']==closed['operacion']
        code,snapshot_order=request('GET',f'/api/ciclo-ordenes/?id_orden={order}');assert code==200 and snapshot_order['estado_orden']=='Terminada' and snapshot_order['resumen']['saldo_pendiente']=='25.00'
        code,present=request('GET',f"/api/areas/{area['id_area']}/");assert code==200 and present['ocupacion']==1
        statuses['terminar con saldo conserva área y auditoría']=code
        code,_,_=operation(order,'entregar');assert code==409;statuses['no entrega con deuda']=code
        code,_=request('POST','/api/pagos/',{'id_orden':order,'monto':'25.00','metodo':'Efectivo','clave_operacion':str(uuid.uuid4())});assert code==201;statuses['cobro posterior a terminar']=code
        code,delivered,delivery=operation(order,'entregar',observacion='Entrega ficticia HTTP');assert code==201 and delivered['operacion']['contexto']['salida_generada']
        exit_id=delivered['operacion']['id_salida'];assert exit_id is not None
        code,replay=request('POST','/api/ciclo-ordenes/',delivery);assert code==200 and replay['operacion']==delivered['operacion']
        code,_,_=operation(order,'entregar');assert code==409
        code,area_now=request('GET',f"/api/areas/{area['id_area']}/");assert code==200 and area_now['ocupacion']==0 and area_now['disponibles']==1
        code,snapshot_order=request('GET',f'/api/ciclo-ordenes/?id_orden={order}');assert snapshot_order['entregada'] and snapshot_order['estado_orden']=='Terminada'
        assert MovimientosVehiculo.objects.filter(id_orden_id=order,tipo='salida').count()==1
        statuses['entrega atómica libera lugar sin duplicar salida']=code
        for state in ['Pendiente','Cancelada']:
            code,_=request('PATCH',f'/api/ordenestrabajo/{order}/',{'estado':state});assert code==400
        code,_=request('DELETE',f"/api/ciclo-ordenes/{delivery['clave_operacion']}/");assert code==405
        statuses['CRUD antiguo no reabre ni borra historial']=code
        # Otra recepción real ficticia utiliza el lugar liberado.
        code,data=request('POST','/api/recepciones/',reception);assert code==201;second=data['id_orden'];orders.append(second)
        code,cancelled,_=operation(second,'cancelar',motivo='Cliente cancela antes de trabajo ficticio');assert code==201
        assert cancelled['operacion']['estado_resultante']=='Cancelada'
        code,area_now=request('GET',f"/api/areas/{area['id_area']}/");assert area_now['ocupacion']==1
        code,_,_=operation(second,'entregar',recibe_nombre=' ');assert code==400
        code,_=request('POST',f'/api/ordenestrabajo/{second}/mover/',{'accion':'salida','observacion':'Salida previa ficticia'});assert code==201
        prior=MovimientosVehiculo.objects.filter(id_orden_id=second,tipo='salida').get().pk
        code,result,_=operation(second,'entregar');assert code==201 and result['operacion']['id_salida']==prior and not result['operacion']['contexto']['salida_generada']
        assert MovimientosVehiculo.objects.filter(id_orden_id=second,tipo='salida').count()==1
        statuses['cancelación sin cargos y entrega tras salida previa']=code
        guard();category=Categoriasrefacciones.objects.create(nombre='Ciclo HTTP '+nonce)
        guard();part=Refacciones.objects.create(id_categoria=category,nombre='Refacción Ficticia Ciclo HTTP',codigo='L-'+nonce,precio_venta='0',stock_minimo=0,clasificacion='sin_clasificar')
        guard();provider=Proveedores.objects.create(nombre='Proveedor Ficticio HTTP',telefono='5550000000',rfc='L'+nonce.upper())
        guard();purchase=Compras.objects.create(id_proveedor=provider,fecha=timezone.localdate(),referencia='Ficticia '+nonce)
        guard();entry=Detallecompra.objects.create(id_compra=purchase,id_refaccion=part,cantidad=2,costo_unitario='1')
        guard();old=Ordenestrabajo.objects.create(id_vehiculo=car,fecha=timezone.localdate(),estado='Pendiente',motivo='Histórica ficticia sin destino físico')
        orders.append(old.pk)
        guard();Refaccionesorden.objects.create(id_orden=old,id_refaccion=part,cantidad=1,precio_unitario='0')
        code,_,_=operation(old.pk,'cancelar');assert code==409
        code,stock=request('GET','/api/refacciones/inventario/');assert code==200 and next(r for r in stock if r['id_refaccion']==part.pk)['disponible']==1
        assert not OperacionesOrden.objects.filter(id_orden=old).exists();statuses['histórica sin destino físico no repone stock']=code
        guard();historical=Ordenestrabajo.objects.create(id_vehiculo=car,fecha=timezone.localdate(),estado='Terminada',motivo='Histórica ficticia terminada')
        orders.append(historical.pk)
        code,data=request('GET',f'/api/ciclo-ordenes/?id_orden={historical.pk}');assert code==200 and data['historial']==[]
        code,result,_=operation(historical.pk,'entregar');assert code==201 and result['operacion']['id_salida'] is None
        assert not MovimientosVehiculo.objects.filter(id_orden=historical).exists();statuses['entrega histórica sin inventar salida o cierre previo']=code
        print(json.dumps({'http_via_vite':True,'backend_test_configuration_verified':True,'checks':statuses},ensure_ascii=False))
    finally:
        guard()
        with transaction.atomic():
            lock_execution()
            OperacionesOrden.objects.filter(id_orden_id__in=orders).delete()
            AplicacionesReembolso.objects.filter(id_orden_id__in=orders).delete();Reembolsos.objects.filter(id_orden_id__in=orders).delete();AnulacionesPago.objects.filter(id_orden_id__in=orders).delete();RegistrosCobro.objects.filter(id_orden_id__in=orders).delete();OperacionesCobro.objects.filter(id_orden_id__in=orders).delete();Pagos.objects.filter(id_orden_id__in=orders).delete()
            Refaccionesorden.objects.filter(id_orden_id__in=orders).delete();Detalleorden.objects.filter(id_orden_id__in=orders).delete();EjecucionesOrden.objects.filter(id_orden_id__in=orders).delete()
            for b in Presupuestos.objects.filter(id_orden_id__in=orders).order_by('-version'):
                DecisionesPresupuesto.objects.filter(presupuesto=b).delete();EventosPresupuesto.objects.filter(presupuesto=b).delete();PartidasPresupuesto.objects.filter(presupuesto=b).delete();b.delete()
            Diagnosticos.objects.filter(id_orden_id__in=orders).delete();UbicacionesVehiculo.objects.filter(id_orden_id__in=orders).delete();MovimientosVehiculo.objects.filter(id_orden_id__in=orders).delete()
            Recepciones.objects.filter(id_orden_id__in=orders).delete();Ordenestrabajo.objects.filter(pk__in=orders).delete()
            if entry:entry.delete()
            if purchase:purchase.delete()
            if provider:provider.delete()
            if part:part.delete()
            if category:category.delete()
            AreasTaller.objects.filter(pk__in=areas).delete()
            if service:service.delete()
            if car:car.delete()
            if customer:customer.delete()
            if session_key:Session.objects.filter(session_key=session_key).delete()
            if mechanic:mechanic.delete()
            if user:user.delete()
    preserved=snapshot()==before
    print(json.dumps({'existing_records_preserved':preserved,'fictitious_records_removed':preserved}))
    return 0 if preserved else 1


if __name__=='__main__':
    try:sys.exit(main())
    except Exception as exc:
        import traceback
        print(json.dumps({'failure_frames':[{'file':Path(f.filename).name,'line':f.lineno,'function':f.name} for f in traceback.extract_tb(exc.__traceback__)]}),file=sys.stderr)
        print(f'Prueba HTTP detenida: {type(exc).__name__}; detalles sensibles omitidos.',file=sys.stderr);sys.exit(1)
