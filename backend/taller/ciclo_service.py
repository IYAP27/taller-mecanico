"""Cierre, cancelación y entrega: reparación, finanzas y presencia son independientes."""
from django.db.models import Sum
from .models import (OperacionesOrden,Ordenestrabajo,PartidasPresupuesto,Refaccionesorden,
                     UbicacionesVehiculo,MovimientosVehiculo)
from .ejecucion_service import lock_execution
from .ubicacion_service import lock_yard, register_movement
from .cobro_service import summary, totals
from .inventario import validar_existencias
from .presupuesto_service import BudgetConflict
from django.shortcuts import get_object_or_404

OPEN=['Pendiente','En proceso']
CLOSED=['Terminada','Cancelada']


def lock_cycle(order_id):
    lock_execution()  # Stock → compatibilidad → presupuesto.
    lock_yard()       # Patio antes de tomar la fila de orden; misma precedencia del CRUD.
    return get_object_or_404(Ordenestrabajo.objects.select_for_update(),pk=order_id)


def authorized_pending(order):
    # Incluye versiones sustituidas con decisión autorizada como pendientes no transferidos.
    result=[]
    for line in PartidasPresupuesto.objects.filter(presupuesto__id_orden=order,
            presupuesto__decision__decision='Autorizado').select_related('presupuesto').order_by('id_partida'):
        done=line.ejecuciones.aggregate(n=Sum('cantidad'))['n'] or 0
        if line.cantidad>done:
            result.append({'id_partida':line.pk,'version':line.presupuesto.version,
                'vigente':line.presupuesto.estado=='Autorizado','descripcion':line.descripcion,
                'cantidad':line.cantidad-done})
    return result


def physical(order):
    current=UbicacionesVehiculo.objects.select_related('id_area').filter(id_vehiculo_id=order.id_vehiculo_id).first()
    last=MovimientosVehiculo.objects.filter(id_orden=order).order_by('-fecha','-id_movimiento').first()
    return {'situacion':'otra_orden' if current and current.id_orden_id!=order.pk else 'en_taller' if current else
            'fuera' if last and last.tipo=='salida' else 'inconsistente' if last else 'sin_registro',
            'area':current.id_area.nombre if current and current.id_area_id else None,
            'id_salida':last.pk if last and last.tipo=='salida' else None}


def read_event(event):
    return {'clave_operacion':str(event.pk),'id_orden':event.id_orden_id,'tipo':event.tipo,
            'usuario':event.usuario_id,'fecha':event.fecha,'estado_anterior':event.estado_anterior,
            'estado_resultante':event.estado_resultante,'observacion':event.observacion,'motivo':event.motivo,
            'recibe_nombre':event.recibe_nombre,'id_salida':event.salida_id,'contexto':event.contexto}


def blockers(order,kind,amounts,position,delivered):
    reasons=[]
    if delivered:reasons.append('La entrega ya está registrada; no se repite ni se reabre la orden.')
    if kind in ['terminar','cancelar'] and order.estado not in OPEN:
        reasons.append('La acción requiere una orden abierta (Pendiente o En proceso).')
    if kind=='terminar' and order.id_mecanico_id is None:
        reasons.append('Asigna un mecánico desde el detalle de la orden antes de terminar la reparación.')
    if kind=='cancelar':
        if amounts['total_orden']!=0:reasons.append('Hay cargos netos por resolver. Revisa correcciones y devoluciones en Ejecución; los cargos históricos requieren revisión sin inventar vínculos.')
        if amounts['cobrado_neto']!=0:reasons.append('Hay cobrado neto por resolver. Revisa pagos, anulaciones y reembolsos en Cobros.')
        if Refaccionesorden.objects.filter(id_orden=order,ejecucion__isnull=True).exists():
            reasons.append('Hay refacciones históricas sin vínculo de ejecución ni destino físico verificable. Cancelar no puede reponerlas; requiere revisión posterior.')
    if kind=='entregar':
        if order.estado not in CLOSED:reasons.append('Primero termina la reparación o cancela la orden.')
        if amounts['saldo_pendiente']!=0:reasons.append('Hay saldo pendiente: revisa Cobros antes de entregar.')
        if amounts['saldo_a_favor']!=0:reasons.append('Hay saldo a favor: resuélvelo en Cobros antes de entregar.')
        if position['situacion']=='otra_orden':reasons.append('El vehículo está presente en otra orden. Revisa Ubicación; esta entrega no puede registrar la salida de esa otra orden.')
        if position['situacion']=='inconsistente':reasons.append('El historial físico no coincide con la presencia actual. Revisa Ubicación antes de entregar.')
    return reasons


