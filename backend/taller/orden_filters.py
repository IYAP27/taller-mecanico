"""Criterios compartidos por Inicio y los listados de órdenes."""
from rest_framework.exceptions import PermissionDenied, ValidationError

from .ciclo_service import OPEN, CLOSED, blockers, physical
from .cobro_service import totals
from .ejecucion_service import lock_execution
from .ubicacion_service import lock_yard
from .recepcion_permissions import CanViewReception


def filter_orders(queryset, kind, request):
    if kind == 'en_curso':
        return queryset.filter(estado__in=OPEN).exclude(operaciones_ciclo__tipo='entregar')
    if kind != 'listos_entrega':
        raise ValidationError({'vista': 'Selecciona en_curso o listos_entrega.'})
    if not CanViewReception().has_permission(request, None):
        raise PermissionDenied('Necesitas permiso de consulta de recepción para revisar las órdenes listas para entregar.')
    # Mismos bloqueos que entrega, cobros, ejecución y ubicación. El llamador es atómico.
    lock_execution()
    lock_yard()
    candidates = queryset.filter(estado__in=CLOSED).exclude(operaciones_ciclo__tipo='entregar')
    ids = [order.pk for order in candidates if not blockers(order, 'entregar', totals(order), physical(order), False)]
    return queryset.filter(pk__in=ids)
