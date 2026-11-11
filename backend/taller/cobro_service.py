"""Libro financiero append-only. No envía dinero ni modifica stock/trabajos."""
from decimal import Decimal
from zoneinfo import ZoneInfo
from django.db.models import Sum, F, DecimalField
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from .models import (Pagos, Ordenestrabajo, Detalleorden, Refaccionesorden, AjustesCargo,
                     OperacionesCobro, RegistrosCobro, AnulacionesPago, Reembolsos, AplicacionesReembolso)
from .ejecucion_service import lock_execution
from .presupuesto_service import BudgetConflict

ZERO = Decimal('0.00')


def money(value):
    return format(value, '.2f')


def sum_field(queryset, field='monto'):
    return queryset.aggregate(n=Sum(field))['n'] or ZERO


def lock_order(order_id):
    # Misma precedencia que ejecución/ajustes: stock → compatibilidad → presupuesto → orden.
    # No cambia existencias; el bloqueo compartido coordina las reducciones de cargos.
    lock_execution()
    return get_object_or_404(Ordenestrabajo.objects.select_for_update(), pk=order_id)


def totals(order):
    def charges(model):
        return model.objects.filter(id_orden=order).aggregate(n=Sum(
            F('cantidad') * F('precio_unitario'), output_field=DecimalField(max_digits=30, decimal_places=2)))['n'] or ZERO
    gross_service, gross_part = charges(Detalleorden), charges(Refaccionesorden)
    credit_service = sum_field(AjustesCargo.objects.filter(id_orden=order, cargo_servicio__isnull=False), 'importe')
    credit_part = sum_field(AjustesCargo.objects.filter(id_orden=order, cargo_refaccion__isnull=False), 'importe')
    gross_paid = sum_field(Pagos.objects.filter(id_orden=order))
    annulled = sum_field(AnulacionesPago.objects.filter(id_orden=order))
    refunded = sum_field(Reembolsos.objects.filter(id_orden=order))
    net_charges = gross_service + gross_part - credit_service - credit_part
    active_paid = gross_paid - annulled
    net_paid = active_paid - refunded
    pending, credit = max(net_charges-net_paid, ZERO), max(net_paid-net_charges, ZERO)
    return {'total_servicios':gross_service-credit_service, 'total_refacciones':gross_part-credit_part,
            'total_orden':net_charges, 'total_bruto':gross_service+gross_part,
            'total_servicios_bruto':gross_service,'total_refacciones_bruto':gross_part,
            'ajustes_servicios':credit_service,'ajustes_refacciones':credit_part,'total_ajustes':credit_service+credit_part,
            'pagos_recibidos':gross_paid,'total_anulado':annulled,'pagos_vigentes':active_paid,
            'total_reembolsado':refunded,'cobrado_neto':net_paid,'saldo_pendiente':pending,'saldo_a_favor':credit}


def summary(order):
    amounts = totals(order)
    return {'id_orden':order.pk, **{k:money(v) for k,v in amounts.items()},
            'saldo_favor_pendiente_resolver':amounts['saldo_a_favor']>ZERO}


def operation_meta(operation):
    return {'clave_operacion':str(operation.pk),'usuario':operation.usuario_id,'registrado_en':operation.fecha}


def raw_payment(payment):
    record = getattr(payment, 'registro', None)
    return {'id_pago':payment.pk,'id_orden':payment.id_orden_id,'fecha':payment.fecha,
            'monto':money(payment.monto),'metodo':payment.metodo,
            'origen':'registrado' if record else 'anterior',
            **(operation_meta(record.operacion) if record else {'clave_operacion':None,'usuario':None,'registrado_en':None}),
            'referencia':record.referencia if record else None,'observacion':record.observacion if record else None}


def read_payment(payment):
    annulment = getattr(payment, 'anulacion', None)
    refunded = sum_field(payment.reembolsos.all())
    return {**raw_payment(payment),'anulado':bool(annulment),'id_anulacion':annulment.pk if annulment else None,
            'reembolsado':money(refunded),'disponible_reembolso':money(ZERO if annulment else payment.monto-refunded),
            'puede_anular':not annulment and refunded==ZERO}


def read_annulment(record):
    return {'id_anulacion':record.pk,'id_orden':record.id_orden_id,'id_pago':record.pago_id,
            'monto':money(record.monto),'motivo':record.motivo,**operation_meta(record.operacion)}