def snapshot(order,user):
    amounts=totals(order);position=physical(order)
    history=list(order.operaciones_ciclo.order_by('fecha','clave_operacion'))
    delivered=any(e.tipo=='entregar' for e in history)
    permitted=user.is_authenticated and user.has_perm('taller.view_recepciones') and user.has_perm('taller.add_recepciones')
    actions={}
    for kind in ['terminar','cancelar','entregar']:
        reasons=blockers(order,kind,amounts,position,delivered)
        if not permitted:reasons.insert(0,'Tu cuenta necesita los permisos existentes de consulta y registro de recepción.')
        actions[kind]={'disponible':not reasons,'motivos':reasons}
    if order.estado in OPEN and order.id_mecanico_id is None:
        next_step='Asignar mecánico antes de ejecutar servicios, utilizar piezas o terminar la reparación. La cancelación sin reparación conserva sus condiciones.'
    elif amounts['saldo_pendiente'] or amounts['saldo_a_favor']:
        next_step='Revisar Cobros para resolver el saldo; '+('la entrega sigue registrada.' if delivered else 'puedes terminar la reparación con saldo, pero la entrega exige saldo pendiente y saldo a favor en cero.')
    elif delivered:next_step='Entrega registrada. Consulta su historial; no se requiere otra salida física.'
    elif order.estado in CLOSED:next_step='Registrar entrega. Si el vehículo está dentro, su salida física se registrará al confirmar.'
    else:next_step='Continuar el trabajo y terminar la reparación, o revisar si procede cancelar.'
    warnings=[]
    if order.estado=='Cancelada' and not any(e.tipo=='cancelar' for e in history) and Refaccionesorden.objects.filter(id_orden=order).exists():
        warnings.append('Cancelación histórica anterior a esta etapa: se conserva su exclusión previa de inventario, sin acreditar una devolución física ni inventar su destino.')
    return {'id_orden':order.pk,'estado_orden':order.estado,'usuario_actual':user.pk,
            'resumen':summary(order),'acciones':actions,'pendientes_autorizados':authorized_pending(order),
            'ubicacion':position,'entregada':delivered,'siguiente_paso':next_step,'avisos':warnings,
            'historial':[read_event(e) for e in history]}


def operate(values,actor):
    order=lock_cycle(values['id_orden'])
    request={k:v for k,v in values.items() if k!='clave_operacion'}
    request['pendientes_sin_ejecutar']=sorted(request['pendientes_sin_ejecutar'],key=lambda p:p['id_partida'])
    existing=OperacionesOrden.objects.filter(pk=values['clave_operacion']).first()
    if existing:
        if existing.usuario_id!=actor.pk or existing.solicitud!=request:
            raise BudgetConflict('La clave ya pertenece a otro usuario o petición de la orden.')
        return existing,True
    kind=values['tipo'];amounts=totals(order);position=physical(order)
    delivered=order.operaciones_ciclo.filter(tipo='entregar').exists()
    reasons=blockers(order,kind,amounts,position,delivered)
    if reasons:raise BudgetConflict({'detail':reasons})
    pending=authorized_pending(order) if kind=='terminar' else []
    if kind=='terminar':
        expected=[{'id_partida':p['id_partida'],'cantidad':p['cantidad']} for p in pending]
        confirmed=[{'id_partida':p['id_partida'],'cantidad':p['cantidad']} for p in request['pendientes_sin_ejecutar']]
        if expected!=confirmed or pending and not values['confirmar_pendientes']:
            raise BudgetConflict('Revisa y confirma cada partida autorizada pendiente, su cantidad actual y el motivo para dejarla sin ejecutar.')
    previous=order.estado
    target='Terminada' if kind=='terminar' else 'Cancelada' if kind=='cancelar' else previous
    context={'saldos':{k:format(v,'.2f') for k,v in amounts.items()},'ubicacion_previa':position,
             'pendientes_sin_ejecutar':request['pendientes_sin_ejecutar'],
             'partidas_revisadas':pending,'salida_generada':False}
    exit_id=position['id_salida'] if kind=='entregar' else None
    if kind=='entregar' and position['situacion']=='en_taller':
        movement=register_movement(order.pk,actor,'salida',observation=values['observacion'] or 'Salida física por entrega de la orden.')
        exit_id=movement.pk;context['salida_generada']=True
    event=OperacionesOrden.objects.create(clave_operacion=values['clave_operacion'],id_orden=order,tipo=kind,
        solicitud=request,usuario=actor,estado_anterior=previous,estado_resultante=target,
        observacion=values['observacion'],motivo=values['motivo'],recibe_nombre=values['recibe_nombre'],
        salida_id=exit_id,contexto=context)
    if kind!='entregar':
        order.estado=target;order.save(update_fields=['estado'])
    validar_existencias()  # Cancelar jamás restaura stock: solo cambia el estado y registra auditoría.
    return event,False
