from django.conf import settings
from django.db import connection
from dotenv import dotenv_values
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission


def verify_test_database():
    # Se conserva el nombre para no alterar los servicios locales ya verificados.
    if getattr(settings, 'TALLER_ENVIRONMENT', None) == 'demo':
        from .demo_environment import verify_demo_database
        verify_demo_database()
        return
    expected = dotenv_values(settings.BASE_DIR / ".env.pruebas").get("DB_TEST_NAME")
    if (not getattr(settings, "RECEPCIONES_ENABLED", False)
        or not expected or not expected.startswith("taller_pruebas_")
        or connection.settings_dict["NAME"] != expected
        or expected == getattr(settings, "RECEPCIONES_ORIGINAL_DATABASE", None)):
        raise PermissionDenied("La recepción solo está habilitada en la copia de pruebas configurada.")
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_database()")
        if cursor.fetchone()[0] != expected:
            raise PermissionDenied("La conexión no corresponde a la copia de pruebas.")


class CanViewReception(BasePermission):
    message = "Tu cuenta no tiene permiso para consultar recepciones y fotografías."

    def has_permission(self, request, view):
        return (getattr(settings, "RECEPCIONES_ENABLED", False)
                and request.user.is_authenticated
                and request.user.has_perm("taller.view_recepciones"))


class CanAddReception(CanViewReception):
    message = "Tu cuenta necesita permisos para registrar y consultar recepciones."

    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.has_perm("taller.add_recepciones")