def read_refund(record):
    return {'id_reembolso':record.pk,'id_orden':record.id_orden_id,'monto':money(record.monto),
            'metodo':record.metodo,'referencia':record.referencia,'motivo':record.motivo,
            **operation_meta(record.operacion),
            'aplicaciones':[{'id_pago':a.pago_id,'monto':money(a.monto)} for a in record.aplicaciones.order_by('pago_id')]}


def read_operation(operation):
    # Respuesta inmutable: los saldos actuales se consultan por separado.
    reader = {'cobro':lambda:raw_payment(operation.cobro.pago),
              'anulacion':lambda:read_annulment(operation.anulacion),
              'reembolso':lambda:read_refund(operation.reembolso)}
    return {'tipo':operation.tipo,'resultado':reader[operation.tipo]()}


def canonical(kind, values):
    result = {'tipo':kind}
    for key, value in values.items():
        if key=='clave_operacion':continue
        if key=='aplicaciones':
            value=sorted([{'id_pago':a['id_pago'],'monto':money(a['monto'])} for a in value],key=lambda a:a['id_pago'])
        elif isinstance(value,Decimal):value=money(value)
        result[key]=value
    return result


def operate(kind, values, actor):
    order = lock_order(values['id_orden'])
    request = canonical(kind,values)
    saved = OperacionesCobro.objects.filter(pk=values['clave_operacion']).first()
    if saved:
        if saved.usuario_id!=actor.pk or saved.solicitud!=request:
            raise BudgetConflict('La clave pertenece a otra petición o usuario; no se registró otra operación.')
        return saved,True
    # Toda revalidación ocurre bajo bloqueo de orden y el bloqueo compartido con ajustes.
    amounts=totals(order)
    if kind=='cobro':
        if order.estado not in ['Pendiente','En proceso','Terminada']:
            raise BudgetConflict('No se permiten nuevos cobros en una orden cancelada.')
        if values['monto']>amounts['saldo_pendiente']:
            raise BudgetConflict('El importe supera el saldo pendiente de cargos netos. No se admiten anticipos ni sobrepagos.')
    elif kind=='anulacion':
        payment=get_object_or_404(Pagos.objects.select_for_update(),pk=values['id_pago'])
        if payment.id_orden_id!=order.pk:raise ValidationError({'id_pago':'El pago no pertenece a la orden.'})
        if hasattr(payment,'anulacion'):raise BudgetConflict('El pago ya está anulado.')
        if payment.reembolsos.exists():raise BudgetConflict('No se puede anular un pago con importes ya reembolsados.')
    else:
        if values['monto']>amounts['saldo_a_favor']:
            raise BudgetConflict('El reembolso supera el saldo a favor existente.')
        if sum(a['monto'] for a in values['aplicaciones'])!=values['monto']:
            raise ValidationError({'aplicaciones':'La suma de los importes vinculados debe coincidir con el reembolso.'})
        for allocation in values['aplicaciones']:
            payment=get_object_or_404(Pagos.objects.select_for_update(),pk=allocation['id_pago'])
            if payment.id_orden_id!=order.pk:raise ValidationError({'aplicaciones':'Todos los pagos deben pertenecer a la orden.'})
            if hasattr(payment,'anulacion') or allocation['monto']>payment.monto-sum_field(payment.reembolsos.all()):
                raise BudgetConflict('Un pago vinculado está anulado o no tiene importe disponible suficiente.')
    operation=OperacionesCobro.objects.create(clave_operacion=values['clave_operacion'],id_orden=order,
        tipo=kind,solicitud=request,usuario=actor)
    if kind=='cobro':
        payment=Pagos.objects.create(id_orden=order,fecha=timezone.now().astimezone(ZoneInfo('America/Mexico_City')).date(),
                                    monto=values['monto'],metodo=values['metodo'])
        RegistrosCobro.objects.create(operacion=operation,id_orden=order,pago=payment,
                                     referencia=values['referencia'],observacion=values['observacion'])
    elif kind=='anulacion':
        AnulacionesPago.objects.create(operacion=operation,id_orden=order,pago=payment,monto=payment.monto,motivo=values['motivo'])
    else:
        refund=Reembolsos.objects.create(operacion=operation,id_orden=order,monto=values['monto'],metodo=values['metodo'],
                                       referencia=values['referencia'],motivo=values['motivo'])
        for allocation in values['aplicaciones']:
            AplicacionesReembolso.objects.create(reembolso=refund,id_orden=order,pago_id=allocation['id_pago'],monto=allocation['monto'])
    return operation,False
