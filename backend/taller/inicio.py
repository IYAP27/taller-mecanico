"""Conteos de Inicio, calculados con los mismos criterios que sus listados."""
from django.db import transaction
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .buscador import consultable
from .views import OrdenTrabajoViewSet
from .orden_filters import filter_orders
from .recepcion_permissions import CanViewReception, CanAddReception, verify_test_database


class InicioView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def get(self, request):
        verify_test_database()
        queryset = consultable(OrdenTrabajoViewSet, request, 'list')
        view_orders = queryset is not None
        view_delivery = view_orders and CanViewReception().has_permission(request, self)
        # Calcular entrega primero adquiere los bloqueos compartidos antes de leer los conteos.
        ready = filter_orders(queryset, 'listos_entrega', request).count() if view_delivery else None
        ongoing = filter_orders(queryset, 'en_curso', request).count() if view_orders else None
        return Response({
            'recibir_vehiculo': {'permitido': CanAddReception().has_permission(request, self)},
            'en_curso': {'permitido': view_orders, 'cantidad': ongoing,
                         'motivo': '' if view_orders else 'Tu cuenta no puede consultar órdenes.'},
            'listos_entrega': {'permitido': view_delivery, 'cantidad': ready,
                               'motivo': '' if view_delivery else 'Necesitas permiso de consulta de recepción.'},
        }, headers={'Cache-Control': 'no-store'})
