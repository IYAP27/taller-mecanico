#!/usr/bin/env python3
"""Cobros por Vite: sesión/CSRF, permisos financieros y saldos ficticios."""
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
    from taller.models import OperacionesCobro,RegistrosCobro,AnulacionesPago,Reembolsos,AplicacionesReembolso
    from taller.models import OperacionesOrden
    from taller.ejecucion_service import lock_execution
    from taller.models import Mecanicos
    logging.disable(logging.CRITICAL)
    def guard():
        verify_destination(connection)
        if active_pid() != pid:raise RuntimeError("El backend cambió durante la comprobación HTTP.")
    def snapshot():
        verify_destination(connection)
        result={}
        for name in ["mecanicos","clientes","vehiculos","ordenestrabajo","recepciones","fotosrecepcion","areastaller","ubicacionesvehiculo","movimientosvehiculo","auth_user","auth_user_groups","django_session","pagos","refaccionesorden","detallecompra","refacciones","categoriasrefacciones","aplicacionesrefaccion","validacionescompatibilidad","compras","proveedores","servicios","detalleorden","diagnosticos","presupuestos","partidaspresupuesto","decisionespresupuesto","eventospresupuesto","ejecucionesorden","ajustesejecucion","ajustescargo","movimientosinventarioajuste","operacionescobro","registroscobro","anulacionespago","reembolsos","aplicacionesreembolso","auth_user_user_permissions"]:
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
    user=customer=car=service=None
    orders=[];statuses={}
    nonce=uuid.uuid4().hex[:8];password=secrets.token_urlsafe(40)
    def pay(order,amount,method='Efectivo'):
        payload={'id_orden':order,'monto':amount,'metodo':method,'referencia':'Referencia ficticia HTTP',
                 'observacion':'Observación ficticia HTTP','clave_operacion':str(uuid.uuid4())}
        code,body=request('POST','/api/pagos/',payload)
        return code,body,payload
    def refund(order,allocations):
        from decimal import Decimal
        total=sum(Decimal(a['monto']) for a in allocations)
        payload={'id_orden':order,'monto':format(total,'.2f'),'metodo':'Transferencia','referencia':'Referencia devolución ficticia',
                 'motivo':'Dinero realmente devuelto ficticio','aplicaciones':allocations,'clave_operacion':str(uuid.uuid4())}
        code,body=request('POST','/api/reembolsos/',payload)
        return code,body,payload
    try:
        guard();user=User.objects.create_user(username='cobro_http_'+nonce,password=password)
        guard();user.groups.add(Group.objects.get(name='Recepción'))
        guard();customer=Clientes.objects.create(nombre='Cliente Ficticio Cobros HTTP',telefono='5550000000')
        guard();car=Vehiculos.objects.create(id_cliente=customer,placas='C'+nonce,marca='Marca Ficticia',modelo='Modelo Demo',anio=2020)
        guard();service=Servicios.objects.create(descripcion='Servicio Ficticio Cobros HTTP',costo_base='50.00')
        code,data=request('GET','/api/auth/sesion/');assert code==200;csrf=data['csrfToken']
        code,_=request('GET','/api/cobros/?id_orden=1',anonymous=True);assert code==403;statuses['sin sesión rechazado']=code
        code,data=request('POST','/api/auth/login/',{'username':user.username,'password':password});assert code==200
        csrf=data['csrfToken'];assert data['id_usuario']==user.pk and not any(data['permisos_cobros'].values())
        session_key=next(cookie.value for cookie in jar if cookie.name==settings.SESSION_COOKIE_NAME)
        code,_=request('GET','/api/cobros/?id_orden=1');assert code==403;statuses['Recepción sin facultades financieras']=code
        guard();user.user_permissions.add(*Permission.objects.filter(content_type__app_label='taller',content_type__model='pagos',codename__in=['view_pagos','add_pagos','anular_pagos','reembolsar_pagos']))
        code,data=request('POST','/api/recepciones/',{'id_vehiculo':car.pk,'entregado_por':'Persona Ficticia','motivo':'Prueba Cobros HTTP','kilometraje':0,'combustible':'1/2'})
        assert code==201;order=data['id_orden'];orders.append(order)
        guard();mechanic=Mecanicos.objects.create(nombre='Mecánico Ficticio HTTP',telefono='5550000001',especialidad='Pruebas')
        code,_=request('POST',f'/api/ordenestrabajo/{order}/asignar-mecanico/',{'id_mecanico':mechanic.pk});assert code==200
        code,location=request('GET',f'/api/ordenestrabajo/{order}/ubicacion/');assert code==200
        code,budget=request('POST','/api/presupuestos/',{'id_orden':order,'partidas':[{'tipo':'servicio','id_servicio':service.pk,'cantidad':2}]});assert code==201
        code,budget=request('POST',f"/api/presupuestos/{budget['id_presupuesto']}/emitir/",{'revision':budget['revision']});assert code==200
        code,budget=request('POST',f"/api/presupuestos/{budget['id_presupuesto']}/decision/",{'revision':budget['revision'],'decision':'Autorizado','persona':'Persona Ficticia','medio':'telefono'});assert code==200
        code,_,_=pay(order,'1.00');assert code==409;statuses['autorizar no habilita anticipos']=code
        code,executed=request('POST','/api/ejecuciones/',{'id_orden':order,'id_partida':budget['partidas'][0]['id_partida'],'cantidad':2,'clave_operacion':str(uuid.uuid4())});assert code==201
        executed=executed['ejecucion']
        # Con sesión válida pero sin CSRF: no registrar cobros.
        saved_csrf=csrf;csrf=None
        code,_,_=pay(order,'1.00');assert code==403;statuses['CSRF requerido']=code;csrf=saved_csrf
        code,first,op=pay(order,'33.33');assert code==201
        first=first['resultado'];assert first['usuario']==user.pk and first['registrado_en'] and first['origen']=='registrado'
        code,replay=request('POST','/api/pagos/',op);assert code==200 and replay['resultado']==first and replay['repetida']
        statuses['abono con referencia y replay estable']=code
        code,second,_=pay(order,'66.67','Tarjeta');assert code==201;second=second['resultado']
        code,data=request('GET',f'/api/cobros/?id_orden={order}');assert code==200 and data['resumen']['saldo_pendiente']=='0.00' and data['resumen']['cobrado_neto']=='100.00'
        code,_,_=pay(order,'0.01');assert code==409;statuses['liquidación y sobrepago rechazado']=code
        immutable=list(Pagos.objects.filter(id_orden_id=order).values())
        an={'id_orden':order,'id_pago':first['id_pago'],'motivo':'Pago capturado por error ficticio','clave_operacion':str(uuid.uuid4())}
        code,annulment=request('POST','/api/anulaciones-pago/',an);assert code==201
        code,replay=request('POST','/api/anulaciones-pago/',an);assert code==200 and replay['resultado']==annulment['resultado']
        code,data=request('GET',f'/api/cobros/?id_orden={order}');assert data['resumen']['saldo_pendiente']=='33.33' and data['resumen']['total_reembolsado']=='0.00'
        statuses['anulación conserva pago y no registra devolución']=code
        code,third,_=pay(order,'33.33','Transferencia');assert code==201;third=third['resultado']
        adjustment={'id_orden':order,'id_ejecucion':executed['id_ejecucion'],'cantidad':1,'tipo':'correccion_servicio','motivo':'Corrección ficticia para saldo a favor','clave_operacion':str(uuid.uuid4())}
        code,_=request('POST','/api/ajustes-ejecucion/',adjustment);assert code==201
        code,data=request('GET',f'/api/cobros/?id_orden={order}');assert data['resumen']['total_orden']=='50.00' and data['resumen']['saldo_a_favor']=='50.00' and data['resumen']['total_reembolsado']=='0.00'
        statuses['ajuste crea saldo a favor sin reembolsar']=code
        code,returned,op=refund(order,[{'id_pago':second['id_pago'],'monto':'10.00'},{'id_pago':third['id_pago'],'monto':'10.00'}]);assert code==201
        code,replay=request('POST','/api/reembolsos/',op);assert code==200 and replay['resultado']==returned['resultado']
        code,data=request('GET',f'/api/cobros/?id_orden={order}');assert data['resumen']['cobrado_neto']=='80.00' and data['resumen']['saldo_a_favor']=='30.00'
        statuses['reembolso parcial entre varios pagos y replay']=code
        code,_=request('POST','/api/anulaciones-pago/',{**an,'id_pago':second['id_pago'],'clave_operacion':str(uuid.uuid4())});assert code==409
        code,_,_=refund(order,[{'id_pago':second['id_pago'],'monto':'30.01'}]);assert code==409;statuses['límites y pago reembolsado no anulable']=code
        code,_=finish_http(request,order);assert code==201
        code,_,_=refund(order,[{'id_pago':second['id_pago'],'monto':'30.00'}]);assert code==201;statuses['terminada resuelve saldo a favor']=code
        for row in immutable:assert Pagos.objects.filter(pk=row['id_pago']).values().get()==row
        for method in ['PATCH','PUT','DELETE']:
            code,_=request(method,f"/api/pagos/{first['id_pago']}/",{'monto':'1'});assert code==405
            code,_=request(method,f"/api/anulaciones-pago/{annulment['resultado']['id_anulacion']}/",{});assert code==405
            code,_=request(method,f"/api/reembolsos/{returned['resultado']['id_reembolso']}/",{});assert code==405
        statuses['endpoints anteriores e historial inmutables']=code
        guard()
        old=Ordenestrabajo.objects.create(id_vehiculo=car,fecha=timezone.localdate(),estado='Cancelada',motivo='Orden histórica ficticia')
        orders.append(old.pk)
        guard();Detalleorden.objects.create(id_orden=old,id_servicio=service,cantidad=2,precio_unitario='50.00')
        guard();payment=Pagos.objects.create(id_orden=old,fecha=timezone.localdate(),monto='150.00',metodo='Tarjeta')
        code,p=request('GET',f'/api/pagos/{payment.pk}/');assert code==200 and p['origen']=='anterior' and p['usuario'] is None and p['registrado_en'] is None and p['referencia'] is None
        code,_,_=pay(old.pk,'1');assert code==409
        code,_,_=refund(old.pk,[{'id_pago':payment.pk,'monto':'50.00'}]);assert code==201;statuses['cancelada con pago histórico resuelve favor sin cobrar']=code
        code,end=request('GET',f'/api/cobros/?id_orden={order}');assert code==200
        assert (end['resumen']['total_orden'],end['resumen']['pagos_recibidos'],end['resumen']['total_anulado'],end['resumen']['total_reembolsado'],end['resumen']['cobrado_neto'],end['resumen']['saldo_a_favor'])==('50.00','133.33','33.33','50.00','50.00','0.00')
        code,after=request('GET',f'/api/ordenestrabajo/{order}/ubicacion/');assert code==200
        assert all(after[key]==location[key] for key in ['situacion','area_actual','historial'])
        assert after['orden']['estado']=='Terminada'
        code,summary=request('GET',f'/api/ordenestrabajo/{order}/resumen/');assert code==200 and summary==end['resumen']
        statuses['resumen coherente sin duplicar y ubicación intacta']=code
        print(json.dumps({'http_via_vite':True,'backend_test_configuration_verified':True,'checks':statuses},ensure_ascii=False))
    finally:
        guard()
        with transaction.atomic():
            lock_execution()
            OperacionesOrden.objects.filter(id_orden_id__in=orders).delete()
            AplicacionesReembolso.objects.filter(id_orden_id__in=orders).delete();Reembolsos.objects.filter(id_orden_id__in=orders).delete()
            AnulacionesPago.objects.filter(id_orden_id__in=orders).delete();RegistrosCobro.objects.filter(id_orden_id__in=orders).delete();OperacionesCobro.objects.filter(id_orden_id__in=orders).delete();Pagos.objects.filter(id_orden_id__in=orders).delete()
            operations=AjustesEjecucion.objects.filter(id_orden_id__in=orders)
            MovimientosInventarioAjuste.objects.filter(ajuste__in=operations).delete();AjustesCargo.objects.filter(ajuste__in=operations).delete();operations.delete()
            Detalleorden.objects.filter(id_orden_id__in=orders).delete();EjecucionesOrden.objects.filter(id_orden_id__in=orders).delete()
            for b in Presupuestos.objects.filter(id_orden_id__in=orders).order_by('-version'):
                DecisionesPresupuesto.objects.filter(presupuesto=b).delete();EventosPresupuesto.objects.filter(presupuesto=b).delete();PartidasPresupuesto.objects.filter(presupuesto=b).delete();b.delete()
            Diagnosticos.objects.filter(id_orden_id__in=orders).delete()
            UbicacionesVehiculo.objects.filter(id_orden_id__in=orders).delete();MovimientosVehiculo.objects.filter(id_orden_id__in=orders).delete()
            Recepciones.objects.filter(id_orden_id__in=orders).delete();Ordenestrabajo.objects.filter(pk__in=orders).delete()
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
