"""Ajustes append-only: reducir cargo no es devolver dinero al cliente."""
from decimal import Decimal
from django.db.models import Sum
from django.shortcuts import get_object_or_404
from .models import (AjustesEjecucion,AjustesCargo,MovimientosInventarioAjuste,EjecucionesOrden,Ordenestrabajo)
from .presupuesto_service import BudgetConflict
from .inventario import validar_existencias
from rest_framework.exceptions import ValidationError


def read_adjustment(adjustment):
    movement=getattr(adjustment,'movimiento_inventario',None)
    cargo=adjustment.ajuste_cargo
    return {'id_ajuste':adjustment.pk,'clave_operacion':str(adjustment.clave_operacion),
        'id_orden':adjustment.id_orden_id,'id_ejecucion':adjustment.ejecucion_id,'tipo':adjustment.tipo,
        'cantidad':adjustment.cantidad,'precio_unitario':format(adjustment.precio_unitario,'.2f'),
        'importe':format(adjustment.importe,'.2f'),'motivo':adjustment.motivo,'condicion':adjustment.condicion,
        'confirmar_no_utilizada':adjustment.confirmar_no_utilizada,'usuario':adjustment.usuario_id,'fecha':adjustment.fecha,
        'ajuste_cargo':{'id_ajuste_cargo':cargo.pk,'cargo_servicio':cargo.cargo_servicio_id,
                       'cargo_refaccion':cargo.cargo_refaccion_id,'importe':format(cargo.importe,'.2f')},
        'movimiento_inventario':{'id_movimiento':movement.pk,'id_refaccion':movement.id_refaccion_id,
            'tipo':movement.tipo,'cantidad':movement.cantidad,'cantidad_disponible':movement.cantidad_disponible,
            'destino':movement.destino} if movement else None}


def adjustment_totals(execution):
    amounts=execution.ajustes.aggregate(cantidad=Sum('cantidad'),importe=Sum('importe'))
    quantity=amounts['cantidad'] or 0
    credit=amounts['importe'] or Decimal('0.00')
    return {'revertida':quantity,'neta':execution.cantidad-quantity,'pendiente_ajuste':execution.cantidad-quantity,
        'importe_ajustado':format(credit,'.2f'),'importe_neto':format(execution.subtotal-credit,'.2f')}


def adjust(values,actor):
    request={key:values[key] for key in ['id_orden','id_ejecucion','tipo','cantidad','motivo','condicion','confirmar_no_utilizada']}
    existing=AjustesEjecucion.objects.filter(clave_operacion=values['clave_operacion']).first()
    if existing:
        if existing.usuario_id!=actor.pk or existing.solicitud!=request:
            raise BudgetConflict('La clave de operación ya pertenece a otra petición o usuario.')
        return existing,True
    if EjecucionesOrden.objects.filter(clave_operacion=values['clave_operacion']).exists():
        raise BudgetConflict('Esta clave ya se utilizó para una ejecución; genera una clave para el ajuste.')
    order=get_object_or_404(Ordenestrabajo.objects.select_for_update(),pk=values['id_orden'])
    if order.estado not in ['Pendiente','En proceso']:
        raise BudgetConflict('No se permiten ajustes en una orden terminada o cancelada.')
    execution=get_object_or_404(EjecucionesOrden.objects.select_for_update().select_related('partida'),pk=values['id_ejecucion'])
    if execution.id_orden_id!=order.pk:
        raise ValidationError({'id_ejecucion':'La ejecución no pertenece a esta orden.'})
    service=execution.tipo=='servicio'
    if (service and values['tipo']!='correccion_servicio') or (not service and values['tipo']=='correccion_servicio'):
        raise ValidationError({'tipo':'La operación no corresponde al tipo de ejecución.'})
    if values['cantidad']>adjustment_totals(execution)['pendiente_ajuste']:
        raise BudgetConflict('La cantidad supera lo ejecutado pendiente de corrección o devolución.')
    operation=AjustesEjecucion.objects.create(clave_operacion=values['clave_operacion'],solicitud=request,
        id_orden=order,ejecucion=execution,tipo=values['tipo'],cantidad=values['cantidad'],
        precio_unitario=execution.precio_unitario,importe=(Decimal(values['cantidad'])*execution.precio_unitario).quantize(Decimal('0.01')),
        motivo=values['motivo'],condicion=values['condicion'],confirmar_no_utilizada=values['confirmar_no_utilizada'],usuario=actor)
    AjustesCargo.objects.create(ajuste=operation,id_orden=order,importe=operation.importe,
        cargo_servicio=execution.cargo_servicio if service else None,
        cargo_refaccion=None if service else execution.cargo_refaccion)
    if not service:
        available=values['tipo']=='correccion_pieza' or values['condicion']=='apta'
        MovimientosInventarioAjuste.objects.create(ajuste=operation,id_refaccion_id=execution.partida.refaccion_id,
            tipo='correccion_consumo' if values['tipo']=='correccion_pieza' else 'devolucion_fisica',
            cantidad=operation.cantidad,cantidad_disponible=operation.cantidad if available else 0,
            destino='disponible' if available else 'no_reutilizable')
    validar_existencias()
    return operation,False
