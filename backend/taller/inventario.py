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

from .models import Detallecompra, Refacciones, Refaccionesorden


def validar_existencias():
    entradas = (
        Detallecompra.objects
        .filter(id_refaccion_id=OuterRef("pk"))
        .order_by()
        .values("id_refaccion")
        .annotate(total=Sum("cantidad"))
        .values("total")
    )

    asignadas = (
        Refaccionesorden.objects
        .filter(id_refaccion_id=OuterRef("pk"))
        .exclude(id_orden__estado="Cancelada")
        .order_by()
        .values("id_refaccion")
        .annotate(total=Sum("cantidad"))
        .values("total")
    )

    refacciones = (
        Refacciones.objects
        .annotate(
            entradas_compras=Coalesce(
                Subquery(
                    entradas,
                    output_field=BigIntegerField(),
                ),
                Value(0),
                output_field=BigIntegerField(),
            ),
            unidades_asignadas=Coalesce(
                Subquery(
                    asignadas,
                    output_field=BigIntegerField(),
                ),
                Value(0),
                output_field=BigIntegerField(),
            ),
        )
        .annotate(
            disponible=F("entradas_compras") - F("unidades_asignadas")
        )
        .filter(disponible__lt=0)
        .order_by("id_refaccion")
    )

    refaccion = refacciones.first()

    if refaccion is not None:
        raise ValidationError({
            "detail": (
                f"No se puede realizar el cambio. "
                f"La refacción {refaccion.codigo} "
                f"({refaccion.nombre}) quedaría con "
                f"{refaccion.disponible} unidades disponibles: "
                f"{refaccion.entradas_compras} compradas y "
                f"{refaccion.unidades_asignadas} asignadas. "
                f"El cambio no se guardó."
            )
        })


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