"""Presencia física independiente de reparación; escrituras serializadas por taller."""
from django.db import connection, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import APIException

from .models import AreasTaller, UbicacionesVehiculo, MovimientosVehiculo, Ordenestrabajo, OperacionesOrden
from .recepcion_permissions import verify_test_database


class PhysicalConflict(APIException):
    status_code = 409
    default_detail = "La ubicación cambió; actualiza la consulta e intenta nuevamente."


def lock_yard():
    verify_test_database()
    if not connection.in_atomic_block:
        raise RuntimeError("La ubicación requiere una transacción activa.")
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s,%s)", [74203,1])


def preserve_order_vehicle(order, vehicle):
    if (vehicle.pk != order.id_vehiculo_id
        and (UbicacionesVehiculo.objects.filter(id_orden=order).exists()
             or MovimientosVehiculo.objects.filter(id_orden=order).exists())):
        raise PhysicalConflict("La orden tiene historial físico; no se puede cambiar su vehículo.")


def register_movement(order_id, user, action, area_id=None, observation="", moment=None):
    with transaction.atomic():
        lock_yard()
        order = get_object_or_404(Ordenestrabajo.objects.select_for_update(),pk=order_id)
        if OperacionesOrden.objects.filter(id_orden=order,tipo="entregar").exists():
            raise PhysicalConflict("La entrega de esta orden ya está registrada; un ingreso posterior requiere otra orden.")
        current = UbicacionesVehiculo.objects.select_for_update().filter(id_vehiculo_id=order.id_vehiculo_id).first()
        if current and current.id_orden_id != order.pk:
            raise PhysicalConflict("El vehículo ya está presente en otra orden; usa esa orden para moverlo o registrar su salida.")
        origin_id = current.id_area_id if current else None
        if action == "ingreso" and current:
            raise PhysicalConflict("El vehículo ya tiene un ingreso físico vigente.")
        if action == "mover" and area_id is None:
            raise PhysicalConflict("Selecciona un área de destino.")
        if action in ("salida","sin_asignar") and area_id is not None:
            raise PhysicalConflict("Este movimiento no admite un área de destino.")
        if action not in ("ingreso","mover","sin_asignar","salida"):
            raise PhysicalConflict("Movimiento físico no válido.")
        if area_id is not None:
            target = get_object_or_404(AreasTaller,pk=area_id)
            if not target.activo:
                raise PhysicalConflict("El área de destino está inactiva.")
            if current and origin_id == area_id:
                raise PhysicalConflict("El vehículo ya se encuentra en esa área.")
            occupied = UbicacionesVehiculo.objects.filter(id_area=target).exclude(id_vehiculo_id=order.id_vehiculo_id).count()
            if occupied >= target.capacidad:
                raise PhysicalConflict("El área de destino no tiene lugares disponibles.")
        if action == "salida":
            last = MovimientosVehiculo.objects.filter(id_orden=order).first()
            if not current and last and last.tipo == "salida":
                raise PhysicalConflict("La salida física ya está registrada.")
            if current:
                current.delete()
            kind = "salida"
        else:
            if current and origin_id is None and area_id is None:
                raise PhysicalConflict("El vehículo ya está registrado sin área asignada.")
            UbicacionesVehiculo.objects.update_or_create(
                id_vehiculo_id=order.id_vehiculo_id,
                defaults={"id_orden":order,"id_area_id":area_id},
            )
            kind = "ingreso" if current is None else ("sin_asignar" if area_id is None else "traslado")
        return MovimientosVehiculo.objects.create(
            id_orden=order,tipo=kind,origen_id=origin_id,destino_id=area_id,
            fecha=moment or timezone.now(),usuario=user,observacion=observation,
        )
