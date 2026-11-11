from django.db import connection, transaction
from django.db.models import (
    BigIntegerField,
    F,
    OuterRef,
    Subquery,
    Sum,
    Value,
)
from django.db.models.functions import Coalesce
from rest_framework.exceptions import ValidationError

from .models import Detallecompra, Refacciones, Refaccionesorden, Ordenestrabajo


def anotar_existencias(queryset):
    """Única fórmula para lecturas y protección: compras - consumo bruto + reintegros aptos."""
    from .models import MovimientosInventarioAjuste

    # Conservar solo la exclusión histórica anterior a SQL 009. Una cancelación
    # auditada nueva conserva consumo y reintegros, incluso de piezas dañadas.
    legacy_cancelled = Ordenestrabajo.objects.filter(estado="Cancelada").exclude(
        operaciones_ciclo__tipo="cancelar").values("pk")

    def total(model, field, **filters):
        query = model.objects.filter(id_refaccion_id=OuterRef("pk"), **filters)
        if model is Refaccionesorden:
            query = query.exclude(id_orden_id__in=legacy_cancelled)
        if model is MovimientosInventarioAjuste:
            query = query.exclude(ajuste__id_orden_id__in=legacy_cancelled)
        query = query.order_by().values("id_refaccion").annotate(n=Sum(field)).values("n")
        return Coalesce(Subquery(query, output_field=BigIntegerField()), Value(0), output_field=BigIntegerField())

    return queryset.annotate(
        entradas_compras=total(Detallecompra, "cantidad"),
        unidades_asignadas=total(Refaccionesorden, "cantidad"),
        unidades_reintegradas=total(MovimientosInventarioAjuste, "cantidad_disponible"),
        unidades_no_reutilizables=total(MovimientosInventarioAjuste, "cantidad", destino="no_reutilizable"),
    ).annotate(disponible=F("entradas_compras")-F("unidades_asignadas")+F("unidades_reintegradas"))


def validar_existencias():
    refaccion = anotar_existencias(Refacciones.objects.all()).filter(disponible__lt=0).order_by("id_refaccion").first()
    if refaccion is not None:
        raise ValidationError({"detail": (
            f"No se puede realizar el cambio. La refacción {refaccion.codigo} ({refaccion.nombre}) "
            f"quedaría con {refaccion.disponible} unidades disponibles: {refaccion.entradas_compras} compradas, "
            f"{refaccion.unidades_asignadas} asignadas y {refaccion.unidades_reintegradas} reintegradas aptas. "
            "El cambio no se guardó."
        )})


class InventarioProtegidoMixin:
    def _operacion_protegida(self, operacion, *args, **kwargs):
        with transaction.atomic():
            # Todas las operaciones de estos módulos usan la misma llave.
            # PostgreSQL libera el bloqueo al terminar la transacción.
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT pg_advisory_xact_lock(%s, %s)",
                    [74201, 1],
                )

            respuesta = operacion(*args, **kwargs)

            if respuesta.status_code < 400:
                validar_existencias()

            return respuesta

    def create(self, request, *args, **kwargs):
        return self._operacion_protegida(
            super().create,
            request,
            *args,
            **kwargs,
        )

    def update(self, request, *args, **kwargs):
        return self._operacion_protegida(
            super().update,
            request,
            *args,
            **kwargs,
        )

    def destroy(self, request, *args, **kwargs):
        return self._operacion_protegida(
            super().destroy,
            request,
            *args,
            **kwargs,
        )