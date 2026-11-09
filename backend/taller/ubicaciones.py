from django.db import transaction, IntegrityError
from django.db.models import Count, Prefetch
from django.db.models.deletion import ProtectedError
from rest_framework import serializers, viewsets, status
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import AreasTaller, UbicacionesVehiculo, MovimientosVehiculo, Ordenestrabajo
from .recepcion_permissions import CanViewReception, CanAddReception, verify_test_database
from .ubicacion_service import PhysicalConflict, lock_yard


class PresentVehicleSerializer(serializers.ModelSerializer):
    placas = serializers.CharField(source="id_orden.id_vehiculo.placas")
    cliente_nombre = serializers.CharField(source="id_orden.id_vehiculo.id_cliente.nombre")
    mecanico_nombre = serializers.CharField(source="id_orden.id_mecanico.nombre",allow_null=True)
    estado = serializers.CharField(source="id_orden.estado")

    class Meta:
        model = UbicacionesVehiculo
        fields = ["id_vehiculo","id_orden","placas","cliente_nombre","mecanico_nombre","estado"]


class AreaSerializer(serializers.ModelSerializer):
    capacidad = serializers.IntegerField(min_value=1,max_value=2147483647)
    ocupacion = serializers.IntegerField(read_only=True)
    disponibles = serializers.SerializerMethodField()
    vehiculos = PresentVehicleSerializer(source="ubicaciones",many=True,read_only=True)

    def get_disponibles(self, obj):
        return max(0,obj.capacidad-obj.ocupacion) if obj.activo else 0

    def validate_nombre(self, value):
        query = AreasTaller.objects.filter(nombre__iexact=value)
        if self.instance:
            query = query.exclude(pk=self.instance.pk)
        if query.exists():
            raise serializers.ValidationError("Ya existe un área con ese nombre.")
        return value

    def validate(self, attrs):
        if self.instance:
            occupied = UbicacionesVehiculo.objects.filter(id_area=self.instance).count()
            if not attrs.get("activo",self.instance.activo) and occupied:
                raise PhysicalConflict("No se puede desactivar un área ocupada.")
            if attrs.get("capacidad",self.instance.capacidad) < occupied:
                raise PhysicalConflict("La capacidad no puede ser menor que la ocupación actual.")
        return attrs

    class Meta:
        model = AreasTaller
        fields = ["id_area","nombre","descripcion","capacidad","activo","ocupacion","disponibles","vehiculos"]
        read_only_fields = ["id_area"]


class MovementRequestSerializer(serializers.Serializer):
    accion = serializers.ChoiceField(choices=["mover","sin_asignar","salida"])
    id_area = serializers.IntegerField(min_value=1,required=False,allow_null=True)
    observacion = serializers.CharField(max_length=1000,required=False,allow_blank=True,default="")

    def validate(self, attrs):
        if attrs["accion"] == "mover" and attrs.get("id_area") is None:
            raise serializers.ValidationError({"id_area":"Selecciona un área de destino."})
        if attrs["accion"] != "mover" and attrs.get("id_area") is not None:
            raise serializers.ValidationError({"id_area":"Este movimiento no admite destino."})
        return attrs


class MovementReadSerializer(serializers.ModelSerializer):
    origen_nombre = serializers.CharField(source="origen.nombre",allow_null=True)
    destino_nombre = serializers.CharField(source="destino.nombre",allow_null=True)
    usuario_nombre = serializers.CharField(source="usuario.username")

    class Meta:
        model = MovimientosVehiculo
        fields = ["id_movimiento","tipo","origen","origen_nombre","destino","destino_nombre","fecha","usuario","usuario_nombre","observacion"]


def location_snapshot(order_id):
    # El llamador mantiene el bloqueo mientras se materializa toda la respuesta.
    order = Ordenestrabajo.objects.select_related("id_vehiculo__id_cliente","id_mecanico").get(pk=order_id)
    current = UbicacionesVehiculo.objects.select_related("id_area").filter(id_orden=order).first()
    history = list(MovimientosVehiculo.objects.filter(id_orden=order).select_related("origen","destino","usuario"))
    situation = "en_taller" if current else ("fuera" if history and history[0].tipo == "salida" else "sin_registro")
    return {
        "orden":{"id_orden":order.pk,"placas":order.id_vehiculo.placas,
                 "cliente_nombre":order.id_vehiculo.id_cliente.nombre,
                 "mecanico_nombre":order.id_mecanico.nombre if order.id_mecanico else None,
                 "estado":order.estado},
        "situacion":situation,
        "area_actual":{"id_area":current.id_area_id,"nombre":current.id_area.nombre} if current and current.id_area else None,
        "historial":MovementReadSerializer(history,many=True).data,
    }


