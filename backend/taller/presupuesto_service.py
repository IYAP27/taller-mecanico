"""Cotización manual: no crea ejecución, reservas, pagos ni movimientos físicos."""
from copy import deepcopy
from decimal import Decimal
from django.db import connection
from django.db.models import Max, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError
from .compatibilidad import lock_compatibilidad, validar_asignacion
from .models import (Ordenestrabajo, Presupuestos, PartidasPresupuesto,
                     EventosPresupuesto, DecisionesPresupuesto, Servicios, Refacciones,
                     Detallecompra, Refaccionesorden)

BORRADOR = 'Borrador'
PENDIENTE = 'Pendiente de autorización'
VIGENTES = [PENDIENTE, 'Autorizado', 'Rechazado']


class BudgetConflict(APIException):
    status_code = 409
    default_detail = 'El presupuesto cambió. Actualiza la consulta antes de continuar.'


def lock_budgets():
    lock_compatibilidad()  # Incluye verificación de la identidad PostgreSQL vigente.
    with connection.cursor() as cursor:
        cursor.execute('SELECT pg_advisory_xact_lock(%s,%s)', [74205, 1])


def get_order(order_id):
    order = get_object_or_404(Ordenestrabajo.objects.select_for_update().select_related('id_vehiculo__id_cliente'), pk=order_id)
    if order.estado not in ['Pendiente','En proceso']:
        raise BudgetConflict('La orden cerrada no admite nuevos presupuestos, cambios ni decisiones. Consulta su historial.')
    return order


def contexto_orden(order):
    car = order.id_vehiculo
    return {'id_orden': order.pk, 'id_vehiculo': car.pk, 'placas': car.placas,
            'marca': car.marca, 'modelo': car.modelo, 'anio': car.anio,
            'motorizacion': car.motorizacion, 'id_cliente': car.id_cliente_id,
            'cliente_nombre': car.id_cliente.nombre}


def event(budget, actor, kind, previous='', **detail):
    EventosPresupuesto.objects.create(presupuesto=budget, usuario=actor, tipo=kind,
        estado_anterior=previous, estado_nuevo=budget.estado, detalle=detail)


def check_revision(budget, revision):
    if budget.revision != revision:
        raise BudgetConflict('Hay una revisión más reciente. Actualiza antes de guardar o decidir.')


def prepare_lines(values, order):
    prepared = []
    seen = set()
    for position, data in enumerate(values, 1):
        kind = data['tipo']
        identity = data.get('id_servicio') if kind == 'servicio' else data.get('id_refaccion')
        key = kind, identity
        if key in seen:
            raise ValidationError({'partidas': 'No repitas el mismo servicio o refacción; ajusta su cantidad.'})
        seen.add(key)
        amount, price = data['cantidad'], data.get('precio_unitario')
        item = get_object_or_404(Servicios if kind == 'servicio' else Refacciones, pk=identity)
        if price is None:
            price = item.costo_base if kind == 'servicio' else item.precio_venta
        description = data.get('descripcion', item.descripcion if kind == 'servicio' else item.nombre)
        compatibility = None
        if kind == 'refaccion':
            observation = data.get('observacion_compatibilidad', '')
            compatibility = validar_asignacion(item, order.id_vehiculo, data.get('confirmar_compatibilidad', False), observation)
            compatibility['observacion'] = observation
        prepared.append(dict(posicion=position, tipo=kind,
            servicio=item if kind == 'servicio' else None,
            refaccion=item if kind == 'refaccion' else None,
            codigo=item.codigo if kind == 'refaccion' else '', descripcion=description,
            cantidad=amount, precio_unitario=price,
            subtotal=(Decimal(amount)*price).quantize(Decimal('0.01')), compatibilidad=compatibility))
    return prepared


def replace_lines(budget, prepared):
    budget.partidas.all().delete()
    for values in prepared:
        PartidasPresupuesto.objects.create(presupuesto=budget, **values)
    budget.total = sum((line['subtotal'] for line in prepared), Decimal('0.00'))


def execution_scope(order, confirmed=False):
    last = order.ejecuciones.aggregate(last=Max('id_ejecucion'))['last'] or 0
    if last and not confirmed:
        raise BudgetConflict('La orden ya tiene ejecuciones. Revisa y confirma que estas partidas son trabajo adicional; no copies pendientes ni cantidades ya realizadas.')
    adjustment = order.ajustes_ejecucion.aggregate(last=Max('id_ajuste'))['last'] or 0
    return {'ultima_ejecucion_considerada':last,'ultimo_ajuste_considerado':adjustment,'alcance_adicional_confirmado':bool(last and confirmed)}


