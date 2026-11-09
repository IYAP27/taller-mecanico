from django.db.models.deletion import ProtectedError
from rest_framework import status, viewsets
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
from decimal import Decimal
from django.db.models import DecimalField, F, Sum, BigIntegerField, OuterRef, Subquery, Value
from rest_framework.decorators import action
from django.db.models.functions import Coalesce
from .inventario import InventarioProtegidoMixin
from .compatibilidad import CompatibilidadProtegidaMixin, evaluar, NOTA_UNIVERSAL, lock_compatibilidad
from .serializers import AplicacionRefaccionSerializer
from .recepcion_permissions import CanViewReception, verify_test_database
from .recepcion_permissions import CanAddReception
from .ubicacion_service import lock_yard, register_movement, preserve_order_vehicle

from .models import Clientes, Servicios, Mecanicos, Vehiculos, Proveedores, Categoriasrefacciones, Refacciones, Ordenestrabajo, Detalleorden, Refaccionesorden, Pagos, Compras, Detallecompra, Citas, Diagnosticos

from .serializers import (
    ClienteSerializer,
    ServicioSerializer,
    MecanicoSerializer,
    VehiculoSerializer,
    ProveedorSerializer,
    CategoriaRefaccionSerializer,
    RefaccionSerializer,
    OrdenTrabajoSerializer,
    DetalleOrdenSerializer,
    RefaccionOrdenSerializer,
    PagoSerializer,
    CompraSerializer, 
    DetalleCompraSerializer,
    CitaSerializer,
    DiagnosticoSerializer,
)


class ClienteViewSet(viewsets.ModelViewSet):
    queryset = Clientes.objects.all().order_by("id_cliente")
    serializer_class = ClienteSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {"detail": "No se puede eliminar un cliente con vehículos asociados."},
                status=status.HTTP_409_CONFLICT,
            )

