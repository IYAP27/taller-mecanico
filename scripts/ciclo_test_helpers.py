"""Transiciones de fixtures a través de la API auditada introducida en SQL 009."""
import uuid


def finish_payload(client,order_id):
    response=client.get(f'/api/ciclo-ordenes/?id_orden={order_id}')
    assert response.status_code==200
    return {'id_orden':order_id,'tipo':'terminar','clave_operacion':str(uuid.uuid4()),
            'observacion':'Cierre ficticio de regresión','confirmar_pendientes':True,
            'pendientes_sin_ejecutar':[{'id_partida':p['id_partida'],'cantidad':p['cantidad'],
                'motivo':'Pendiente ficticio expresamente descartado'} for p in response.json()['pendientes_autorizados']]}


def finish(client,order_id):
    return client.post('/api/ciclo-ordenes/',finish_payload(client,order_id),format='json')


def cancel(client,order_id):
    return client.post('/api/ciclo-ordenes/',{'id_orden':order_id,'tipo':'cancelar',
        'clave_operacion':str(uuid.uuid4()),'motivo':'Cancelación ficticia de regresión'},format='json')


def finish_http(request,order_id):
    code,data=request('GET',f'/api/ciclo-ordenes/?id_orden={order_id}')
    assert code==200
    return request('POST','/api/ciclo-ordenes/',{'id_orden':order_id,'tipo':'terminar',
        'clave_operacion':str(uuid.uuid4()),'confirmar_pendientes':True,
        'observacion':'Cierre ficticio HTTP de regresión',
        'pendientes_sin_ejecutar':[{'id_partida':p['id_partida'],'cantidad':p['cantidad'],
            'motivo':'Pendiente ficticio expresamente descartado'} for p in data['pendientes_autorizados']]})
