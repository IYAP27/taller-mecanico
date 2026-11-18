from django.conf import settings
from rest_framework.permissions import BasePermission


def verify_test_database():
    """Nombre conservado por compatibilidad; verifica la identidad vigente en PostgreSQL."""
    from .demo_environment import verify_demo_database
    verify_demo_database()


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