class AreaViewSet(viewsets.ModelViewSet):
    serializer_class = AreaSerializer
    authentication_classes = [SessionAuthentication]

    def get_permissions(self):
        return [IsAuthenticated(), CanViewReception() if self.action in ("list","retrieve","sin_asignar","tablero") else CanAddReception()]

    def get_queryset(self):
        verify_test_database()
        occupants = UbicacionesVehiculo.objects.select_related("id_orden__id_vehiculo__id_cliente","id_orden__id_mecanico").order_by("id_orden_id")
        query = AreasTaller.objects.annotate(ocupacion=Count("ubicaciones")).prefetch_related(Prefetch("ubicaciones",queryset=occupants))
        return query.filter(activo=True) if self.action == "list" and self.request.query_params.get("activas") == "1" else query

    def list(self, request, *args, **kwargs):
        with transaction.atomic():
            lock_yard()
            return super().list(request,*args,**kwargs)

    def retrieve(self, request, *args, **kwargs):
        with transaction.atomic():
            lock_yard()
            return super().retrieve(request,*args,**kwargs)

    def create(self, request, *args, **kwargs):
        try:
            with transaction.atomic():
                lock_yard()
                serializer = self.get_serializer(data=request.data)
                serializer.is_valid(raise_exception=True)
                area = serializer.save()
                return Response(self.get_serializer(self.get_queryset().get(pk=area.pk)).data,status=status.HTTP_201_CREATED)
        except IntegrityError:
            raise PhysicalConflict("El área no se guardó; comprueba nombre, capacidad y ocupación.") from None

    def update(self, request, *args, **kwargs):
        try:
            with transaction.atomic():
                lock_yard()
                area = self.get_object()
                serializer = self.get_serializer(area,data=request.data,partial=kwargs.pop("partial",False))
                serializer.is_valid(raise_exception=True)
                area = serializer.save()
                return Response(self.get_serializer(self.get_queryset().get(pk=area.pk)).data)
        except IntegrityError:
            raise PhysicalConflict("El área no se guardó; comprueba nombre, capacidad y ocupación.") from None

    def destroy(self, request, *args, **kwargs):
        with transaction.atomic():
            lock_yard()
            area = self.get_object()
            if area.ubicaciones.exists() or area.movimientos_origen.exists() or area.movimientos_destino.exists():
                raise PhysicalConflict("No se puede eliminar un área ocupada o con historial. Puedes desactivarla cuando quede vacía.")
            try:
                area.delete()
            except ProtectedError:
                raise PhysicalConflict("El área tiene referencias y no se puede eliminar.") from None
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False,methods=["get"],url_path="sin-asignar")
    def sin_asignar(self, request):
        with transaction.atomic():
            lock_yard()
            occupants = UbicacionesVehiculo.objects.filter(id_area__isnull=True).select_related("id_orden__id_vehiculo__id_cliente","id_orden__id_mecanico").order_by("id_orden_id")
            return Response(PresentVehicleSerializer(occupants,many=True).data)

    @action(detail=False,methods=["get"],url_path="tablero")
    def tablero(self, request):
        # Un solo punto de lectura: un traslado concurrente no puede mostrar el
        # mismo vehículo simultáneamente en un área y en la sección sin asignar.
        with transaction.atomic():
            lock_yard()
            areas = self.get_serializer(self.get_queryset(),many=True).data
            occupants = UbicacionesVehiculo.objects.filter(id_area__isnull=True).select_related("id_orden__id_vehiculo__id_cliente","id_orden__id_mecanico").order_by("id_orden_id")
            return Response({"areas":areas,"sin_asignar":PresentVehicleSerializer(occupants,many=True).data})