def create_draft(order_id, actor, values=None, source=None, confirmar_alcance_adicional=False):
    order = get_order(order_id)
    if Presupuestos.objects.filter(id_orden=order, estado=BORRADOR).exists():
        raise BudgetConflict('La orden ya tiene un borrador. Continúa editándolo.')
    version = (Presupuestos.objects.filter(id_orden=order).aggregate(value=Max('version'))['value'] or 0)+1
    has_execution = order.ejecuciones.exists()
    if has_execution and source is not None:
        source_lines_copied = False
    else:
        source_lines_copied = source is not None
    scope = execution_scope(order, confirmar_alcance_adicional) if values else {}
    prepared = prepare_lines(values or [], order) if not source_lines_copied else None
    budget = Presupuestos.objects.create(id_orden=order, version=version, creado_por=actor,
                                        contexto={**contexto_orden(order),**scope}, origen=source)
    if not source_lines_copied:
        replace_lines(budget, prepared)
    else:
        # Copiar contenido y precios sin consultar precios actuales ni inventar confirmaciones.
        for old in source.partidas.all():
            compatibility = deepcopy(old.compatibilidad)
            if compatibility:
                compatibility['confirmacion_explicita'] = False
                compatibility['observacion'] = ''
                compatibility['requiere_revalidacion'] = True
            PartidasPresupuesto.objects.create(presupuesto=budget, posicion=old.posicion,
                tipo=old.tipo, servicio_id=old.servicio_id, refaccion_id=old.refaccion_id,
                codigo=old.codigo, descripcion=old.descripcion, cantidad=old.cantidad,
                precio_unitario=old.precio_unitario, subtotal=old.subtotal, compatibilidad=compatibility)
        budget.total = source.total
    budget.save(update_fields=['total'])
    event(budget, actor, 'creado', origen=source.pk if source else None, partidas_copiadas=source_lines_copied)
    return budget


def save_draft(budget, actor, revision, values, confirmar_alcance_adicional=False):
    check_revision(budget, revision)
    if budget.estado != BORRADOR:
        raise BudgetConflict('Una versión emitida no se edita. Crea una nueva versión.')
    order = get_order(budget.id_orden_id)
    scope = execution_scope(order, confirmar_alcance_adicional) if values else {}
    prepared = prepare_lines(values, order)
    replace_lines(budget, prepared)
    budget.contexto = {**contexto_orden(order),**scope}
    budget.revision += 1
    budget.save(update_fields=['total', 'contexto', 'revision'])
    event(budget, actor, 'actualizado', BORRADOR, revision=budget.revision, total=str(budget.total))
    return budget


def issue(budget, actor, revision):
    check_revision(budget, revision)
    if budget.estado != BORRADOR:
        raise BudgetConflict('Solo se puede emitir un borrador; esta versión ya está emitida.')
    order = get_order(budget.id_orden_id)
    lines = list(budget.partidas.all())
    if not lines:
        raise ValidationError({'partidas': 'Agrega al menos una partida antes de emitir.'})
    last = order.ejecuciones.aggregate(last=Max('id_ejecucion'))['last'] or 0
    last_adjustment = order.ajustes_ejecucion.aggregate(last=Max('id_ajuste'))['last'] or 0
    if last and (budget.contexto.get('ultima_ejecucion_considerada') != last or budget.contexto.get('ultimo_ajuste_considerado',0) != last_adjustment or not budget.contexto.get('alcance_adicional_confirmado')):
        raise BudgetConflict('Hay ejecuciones o ajustes que deben revisarse antes de emitir. Guarda el borrador confirmando solo el trabajo adicional.')
    # Releer la compatibilidad actual bajo el mismo bloqueo. El precio/descripcion son los cotizados.
    for line in lines:
        if line.tipo == 'refaccion':
            previous = line.compatibilidad or {}
            observation = previous.get('observacion', '')
            line.compatibilidad = validar_asignacion(line.refaccion, order.id_vehiculo,
                previous.get('confirmacion_explicita', False), observation)
            line.compatibilidad['observacion'] = observation
            line.save(update_fields=['compatibilidad'])
    for old in Presupuestos.objects.filter(id_orden=order, estado__in=VIGENTES):
        previous = old.estado
        old.estado = 'Sustituido'; old.revision += 1
        old.save(update_fields=['estado', 'revision'])
        event(old, actor, 'sustituido', previous, sustituido_por=budget.pk)
    budget.estado = PENDIENTE
    budget.emitido_en = timezone.now(); budget.emitido_por = actor
    budget.contexto = {**contexto_orden(order), **execution_scope(order, bool(last))}; budget.revision += 1
    budget.save(update_fields=['estado', 'emitido_en', 'emitido_por', 'contexto', 'revision'])
    event(budget, actor, 'emitido', BORRADOR, version=budget.version, total=str(budget.total))
    return budget


def decide(budget, actor, values):
    get_order(budget.id_orden_id)
    check_revision(budget, values['revision'])
    if budget.estado != PENDIENTE or DecisionesPresupuesto.objects.filter(presupuesto=budget).exists():
        raise BudgetConflict('Esta versión no está pendiente o ya tiene una decisión registrada.')
    DecisionesPresupuesto.objects.create(presupuesto=budget, usuario_comunica=actor,
        decision=values['decision'], persona=values['persona'], medio=values['medio'],
        observacion=values.get('observacion', ''))
    budget.estado = values['decision']; budget.revision += 1
    budget.save(update_fields=['estado', 'revision'])
    event(budget, actor, 'autorizado' if budget.estado == 'Autorizado' else 'rechazado', PENDIENTE,
          persona=values['persona'], medio=values['medio'], observacion=values.get('observacion', ''))
    return budget


def availability(part_ids):
    from .inventario import anotar_existencias
    return dict(anotar_existencias(Refacciones.objects.filter(pk__in=part_ids)).values_list('pk','disponible'))
