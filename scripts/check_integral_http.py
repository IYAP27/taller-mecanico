#!/usr/bin/env python3
"""Una orden, roles separados y fotos privadas por Vite; solo .env.pruebas."""
from http.cookiejar import CookieJar
from io import BytesIO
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
from urllib.request import Request,build_opener,HTTPCookieProcessor
import uuid
from test_db_guard import test_configuration,verify_destination


def main():
    cfg,expected,_=test_configuration()
    def active_pid():
        output=subprocess.run(['ss','-ltnp','( sport = :8000 )'],capture_output=True,check=True).stdout.decode()
        match=re.search(r'pid=(\d+)',output)
        if not match:raise RuntimeError('Inicia Django en 8000 con config.settings_test.')
        return int(match.group(1))
    pid=active_pid()
    env=dict(item.split('=',1) for item in Path(f'/proc/{pid}/environ').read_bytes().decode(errors='replace').split('\0') if '=' in item)
    if env.get('DJANGO_SETTINGS_MODULE')!='config.settings_test' or env.get('DB_TEST_NAME',expected)!=expected:
        raise RuntimeError('El backend activo no corresponde a .env.pruebas.')
    from config import settings as original
    for variable,key in [('DB_NAME','NAME'),('DB_USER','USER'),('DB_PASSWORD','PASSWORD'),('DB_HOST','HOST'),('DB_PORT','PORT')]:
        if env.get(variable,original.DATABASES['default'][key])!=original.DATABASES['default'][key]:
            raise RuntimeError('La configuración efectiva del backend difiere de la verificada.')
    os.environ['DJANGO_SETTINGS_MODULE']='config.settings_test'
    import django
    django.setup()
    from django.conf import settings
    from django.contrib.auth.models import User,Group,Permission
    from django.contrib.sessions.models import Session
    from django.core.files.storage import storages
    from django.db import connection,transaction
    from django.utils import timezone
    from PIL import Image
    from psycopg import sql
    from taller.models import (Clientes,Vehiculos,Ordenestrabajo,Recepciones,FotosRecepcion,Diagnosticos,
        Presupuestos,PartidasPresupuesto,DecisionesPresupuesto,EventosPresupuesto,EjecucionesOrden,
        Detalleorden,Refaccionesorden,Pagos,RegistrosCobro,OperacionesCobro,OperacionesOrden,
        AreasTaller,UbicacionesVehiculo,MovimientosVehiculo,Servicios,Refacciones,AplicacionesRefaccion,
        Categoriasrefacciones,Proveedores,Compras,Detallecompra,Mecanicos)
    from taller.ejecucion_service import lock_execution
    from taller.ubicacion_service import lock_yard
    from taller.recepcion_files import create_journal,recover_journal
    from taller.recepcion_storage import validate_key
    logging.disable(logging.CRITICAL)
    checks=[]
    sessions=[];users=[];owned={};photo_keys=[];journal=None
    def guard(http=False):
        verify_destination(connection)
        if http and active_pid()!=pid:raise RuntimeError('Cambió el backend; no se enviarán más escrituras HTTP.')
    def check(label,condition):
        if not condition:raise AssertionError(label)
        checks.append(label)
    def signature():
        guard();result={}
        with connection.cursor() as c:
            c.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
            for table in [row[0] for row in c.fetchall()]:
                c.execute(sql.SQL("SELECT count(*),md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text)::text,'[]')) FROM {} t").format(sql.Identifier(table)))
                result[table]=c.fetchone()
        return result
    def file_signature():
        root=Path(settings.RECEPCIONES_PRIVATE_ROOT)
        return {str(p.relative_to(root)):(p.stat().st_size,p.stat().st_mtime_ns,p.stat().st_mode) for p in root.rglob('*') if p.is_file()} if root.exists() else {}

    class BrowserSession:
        # Sesión HTTP real; no pretende simular renderizado ni comportamiento del navegador.
        def __init__(self):
            self.jar=CookieJar();self.opener=build_opener(HTTPCookieProcessor(self.jar));self.csrf=None;sessions.append(self)
        def send(self,method,path,data=None,files=None,csrf=True,port=5173):
            if method!='GET':guard(http=True)
            headers={'Accept':'application/json','Origin':'http://localhost:5173'}
            if self.csrf and csrf:headers['X-CSRFToken']=self.csrf
            body=None
            if files is not None:
                boundary='integral'+uuid.uuid4().hex;headers['Content-Type']='multipart/form-data; boundary='+boundary
                chunks=[]
                for name,value in data.items():
                    chunks.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
                for name,content,mime in files:
                    chunks.extend([f'--{boundary}\r\nContent-Disposition: form-data; name="fotos"; filename="{name}"\r\nContent-Type: {mime}\r\n\r\n'.encode(),content,b'\r\n'])
                chunks.append(f'--{boundary}--\r\n'.encode());body=b''.join(chunks)
            elif data is not None:
                headers['Content-Type']='application/json';body=json.dumps(data).encode()
            try:response=self.opener.open(Request(f'http://127.0.0.1:{port}'+path,data=body,headers=headers,method=method),timeout=20)
            except HTTPError as error:response=error
            with response:return response.status,response.read(),{k.lower():v for k,v in response.headers.items()}
        def json(self,method,path,data=None,expected_code=200,**kwargs):
            code,raw,_=self.send(method,path,data,**kwargs)
            if code!=expected_code:raise RuntimeError(f'{method} {path.split("?")[0]}: HTTP {code}; esperado {expected_code}; cuerpo omitido.')
            return json.loads(raw) if raw else None
        def login(self,user,password):
            self.csrf=self.json('GET','/api/auth/sesion/')['csrfToken']
            state=self.json('POST','/api/auth/login/',{'username':user.username,'password':password})
            self.csrf=state['csrfToken'];return state
        def logout(self):
            self.json('POST','/api/auth/logout/',{});self.csrf=None

    before=signature();before_files=file_signature()
    nonce=uuid.uuid4().hex[:10]
    password=secrets.token_urlsafe(40)
    role_info={}
    results={}
    try:
        guard()
        reception_user=User.objects.create_user(username='integral_recepcion_'+nonce,password=password)
        users.append(reception_user);reception_user.groups.add(Group.objects.get(name='Recepción'))
        cash_user=User.objects.create_user(username='integral_cobros_'+nonce,password=password);users.append(cash_user)
        cash_group=Group.objects.filter(name='Cobros').first()
        if cash_group:
            cash_user.groups.add(cash_group);role_info['cobros']='grupo Cobros existente, sin modificar'
        else:
            permissions=Permission.objects.filter(content_type__app_label='taller',content_type__model='pagos',codename__in=['view_pagos','add_pagos'])
            check('Permisos financieros reales disponibles',permissions.count()==2)
            cash_user.user_permissions.add(*permissions);role_info['cobros']='permisos reales view_pagos/add_pagos asignados solo a la cuenta ficticia; no existe grupo Cobros'
        denied_user=User.objects.create_user(username='integral_sin_permiso_'+nonce,password=password);users.append(denied_user)
        check('Tres cuentas ordinarias sin superusuario',all(not u.is_superuser and not u.is_staff for u in users))
        receiver=BrowserSession();cashier=BrowserSession();denied=BrowserSession();anonymous=BrowserSession()
        rstate=receiver.login(reception_user,password);cstate=cashier.login(cash_user,password);nstate=denied.login(denied_user,password)
        check('Recepción usa sus permisos reales sin facultades financieras',rstate['permisos_recepcion']=={'consultar':True,'crear':True} and not any(rstate['permisos_cobros'].values()))
        check('Cobros tiene consulta y registro financiero',cstate['permisos_cobros']['consultar'] and cstate['permisos_cobros']['cobrar'])
        check('Cuenta sin permisos no hereda accesos',not any(nstate['permisos_recepcion'].values()) and not any(nstate['permisos_cobros'].values()))
        role_info['recepcion']='grupo Recepción existente; view_recepciones/add_recepciones'
        role_info['cobros_fotos']=bool(cstate['permisos_recepcion']['consultar'])
        customer=receiver.json('POST','/api/clientes/',{'nombre':'Cliente Ficticio Integral','apellidos':'Prueba Demo','telefono':'5550000000','correo':'integral@example.invalid','codigo_postal':'01234'},expected_code=201);owned['customer']=customer['id_cliente']
        car=receiver.json('POST','/api/vehiculos/',{'id_cliente':customer['id_cliente'],'placas':'I'+nonce,'marca':'Marca Ficticia','modelo':'Modelo Demo','anio':2020,'motorizacion':'2.0 Ficticio'},expected_code=201);owned['car']=car['id_vehiculo']
        area=receiver.json('POST','/api/areas/',{'nombre':'Área Ficticia Integral '+nonce,'capacidad':1,'activo':True},expected_code=201);owned['area']=area['id_area']
        service=receiver.json('POST','/api/servicios/',{'descripcion':'Servicio Ficticio Integral','costo_base':'250.35'},expected_code=201);owned['service']=service['id_servicio']
        category=receiver.json('POST','/api/categoriasrefacciones/',{'nombre':'Integral Ficticia '+nonce},expected_code=201);owned['category']=category['id_categoria']
        part=receiver.json('POST','/api/refacciones/',{'id_categoria':category['id_categoria'],'nombre':'Pieza Ficticia Integral','codigo':'I-'+nonce,'precio_venta':'79.90','stock_minimo':0,'clasificacion':'especifica',
            'aplicaciones':[{'marca':' marca   ficticia ','modelo':'modelo demo','anio_inicial':2020,'anio_final':2020,'motorizacion':'2.0 ficticio'}]},expected_code=201);owned['part']=part['id_refaccion']
        provider=receiver.json('POST','/api/proveedores/',{'nombre':'Proveedor Ficticio Integral','telefono':'5550000000','rfc':'I'+nonce.upper()},expected_code=201);owned['provider']=provider['id_proveedor']
        purchase=receiver.json('POST','/api/compras/',{'id_proveedor':provider['id_proveedor'],'fecha':str(timezone.localdate()),'referencia':'Compra Ficticia Integral'},expected_code=201);owned['purchase']=purchase['id_compra']
        entry=receiver.json('POST','/api/detallecompra/',{'id_compra':purchase['id_compra'],'id_refaccion':part['id_refaccion'],'cantidad':3,'costo_unitario':'20.00'},expected_code=201);owned['entry']=entry['id_detalle_compra']
        def stock(session=None):
            session=receiver if session is None else session
            return next(row for row in session.json('GET','/api/refacciones/inventario/') if row['id_refaccion']==owned['part'])['disponible']
        check('Existencia inicial ficticia de tres piezas',stock()==3)
        files=[]
        for fmt,extension,mime,color in [('JPEG','jpg','image/jpeg','blue'),('PNG','png','image/png','green'),('WEBP','webp','image/webp','red')]:
            buffer=BytesIO()
            with Image.new('RGB',(48,32),color) as img:img.save(buffer,format=fmt)
            files.append(('ficticia.'+extension,buffer.getvalue(),mime))
        payload={'id_vehiculo':car['id_vehiculo'],'id_area':area['id_area'],'entregado_por':'Persona Ficticia','motivo':'Falla ficticia para prueba integral',
            'kilometraje':'12345','combustible':'1/2','danos_visibles':'Marca ficticia en defensa','observaciones':'Prueba integral sin datos reales','pertenencias':'Accesorio ficticio',
            'fotos_descripciones':json.dumps(['Frente ficticio','Costado ficticio','Detalle ficticio'])}
        # Comprobar rechazo antes de crear la única orden, sin capturas parciales.
        receiver.json('POST','/api/recepciones/',payload,expected_code=403,files=files,csrf=False)
        reception=receiver.json('POST','/api/recepciones/',payload,expected_code=201,files=files)
        order_id=reception['id_orden'];receipt_id=reception['id_recepcion'];owned['order']=order_id
        check('Recepción crea una sola orden, sin mecánico obligatorio',Ordenestrabajo.objects.filter(id_vehiculo_id=owned['car']).count()==1 and Ordenestrabajo.objects.get(pk=order_id).id_mecanico_id is None)
        check('Recepción reutiliza vehículo y cliente',reception['id_vehiculo']==car['id_vehiculo'] and reception['cliente_nombre']==customer['nombre'] and reception['usuario_recibe']==reception_user.pk)
        check('Tres formatos de fotografías guardados completos',len(reception['fotos'])==3 and {p['tipo'] for p in reception['fotos']}=={'image/jpeg','image/png','image/webp'})
        photo_keys=list(FotosRecepcion.objects.filter(id_recepcion_id=receipt_id).values_list('clave',flat=True))
        check('Referencias de fotos estables y únicas',len(photo_keys)==len(set(photo_keys))==3 and all(validate_key(key) and not Path(key).is_absolute() for key in photo_keys))
        photo_hashes={}
        for photo in reception['fotos']:
            code,raw,headers=receiver.send('GET',photo['contenido_url'])
            check('Foto privada autenticada '+photo['tipo'],code==200 and headers['content-type']==photo['tipo'] and headers['cache-control']=='private, no-store')
            with Image.open(BytesIO(raw)) as image:check('Contenido real recuperado '+photo['tipo'],image.size==(48,32))
            photo_hashes[photo['id_foto']]=hashlib.sha256(raw).hexdigest()
            for label,session in [('sesión sin permiso',denied),('sin sesión',anonymous)]:
                check('Foto rechazada '+label+' '+photo['tipo'],session.send('GET',photo['contenido_url'])[0]==403)
            if not cstate['permisos_recepcion']['consultar']:
                check('Cobros no obtiene fotos por conocer su URL '+photo['tipo'],cashier.send('GET',photo['contenido_url'])[0]==403)
        check('Sesión sin permiso no consulta metadatos de recepción',denied.send('GET',f'/api/ordenestrabajo/{order_id}/recepcion/')[0]==403)
        for key in photo_keys:
            check('Archivo no público en Django',anonymous.send('GET','/private_media/'+key,port=8000)[0]==404)
            check('Archivo no público por Vite',anonymous.send('GET','/@fs'+str(Path(settings.RECEPCIONES_PRIVATE_ROOT)/key))[0] in [403,404])
        check('Área ocupada después de recepción',receiver.json('GET',f"/api/areas/{owned['area']}/")['ocupacion']==1)
        before_customer=receiver.json('GET',f"/api/clientes/{owned['customer']}/")
        before_car=receiver.json('GET',f"/api/vehiculos/{owned['car']}/")
        diagnostic=receiver.json('POST','/api/diagnosticos/',{'id_orden':order_id,'descripcion':'Hallazgo ficticio de ruido','trabajo_recomendado':'Realizar servicio y sustituir pieza ficticia'},expected_code=201)
        check('Diagnóstico vinculado con usuario y fecha del servidor',diagnostic['id_orden']==order_id and diagnostic['usuario']==reception_user.pk and bool(diagnostic['registrado_en']))
        budget=receiver.json('POST','/api/presupuestos/',{'id_orden':order_id,'partidas':[{'tipo':'servicio','id_servicio':owned['service'],'cantidad':1},{'tipo':'refaccion','id_refaccion':owned['part'],'cantidad':1}]},expected_code=201)
        budget_id=budget['id_presupuesto']
        check('Cotizar toma precio de catálogos y no consume stock',budget['total']=='330.25' and stock()==3)
        budget=receiver.json('POST',f'/api/presupuestos/{budget_id}/emitir/',{'revision':budget['revision']})
        budget=receiver.json('POST',f'/api/presupuestos/{budget_id}/decision/',{'revision':budget['revision'],'decision':'Autorizado','persona':'Persona Ficticia','medio':'presencial','observacion':'Autorización manual ficticia'})
        check('Autorización no registra cargos ni consumo',budget['estado']=='Autorizado' and stock()==3 and receiver.json('GET',f'/api/ordenestrabajo/{order_id}/resumen/')['total_orden']=='0.00')
        check('Presupuesto conserva contexto del cliente y vehículo',budget['contexto']['id_cliente']==owned['customer'] and budget['contexto']['id_vehiculo']==owned['car'] and budget['id_orden']==order_id)
        unassigned_cycle=receiver.json('GET',f'/api/ciclo-ordenes/?id_orden={order_id}')
        check('Cerrar sin mecánico queda bloqueado en Resumen',not unassigned_cycle['acciones']['terminar']['disponible'] and any('mecánico' in reason for reason in unassigned_cycle['acciones']['terminar']['motivos']))
        for line in budget['partidas']:
            receiver.json('POST','/api/ejecuciones/',{'id_orden':order_id,'id_partida':line['id_partida'],'cantidad':1,'clave_operacion':str(uuid.uuid4())},expected_code=409)
        receiver.json('POST','/api/ciclo-ordenes/',{'id_orden':order_id,'tipo':'terminar','clave_operacion':str(uuid.uuid4())},expected_code=409)
        check('Rechazos sin mecánico no generan cargo, consumo ni cierre',stock()==3 and receiver.json('GET',f'/api/ordenestrabajo/{order_id}/resumen/')['total_orden']=='0.00' and not OperacionesOrden.objects.filter(id_orden_id=order_id).exists())
        mechanic=receiver.json('POST','/api/mecanicos/',{'nombre':'Mecánico Ficticio Integral','telefono':'5550000001','especialidad':'Pruebas'},expected_code=201);owned['mechanic']=mechanic['id_mecanico']
        denied.json('POST',f'/api/ordenestrabajo/{order_id}/asignar-mecanico/',{'id_mecanico':owned['mechanic']},expected_code=403)
        assigned=receiver.json('POST',f'/api/ordenestrabajo/{order_id}/asignar-mecanico/',{'id_mecanico':owned['mechanic']})
        check('Mecánico asignado desde acción del detalle antes de ejecutar',assigned['id_mecanico']==owned['mechanic'] and assigned['estado']=='Pendiente')
        operations=[]
        for line in budget['partidas']:
            operation={'id_orden':order_id,'id_partida':line['id_partida'],'cantidad':1,'clave_operacion':str(uuid.uuid4())}
            response=receiver.json('POST','/api/ejecuciones/',operation,expected_code=201)
            execution=response['ejecucion'];operations.append(operation)
            check('Ejecución conserva origen, descripción y precio '+line['tipo'],execution['id_partida']==line['id_partida'] and execution['id_presupuesto']==budget_id and execution['version']==budget['version'] and execution['precio_unitario']==line['precio_unitario'] and execution['descripcion']==line['descripcion'])
            replay=receiver.json('POST','/api/ejecuciones/',operation)
            check('Reintento no duplica cargo '+line['tipo'],replay['repetida'] and replay['ejecucion']==execution)
            if line['tipo']=='refaccion':
                check('Compatibilidad revalidada con aplicación normalizada',execution['compatibilidad']['resultado']['estado']=='compatible')
                check('Pieza descontada una sola vez incluso tras reintento',stock()==2)
                receiver.json('POST','/api/ejecuciones/',{**operation,'clave_operacion':str(uuid.uuid4())},expected_code=409)
                check('Otro envío no supera cantidad autorizada ni consume otra pieza',stock()==2)
        amounts=receiver.json('GET',f'/api/ordenestrabajo/{order_id}/resumen/')
        check('Dos cargos suman exactamente el presupuesto una vez',amounts['total_orden']=='330.25' and amounts['saldo_pendiente']=='330.25' and Detalleorden.objects.filter(id_orden_id=order_id).count()==1 and Refaccionesorden.objects.filter(id_orden_id=order_id).count()==1)
        pay={'id_orden':order_id,'monto':'330.25','metodo':'Transferencia','referencia':'Referencia ficticia integral','observacion':'Cobro ficticio de prueba','clave_operacion':str(uuid.uuid4())}
        for label,session in [('Recepción',receiver),('sesión sin permiso',denied),('sin sesión',anonymous)]:
            for path,body in [('/api/pagos/',pay),('/api/anulaciones-pago/',{'id_orden':order_id,'id_pago':2147483647,'motivo':'Ficticio','clave_operacion':str(uuid.uuid4())}),('/api/reembolsos/',{'id_orden':order_id,'monto':'1.00','metodo':'Efectivo','motivo':'Ficticio','aplicaciones':[{'id_pago':2147483647,'monto':'1.00'}],'clave_operacion':str(uuid.uuid4())})]:
                check('Operación financiera rechazada '+label+' '+path,session.send('POST',path,body)[0]==403)
            check('Historial financiero protegido '+label,session.send('GET',f'/api/cobros/?id_orden={order_id}')[0]==403)
        closed=receiver.json('POST','/api/ciclo-ordenes/',{'id_orden':order_id,'tipo':'terminar','observacion':'Reparación ficticia terminada','clave_operacion':str(uuid.uuid4())},expected_code=201)
        check('Cierre registra usuario sin pendientes autorizados',closed['operacion']['usuario']==reception_user.pk and closed['operacion']['contexto']['pendientes_sin_ejecutar']==[])
        check('Terminar conserva el área ocupada y el saldo',receiver.json('GET',f"/api/areas/{owned['area']}/")['ocupacion']==1 and receiver.json('GET',f'/api/ciclo-ordenes/?id_orden={order_id}')['resumen']['saldo_pendiente']=='330.25')
        receiver.json('POST','/api/ciclo-ordenes/',{'id_orden':order_id,'tipo':'entregar','recibe_nombre':'Persona Ficticia','clave_operacion':str(uuid.uuid4())},expected_code=409)
        check('Entrega bloqueada antes de liquidar',not receiver.json('GET',f'/api/ciclo-ordenes/?id_orden={order_id}')['acciones']['entregar']['disponible'])
        paid=cashier.json('POST','/api/pagos/',pay,expected_code=201)
        check('Pago atribuido a Cobros y no a Recepción',paid['resultado']['usuario']==cash_user.pk and paid['resultado']['monto']=='330.25')
        repeated=cashier.json('POST','/api/pagos/',pay)
        check('Reintento de cobro conserva un solo pago',repeated['repetida'] and repeated['resultado']==paid['resultado'] and Pagos.objects.filter(id_orden_id=order_id).count()==1)
        cash=cashier.json('GET',f'/api/cobros/?id_orden={order_id}')
        check('Cobro deja saldo pendiente y saldo a favor en cero',cash['resumen']['cobrado_neto']=='330.25' and cash['resumen']['saldo_pendiente']=='0.00' and cash['resumen']['saldo_a_favor']=='0.00')
        cashier.json('POST','/api/pagos/',{**pay,'monto':'0.01','clave_operacion':str(uuid.uuid4())},expected_code=409)
        if not cstate['permisos_cobros']['anular']:
            check('Cobrar no concede permiso de anulación',cashier.send('POST','/api/anulaciones-pago/',{'id_orden':order_id,'id_pago':paid['resultado']['id_pago'],'motivo':'Ficticio','clave_operacion':str(uuid.uuid4())})[0]==403)
        delivery={'id_orden':order_id,'tipo':'entregar','recibe_nombre':'Persona Ficticia','observacion':'Entrega ficticia integral','clave_operacion':str(uuid.uuid4())}
        handed=receiver.json('POST','/api/ciclo-ordenes/',delivery,expected_code=201)
        receiver.json('POST','/api/ciclo-ordenes/',delivery)
        check('Entrega registra exactamente una salida física',handed['operacion']['contexto']['salida_generada'] and handed['operacion']['id_salida'] is not None and MovimientosVehiculo.objects.filter(id_orden_id=order_id,tipo='salida').count()==1)
        area_after=receiver.json('GET',f"/api/areas/{owned['area']}/")
        check('Entrega libera la capacidad del área',area_after['ocupacion']==0 and area_after['disponibles']==1 and not UbicacionesVehiculo.objects.filter(id_orden_id=order_id).exists())
        check('Entrega no vuelve a alterar el stock',stock()==2)
        receiver.logout();cashier.logout()
        receiver=BrowserSession();cashier=BrowserSession();receiver.login(reception_user,password);cashier.login(cash_user,password)
        reopened=receiver.json('GET',f'/api/ordenestrabajo/{order_id}/recepcion/')['recepcion']
        check('Recepción y fotos persisten tras nueva sesión',reopened==reception)
        for photo in reopened['fotos']:
            code,raw,_=receiver.send('GET',photo['contenido_url'])
            check('Contenido fotográfico persiste '+photo['tipo'],code==200 and hashlib.sha256(raw).hexdigest()==photo_hashes[photo['id_foto']])
        check('Diagnóstico persiste sin duplicación',receiver.json('GET',f'/api/diagnosticos/?id_orden={order_id}')==[diagnostic])
        reloaded_budget=receiver.json('GET',f'/api/presupuestos/{budget_id}/')
        # Disponible_actual es dinámico; el contenido emitido, origen y precio permanecen iguales.
        check('Contenido autorizado y contexto persisten',reloaded_budget['contexto']==budget['contexto'] and reloaded_budget['decision']==budget['decision'] and reloaded_budget['total']==budget['total'] and all({k:v for k,v in a.items() if k!='disponible_actual'}=={k:v for k,v in b.items() if k!='disponible_actual'} for a,b in zip(reloaded_budget['partidas'],budget['partidas'])))
        executions=receiver.json('GET',f'/api/ejecuciones/?id_orden={order_id}')
        check('Dos ejecuciones persistidas y ningún pendiente',len(executions['ejecuciones'])==2 and all(p['pendiente']==0 for version in executions['versiones'] for p in version['partidas']))
        cycle=receiver.json('GET',f'/api/ciclo-ordenes/?id_orden={order_id}')
        check('Cierre y entrega persisten por separado',cycle['estado_orden']=='Terminada' and cycle['entregada'] and [event['tipo'] for event in cycle['historial']]==['terminar','entregar'])
        location=receiver.json('GET',f'/api/ordenestrabajo/{order_id}/ubicacion/')
        check('Historial físico solo contiene ingreso y una salida',location['situacion']=='fuera' and [event['tipo'] for event in location['historial']]==['salida','ingreso'])
        reload_cash=cashier.json('GET',f'/api/cobros/?id_orden={order_id}')
        check('Pago y saldo cero persisten',reload_cash==cash)
        check('Cliente y vehículo reutilizados sin modificaciones ni duplicados',receiver.json('GET',f"/api/clientes/{owned['customer']}/")==before_customer and receiver.json('GET',f"/api/vehiculos/{owned['car']}/")==before_car and Clientes.objects.filter(pk=owned['customer']).count()==1 and Vehiculos.objects.filter(id_cliente_id=owned['customer']).count()==1)
        check('La prueba usó una sola orden y un solo presupuesto',Ordenestrabajo.objects.filter(id_vehiculo_id=owned['car']).count()==1 and Presupuestos.objects.filter(id_orden_id=order_id).count()==1)
        check('Mecánico permanece asignado tras nueva sesión',receiver.json('GET',f'/api/ordenestrabajo/{order_id}/')['id_mecanico']==owned['mechanic'])
        check('Stock final persistido de dos piezas',stock()==2)
        results={'orders_used':1,'photos':3,'diagnoses':1,'budgets':1,'service_executions':1,'part_executions':1,'stock_initial':3,'stock_final':2,'net_charges':'330.25','net_collected':'330.25','balance_due':'0.00','credit_balance':'0.00','area_occupancy_final':0,'physical_exits':1,'durable_reads_after_new_sessions':True}
        receiver.logout();cashier.logout();denied.logout()
    finally:
        # La limpieza ORM vuelve a verificar el destino, aunque el servidor se reinicie.
        guard()
        with transaction.atomic():
            lock_execution();lock_yard()
            order_ids=list(Ordenestrabajo.objects.filter(id_vehiculo_id=owned.get('car')).values_list('pk',flat=True)) if owned.get('car') else []
            receipt_ids=list(Recepciones.objects.filter(id_orden_id__in=order_ids).values_list('pk',flat=True))
            photo_keys=list(FotosRecepcion.objects.filter(id_recepcion_id__in=receipt_ids).values_list('clave',flat=True))
            if photo_keys:
                operation=uuid.uuid4().hex;token=int.from_bytes(hashlib.sha256(operation.encode()).digest()[:4],'big') & 0x7fffffff
                with connection.cursor() as c:c.execute('SELECT pg_advisory_xact_lock(%s,%s)',[74202,token])
                journal=create_journal(operation,token,photo_keys)
            OperacionesOrden.objects.filter(id_orden_id__in=order_ids).delete()
            RegistrosCobro.objects.filter(id_orden_id__in=order_ids).delete();OperacionesCobro.objects.filter(id_orden_id__in=order_ids).delete();Pagos.objects.filter(id_orden_id__in=order_ids).delete()
            Refaccionesorden.objects.filter(id_orden_id__in=order_ids).delete();Detalleorden.objects.filter(id_orden_id__in=order_ids).delete();EjecucionesOrden.objects.filter(id_orden_id__in=order_ids).delete()
            for budget in Presupuestos.objects.filter(id_orden_id__in=order_ids).order_by('-version'):
                DecisionesPresupuesto.objects.filter(presupuesto=budget).delete();EventosPresupuesto.objects.filter(presupuesto=budget).delete();PartidasPresupuesto.objects.filter(presupuesto=budget).delete();budget.delete()
            Diagnosticos.objects.filter(id_orden_id__in=order_ids).delete();FotosRecepcion.objects.filter(id_recepcion_id__in=receipt_ids).delete()
            UbicacionesVehiculo.objects.filter(id_orden_id__in=order_ids).delete();MovimientosVehiculo.objects.filter(id_orden_id__in=order_ids).delete();Recepciones.objects.filter(pk__in=receipt_ids).delete();Ordenestrabajo.objects.filter(pk__in=order_ids).delete()
            for key,model in [('entry',Detallecompra),('purchase',Compras),('provider',Proveedores)]:
                if owned.get(key):model.objects.filter(pk=owned[key]).delete()
            if owned.get('part'):AplicacionesRefaccion.objects.filter(id_refaccion_id=owned['part']).delete();Refacciones.objects.filter(pk=owned['part']).delete()
            for key,model in [('category',Categoriasrefacciones),('service',Servicios),('area',AreasTaller),('mechanic',Mecanicos),('car',Vehiculos),('customer',Clientes)]:
                if owned.get(key):model.objects.filter(pk=owned[key]).delete()
            session_keys={cookie.value for session in sessions for cookie in session.jar if cookie.name==settings.SESSION_COOKIE_NAME}
            Session.objects.filter(session_key__in=session_keys).delete()
            for user in reversed(users):user.delete()
        if journal:
            if not recover_journal(journal):raise RuntimeError('La limpieza privada de las fotos ficticias queda pendiente.')
    preserved=signature()==before
    files_preserved=file_signature()==before_files
    check('Todos los registros previos se conservaron y fixtures retiradas',preserved)
    check('Fotos ficticias retiradas y archivos privados previos conservados',files_preserved and all(not storages['recepciones'].exists(key) for key in photo_keys))
    print(json.dumps({'test_database_verified':True,'backend_settings_test_verified':True,'http_via_vite':True,'browser_visual_test':False,'roles':role_info,'checks_passed':len(checks),'checks':checks,'results':results,'existing_records_preserved':preserved,'private_files_preserved':files_preserved,'fictitious_records_sessions_photos_removed':True},ensure_ascii=False))
    connection.close()


if __name__=='__main__':
    try:main()
    except Exception as exc:
        import traceback
        print(json.dumps({'failure_type':type(exc).__name__,'frames':[{'file':Path(f.filename).name,'line':f.lineno,'function':f.name} for f in traceback.extract_tb(exc.__traceback__)]}),file=sys.stderr)
        # Mensajes propios de estado HTTP no contienen cuerpo, credenciales ni filas.
        if isinstance(exc,RuntimeError) and str(exc).startswith(('GET /api/','POST /api/')):print(str(exc),file=sys.stderr)
        sys.exit(1)
