"""Ejecutar una partida autorizada una sola vez por clave, bajo el bloqueo de stock."""
from decimal import Decimal
from django.db import connection
from django.db.models import Sum
from django.shortcuts import get_object_or_404
from .models import EjecucionesOrden, PartidasPresupuesto, Ordenestrabajo, Detalleorden, Refaccionesorden, AjustesEjecucion
from .presupuesto_service import lock_budgets, BudgetConflict, availability
from .recepcion_permissions import verify_test_database
from .inventario import validar_existencias
from .compatibilidad import validar_asignacion
from rest_framework.exceptions import ValidationError


def lock_execution():
    verify_test_database()
    if not connection.in_atomic_block:
        raise RuntimeError('Se requiere una transacción para ejecutar.')
    with connection.cursor() as cursor:
        cursor.execute('SELECT pg_advisory_xact_lock(%s,%s)',[74201,1])
    lock_budgets()  # Stock → compatibilidad → presupuestos → fila de orden.


def read_execution(execution):
    service = execution.tipo == 'servicio'
    cargo = execution.cargo_servicio if service else execution.cargo_refaccion
    return {'id_ejecucion':execution.pk,'clave_operacion':str(execution.clave_operacion),
        'id_orden':execution.id_orden_id,'id_partida':execution.partida_id,
        'id_presupuesto':execution.partida.presupuesto_id,'version':execution.partida.presupuesto.version,
        'usuario':execution.usuario_id,'fecha':execution.fecha,'tipo':execution.tipo,
        'codigo':execution.codigo,'descripcion':execution.descripcion,'cantidad':execution.cantidad,
        'precio_unitario':format(execution.precio_unitario,'.2f'),'subtotal':format(execution.subtotal,'.2f'),
        'compatibilidad':execution.compatibilidad,'id_cargo':cargo.pk}


def execute(values, actor):
    # La petición canónica excluye precios, fechas o identidades suministradas por el cliente.
    request = {key:values[key] for key in ['id_orden','id_partida','cantidad','confirmar_compatibilidad','observacion_compatibilidad']}
    existing = EjecucionesOrden.objects.filter(clave_operacion=values['clave_operacion']).first()
    if existing:
        if existing.usuario_id != actor.pk or existing.solicitud != request:
            raise BudgetConflict('La clave de operación ya se usó con otra petición o usuario.')
        return existing, True  # Recuperar un éxito previo incluso tras cerrar orden/sustituir versión.
    if AjustesEjecucion.objects.filter(clave_operacion=values['clave_operacion']).exists():
        raise BudgetConflict('La clave de operación pertenece a un ajuste; genera una para la ejecución.')
    order = get_object_or_404(Ordenestrabajo.objects.select_for_update().select_related('id_vehiculo'),pk=values['id_orden'])
    if order.estado not in ['Pendiente','En proceso']:
        raise BudgetConflict('No se pueden registrar ejecuciones en una orden terminada o cancelada.')
    if order.id_mecanico_id is None:
        raise BudgetConflict('Asigna un mecánico desde el detalle de la orden antes de registrar servicios realizados o piezas utilizadas.')
    line = get_object_or_404(PartidasPresupuesto.objects.select_related('presupuesto','refaccion'),pk=values['id_partida'])
    if line.presupuesto.id_orden_id != order.pk:
        raise ValidationError({'id_partida':'La partida no pertenece a esta orden.'})
    budget = line.presupuesto
    if budget.estado != 'Autorizado' or not hasattr(budget,'decision') or budget.decision.decision != 'Autorizado':
        raise BudgetConflict('La partida requiere una versión autorizada y vigente con su decisión registrada.')
    done = line.ejecuciones.aggregate(n=Sum('cantidad'))['n'] or 0
    if values['cantidad'] > line.cantidad-done:
        raise BudgetConflict('La cantidad supera el pendiente autorizado de esta partida.')
    evidence = None
    if line.tipo == 'refaccion':
        evidence = validar_asignacion(line.refaccion,order.id_vehiculo,values['confirmar_compatibilidad'],values['observacion_compatibilidad'])
        evidence['observacion'] = values['observacion_compatibilidad']
        if availability([line.refaccion_id])[line.refaccion_id] < values['cantidad']:
            raise ValidationError({'cantidad':'No hay existencias suficientes para utilizar esta pieza.'})
    execution = EjecucionesOrden.objects.create(clave_operacion=values['clave_operacion'],solicitud=request,
        id_orden=order,partida=line,usuario=actor,cantidad=values['cantidad'],tipo=line.tipo,
        codigo=line.codigo,descripcion=line.descripcion,precio_unitario=line.precio_unitario,
        subtotal=(Decimal(values['cantidad'])*line.precio_unitario).quantize(Decimal('0.01')),compatibilidad=evidence)
    if line.tipo == 'servicio':
        Detalleorden.objects.create(id_orden=order,id_servicio_id=line.servicio_id,cantidad=execution.cantidad,
            precio_unitario=execution.precio_unitario,ejecucion=execution)
    else:
        Refaccionesorden.objects.create(id_orden=order,id_refaccion_id=line.refaccion_id,cantidad=execution.cantidad,
            precio_unitario=execution.precio_unitario,ejecucion=execution)
    validar_existencias()  # Mismo cálculo y misma llave existentes; error revierte todo.
    return execution, False
