"""Comparación declarada por el taller; nunca inferir aplicaciones por nombre."""
from django.db import connection, transaction
from rest_framework.exceptions import ValidationError
from .recepcion_permissions import verify_test_database

NOTA_UNIVERSAL = "Universal declarada por el taller: verifica las especificaciones antes de usar."


def normalizar(value):
    return " ".join((value or "").split()).upper()


def evaluar(refaccion, vehiculo):
    if refaccion.clasificacion == "universal":
        return {"estado": "compatible", "motivo": NOTA_UNIVERSAL}
    if refaccion.clasificacion == "sin_clasificar":
        return {"estado": "por_verificar", "motivo": "Compatibilidad por verificar: refacción sin clasificar."}
    marca, modelo = normalizar(vehiculo.marca), normalizar(vehiculo.modelo)
    if not marca or not modelo or not vehiculo.anio:
        return {"estado": "por_verificar", "motivo": "Compatibilidad por verificar: faltan marca, modelo o año del vehículo."}
    apps = list(refaccion.aplicaciones.all())
    if not apps:
        return {"estado": "por_verificar", "motivo": "Compatibilidad por verificar: no hay aplicaciones declaradas."}
    motor = normalizar(vehiculo.motorizacion)
    unknown = False
    for app in apps:
        if (normalizar(app.marca) == marca and normalizar(app.modelo) == modelo
                and app.anio_inicial <= vehiculo.anio <= app.anio_final):
            required = normalizar(app.motorizacion)
            if not required or required == motor:
                return {"estado": "compatible", "motivo": "Coincide con una aplicación declarada por el taller."}
            if not motor:
                unknown = True
    if unknown:
        return {"estado": "por_verificar", "motivo": "Compatibilidad por verificar: falta la motorización del vehículo."}
    return {"estado": "incompatible", "motivo": "El vehículo no coincide con ninguna aplicación declarada."}


def evidencia(refaccion, vehiculo, resultado):
    return {
        "resultado": resultado,
        "confirmacion_explicita": resultado["estado"] == "por_verificar",
        "refaccion": {"id_refaccion": refaccion.pk, "codigo": refaccion.codigo,
                      "clasificacion": refaccion.clasificacion},
        "vehiculo": {"id_vehiculo": vehiculo.pk, "marca": vehiculo.marca,
                     "modelo": vehiculo.modelo, "anio": vehiculo.anio,
                     "motorizacion": vehiculo.motorizacion},
        "aplicaciones": [{"marca": a.marca, "modelo": a.modelo,
                          "anio_inicial": a.anio_inicial, "anio_final": a.anio_final,
                          "motorizacion": a.motorizacion} for a in refaccion.aplicaciones.all()],
    }


def lock_compatibilidad():
    if not connection.in_atomic_block:
        raise RuntimeError("Se requiere una transacción para validar compatibilidad.")
    verify_test_database()
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s,%s)", [74204, 1])


class CompatibilidadProtegidaMixin:
    """Se adquiere después del bloqueo de inventario, antes de leer/validar."""
    def _compatibilidad_protegida(self, operation, *args, **kwargs):
        with transaction.atomic():
            lock_compatibilidad()
            return operation(*args, **kwargs)

    def create(self, request, *args, **kwargs):
        return self._compatibilidad_protegida(super().create, request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        return self._compatibilidad_protegida(super().update, request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        return self._compatibilidad_protegida(super().destroy, request, *args, **kwargs)


def validar_asignacion(refaccion, vehiculo, confirmed, observation):
    result = evaluar(refaccion, vehiculo)
    if result["estado"] == "incompatible":
        raise ValidationError({"id_refaccion": "Incompatibilidad confirmada. " + result["motivo"]})
    if result["estado"] == "por_verificar" and (confirmed is not True or not observation.strip()):
        raise ValidationError({"confirmar_compatibilidad": "Compatibilidad por verificar: confirma explícitamente y escribe una observación para continuar."})
    return evidencia(refaccion, vehiculo, result)
