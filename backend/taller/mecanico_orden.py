"""Asignación explícita en orden abierta, sin completar retrospectivamente su historial."""
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from .ciclo_service import lock_cycle, OPEN
from .models import Mecanicos
from .presupuesto_service import BudgetConflict


class AssignMechanicInput(serializers.Serializer):
    id_mecanico=serializers.IntegerField(min_value=1,max_value=2147483647)

    def to_internal_value(self,data):
        if isinstance(data,dict) and set(data)-set(self.fields):
            raise serializers.ValidationError({'detail':'Selecciona únicamente el mecánico; no se cambian estado ni datos históricos.'})
        return super().to_internal_value(data)


def assign_mechanic(order_id,mechanic_id):
    # Reutiliza las llaves y la fila de orden de ejecución, cierre, finanzas y patio.
    order=lock_cycle(order_id)
    if order.estado not in OPEN or order.operaciones_ciclo.filter(tipo='entregar').exists():
        raise BudgetConflict('La orden cerrada o entregada conserva su historial; no se asigna mecánico retroactivamente.')
    mechanic=get_object_or_404(Mecanicos,pk=mechanic_id)
    if order.id_mecanico_id!=mechanic.pk:
        order.id_mecanico=mechanic
        order.save(update_fields=['id_mecanico'])
    return order