class ServicioViewSet(viewsets.ModelViewSet):
    queryset = Servicios.objects.all().order_by("id_servicio")
    serializer_class = ServicioSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {
                    "detail": (
                        "No se puede eliminar un servicio "
                        "que está asociado a órdenes de trabajo."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )

class MecanicoViewSet(viewsets.ModelViewSet):
    queryset = Mecanicos.objects.all().order_by("id_mecanico")
    serializer_class = MecanicoSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {
                    "detail": (
                        "No se puede eliminar un mecánico "
                        "que tiene órdenes de trabajo asociadas."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )

class VehiculoViewSet(CompatibilidadProtegidaMixin, viewsets.ModelViewSet):
    queryset = (
        Vehiculos.objects
        .select_related("id_cliente")
        .all()
        .order_by("id_vehiculo")
    )
    serializer_class = VehiculoSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {
                    "detail": (
                        "No se puede eliminar un vehículo "
                        "que tiene órdenes o citas asociadas."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )

class ProveedorViewSet(viewsets.ModelViewSet):
    queryset = Proveedores.objects.all().order_by("id_proveedor")
    serializer_class = ProveedorSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {
                    "detail": (
                        "No se puede eliminar un proveedor "
                        "que tiene compras asociadas."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )

class CategoriaRefaccionViewSet(viewsets.ModelViewSet):
    queryset = Categoriasrefacciones.objects.all().order_by("id_categoria")
    serializer_class = CategoriaRefaccionSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {
                    "detail": (
                        "No se puede eliminar una categoría "
                        "que tiene refacciones asociadas."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )

class RefaccionViewSet(CompatibilidadProtegidaMixin, viewsets.ModelViewSet):
    queryset = (
        Refacciones.objects
        .select_related("id_categoria")
        .prefetch_related("aplicaciones")
        .all()
        .order_by("id_refaccion")
    )
    serializer_class = RefaccionSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {
                    "detail": (
                        "No se puede eliminar una refacción "
                        "que está asociada a compras u órdenes de trabajo."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )
    
    @action(detail=False, methods=["get"], url_path="para-orden")
    def para_orden(self, request):
        from django.db import transaction
        from django.shortcuts import get_object_or_404
        try:
            order_id = int(request.query_params.get("id_orden", ""))
            if not 1 <= order_id <= 2147483647:
                raise ValueError
        except (ValueError, TypeError):
            raise ValidationError({"id_orden": "Indica una orden válida."})
        choice = request.query_params.get("filtro", "todas")
        if choice not in ["todas", "compatibles", "universales"]:
            raise ValidationError({"filtro": "Usa compatibles, universales o todas."})
        with transaction.atomic():
            lock_compatibilidad()
            order = get_object_or_404(Ordenestrabajo.objects.select_related("id_vehiculo"), pk=order_id)
            parts = []
            for part in self.get_queryset():
                result = evaluar(part, order.id_vehiculo)
                if choice == "universales" and part.clasificacion != "universal":
                    continue
                if choice == "compatibles" and result["estado"] != "compatible":
                    continue
                parts.append({**self.get_serializer(part).data, "compatibilidad": result})
            vehicle = order.id_vehiculo
            return Response({"vehiculo": {"id_vehiculo": vehicle.pk, "placas": vehicle.placas,
                "marca": vehicle.marca, "modelo": vehicle.modelo, "anio": vehicle.anio,
                "motorizacion": vehicle.motorizacion}, "refacciones": parts,
                "nota_universal": NOTA_UNIVERSAL})

    @action(detail=False, methods=["get"], url_path="inventario")
    def inventario(self, request):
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
            self.get_queryset()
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
                disponible=(
                    F("entradas_compras") - F("unidades_asignadas")
                )
            )
        )

        datos = [
            {
                "id_refaccion": refaccion.id_refaccion,
                "codigo": refaccion.codigo,
                "nombre": refaccion.nombre,
                "categoria_nombre": refaccion.id_categoria.nombre,
                "clasificacion": refaccion.clasificacion,
                "aplicaciones": AplicacionRefaccionSerializer(refaccion.aplicaciones.all(), many=True).data,
                "entradas_compras": refaccion.entradas_compras,
                "unidades_asignadas": refaccion.unidades_asignadas,
                "disponible": refaccion.disponible,
                "stock_minimo": refaccion.stock_minimo,
                "requiere_reposicion": (
                    refaccion.disponible <= refaccion.stock_minimo
                ),
            }
            for refaccion in refacciones
        ]

        return Response(datos)

class OrdenTrabajoViewSet(InventarioProtegidoMixin, CompatibilidadProtegidaMixin, viewsets.ModelViewSet):
    queryset = (
        Ordenestrabajo.objects
        .select_related(
            "id_vehiculo__id_cliente",
            "id_mecanico",
            "recepcion",
        )
        .order_by("-id_orden")
    )
    serializer_class = OrdenTrabajoSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def perform_update(self, serializer):
        from django.db import transaction
        with transaction.atomic():
            lock_yard()
            fresh = Ordenestrabajo.objects.select_for_update().get(pk=serializer.instance.pk)
            if "id_vehiculo" in serializer.validated_data:
                preserve_order_vehicle(fresh,serializer.validated_data["id_vehiculo"])
            serializer.instance = fresh
            serializer.save()

    @action(detail=True,methods=["get"],url_path="ubicacion",
            permission_classes=[IsAuthenticated,CanViewReception])
    def ubicacion(self, request, pk=None):
        from django.db import transaction
        from .ubicaciones import location_snapshot
        with transaction.atomic():
            lock_yard()
            order = self.get_object()
            return Response(location_snapshot(order.pk))

    @action(detail=True,methods=["post"],url_path="mover",
            permission_classes=[IsAuthenticated,CanAddReception])
    def mover(self, request, pk=None):
        from django.db import transaction
        from .ubicaciones import MovementRequestSerializer, location_snapshot
        serializer = MovementRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            lock_yard()
            order = self.get_object()
            values = serializer.validated_data
            register_movement(order.pk,request.user,values["accion"],values.get("id_area"),values["observacion"])
            return Response(location_snapshot(order.pk),status=201)

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {
                    "detail": (
                        "No se puede eliminar una orden que tiene "
                        "servicios, refacciones, pagos o diagnósticos "
                        "asociados, una recepción o historial de ubicación."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )
    
    @action(detail=True, methods=["get"], url_path="recepcion",
            permission_classes=[IsAuthenticated, CanViewReception])
    def recepcion(self, request, pk=None):
        from .recepciones import ReceptionReadSerializer
        verify_test_database()
        order = self.get_object()
        reception = getattr(order, "recepcion", None)
        return Response({"recepcion":ReceptionReadSerializer(reception).data if reception else None})

    @action(detail=True, methods=["get"], url_path="resumen")
    def resumen(self, request, pk=None):
        orden = self.get_object()

        def sumar_detalles(queryset):
            resultado = queryset.aggregate(
                total=Sum(
                    F("cantidad") * F("precio_unitario"),
                    output_field=DecimalField(
                        max_digits=30,
                        decimal_places=2,
                    ),
                )
            )
            return resultado["total"] or Decimal("0.00")

        total_servicios = sumar_detalles(
            Detalleorden.objects.filter(id_orden=orden)
        )

        total_refacciones = sumar_detalles(
            Refaccionesorden.objects.filter(id_orden=orden)
        )

        resultado_pagos = (
            Pagos.objects
            .filter(id_orden=orden)
            .aggregate(total=Sum("monto"))
        )
        pagos_recibidos = (
            resultado_pagos["total"] or Decimal("0.00")
        )

        total_orden = total_servicios + total_refacciones
        diferencia = total_orden - pagos_recibidos

        saldo_pendiente = max(diferencia, Decimal("0.00"))
        saldo_a_favor = max(-diferencia, Decimal("0.00"))

        return Response({
            "id_orden": orden.id_orden,
            "total_servicios": format(total_servicios, ".2f"),
            "total_refacciones": format(total_refacciones, ".2f"),
            "total_orden": format(total_orden, ".2f"),
            "pagos_recibidos": format(pagos_recibidos, ".2f"),
            "saldo_pendiente": format(saldo_pendiente, ".2f"),
            "saldo_a_favor": format(saldo_a_favor, ".2f"),
        })

class DetalleOrdenViewSet(viewsets.ModelViewSet):
    queryset = (
        Detalleorden.objects
        .select_related("id_orden", "id_servicio")
        .order_by("id_detalle")
    )
    serializer_class = DetalleOrdenSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = super().get_queryset()
        valor = self.request.query_params.get("id_orden")

        if valor is None:
            return queryset

        try:
            id_orden = int(valor)
        except (ValueError, TypeError):
            raise ValidationError({
                "id_orden": "Indica un identificador entero válido."
            })

        if not 1 <= id_orden <= 2147483647:
            raise ValidationError({
                "id_orden": "El identificador está fuera del rango válido."
            })

        return queryset.filter(id_orden_id=id_orden)

class RefaccionOrdenViewSet(InventarioProtegidoMixin, CompatibilidadProtegidaMixin, viewsets.ModelViewSet):
    queryset = (
        Refaccionesorden.objects
        .select_related("id_orden__id_vehiculo", "id_refaccion")
        .prefetch_related("id_refaccion__aplicaciones", "validaciones_compatibilidad")
        .order_by("id_refaccion_orden")
    )
    serializer_class = RefaccionOrdenSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = super().get_queryset()
        valor = self.request.query_params.get("id_orden")

        if valor is None:
            return queryset

        try:
            id_orden = int(valor)
        except (ValueError, TypeError):
            raise ValidationError({
                "id_orden": "Indica un identificador entero válido."
            })

        if not 1 <= id_orden <= 2147483647:
            raise ValidationError({
                "id_orden": "El identificador está fuera del rango válido."
            })

        return queryset.filter(id_orden_id=id_orden)

class PagoViewSet(viewsets.ModelViewSet):
    queryset = Pagos.objects.all().order_by("-id_pago")
    serializer_class = PagoSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = super().get_queryset()
        valor = self.request.query_params.get("id_orden")

        if valor is None:
            return queryset

        try:
            id_orden = int(valor)
        except (ValueError, TypeError):
            raise ValidationError({
                "id_orden": "Indica un identificador entero válido."
            })

        if not 1 <= id_orden <= 2147483647:
            raise ValidationError({
                "id_orden": "El identificador está fuera del rango válido."
            })

        return queryset.filter(id_orden_id=id_orden)

class CompraViewSet(viewsets.ModelViewSet):
    queryset = (
        Compras.objects
        .select_related("id_proveedor")
        .order_by("-id_compra")
    )
    serializer_class = CompraSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {
                    "detail": (
                        "No se puede eliminar una compra "
                        "que tiene refacciones asociadas. "
                        "Primero retira sus detalles."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )


class DetalleCompraViewSet(InventarioProtegidoMixin, viewsets.ModelViewSet):
    queryset = (
        Detallecompra.objects
        .select_related("id_compra", "id_refaccion")
        .order_by("id_detalle_compra")
    )
    serializer_class = DetalleCompraSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = super().get_queryset()
        valor = self.request.query_params.get("id_compra")

        if valor is None:
            return queryset

        try:
            id_compra = int(valor)
        except (ValueError, TypeError):
            raise ValidationError({
                "id_compra": "Indica un identificador entero válido."
            })

        if not 1 <= id_compra <= 2147483647:
            raise ValidationError({
                "id_compra": "El identificador está fuera del rango válido."
            })

        return queryset.filter(id_compra_id=id_compra)

class CitaViewSet(viewsets.ModelViewSet):
    queryset = (
        Citas.objects
        .select_related("id_vehiculo__id_cliente")
        .order_by("-fecha", "horario", "id_cita")
    )
    serializer_class = CitaSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

class DiagnosticoViewSet(viewsets.ModelViewSet):
    queryset = Diagnosticos.objects.all().order_by(
        "-fecha",
        "-id_diagnostico",
    )
    serializer_class = DiagnosticoSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = super().get_queryset()
        valor = self.request.query_params.get("id_orden")

        if valor is None:
            return queryset

        try:
            id_orden = int(valor)
        except (ValueError, TypeError):
            raise ValidationError({
                "id_orden": "Indica un identificador entero válido."
            })

        if not 1 <= id_orden <= 2147483647:
            raise ValidationError({
                "id_orden": "El identificador está fuera del rango válido."
            })

        return queryset.filter(id_orden_id=id_orden)
