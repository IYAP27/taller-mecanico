"""Búsqueda de identificadores visibles, respetando las consultas de cada recurso."""
import re

from django.db.models import Case, CharField, Func, IntegerField, Q, Value, When
from django.db.models.functions import Upper
from rest_framework import serializers
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .recepcion_permissions import verify_test_database
from .recepciones import ReceptionViewSet
from .views import OrdenTrabajoViewSet, VehiculoViewSet


class SearchInput(serializers.Serializer):
    q = serializers.CharField(max_length=64, allow_blank=True, default="")


def consultable(view_class, request, action):
    # Comparte permisos y filtros con la API de destino, sin conceder nuevos accesos.
    view = view_class(request=request, args=(), kwargs={}, action=action)
    if not all(permission.has_permission(request, view) for permission in view.get_permissions()):
        return None
    return view.filter_queryset(view.get_queryset())


def normalized_plate(field):
    return Upper(Func(field, Value(r"[[:space:]-]+"), Value(""), Value("g"),
                      function="REGEXP_REPLACE", output_field=CharField()))


def vehicle_data(vehicle):
    return {"id_vehiculo": vehicle.pk, "placas": vehicle.placas,
            "vehiculo": " ".join(str(v) for v in [vehicle.marca, vehicle.modelo, vehicle.anio] if v)}


class BusquedaGlobal(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        verify_test_database()
        data = SearchInput(data=request.query_params)
        data.is_valid(raise_exception=True)
        query = data.validated_data["q"].strip()
        plate = re.sub(r"[\s-]+", "", query).upper()
        if not plate:
            return Response({"resultados": []}, headers={"Cache-Control": "no-store"})
        number = re.fullmatch(r"(?:orden\s*)?#?\s*([0-9]{1,10})", query, re.IGNORECASE)
        order_id = int(number[1]) if number and int(number[1]) <= 2147483647 else None
        vehicles = consultable(VehiculoViewSet, request, "list")
        orders = consultable(OrdenTrabajoViewSet, request, "list")
        receptions = consultable(ReceptionViewSet, request, "retrieve")
        results = []
        if vehicles is not None:
            matches = vehicles.annotate(placa_busqueda=normalized_plate("placas"))
            matches = matches.filter(placa_busqueda__contains=plate).annotate(
                prioridad=Case(When(placa_busqueda=plate, then=Value(0)), default=Value(2), output_field=IntegerField())
            ).order_by("prioridad", "id_vehiculo")[:8]
            for vehicle in matches:
                results.append((vehicle.prioridad, 1, vehicle.pk, {
                    "tipo": "vehiculo", "id": vehicle.pk, **vehicle_data(vehicle),
                    "folio": None, "folio_recepcion": None, "estado": None,
                }))
        if orders is not None:
            matches = orders.select_related(None).select_related("id_vehiculo").annotate(
                placa_busqueda=normalized_plate("id_vehiculo__placas"))
            condition = Q(placa_busqueda__contains=plate)
            exact = Q(placa_busqueda=plate)
            if order_id is not None:
                condition |= Q(pk=order_id)
                exact |= Q(pk=order_id)
            if receptions is not None:
                condition |= Q(pk__in=receptions.filter(folio__icontains=query).values("id_orden"))
                exact |= Q(pk__in=receptions.filter(folio__iexact=query).values("id_orden"))
            matches = list(matches.filter(condition).annotate(
                prioridad=Case(When(exact, then=Value(0)), default=Value(2), output_field=IntegerField())
            ).order_by("prioridad", "-id_orden")[:8])
            folios = dict(receptions.filter(id_orden__in=[o.pk for o in matches]).values_list("id_orden", "folio")) if receptions is not None else {}
            for order in matches:
                results.append((order.prioridad, 0, -order.pk, {
                    "tipo": "orden", "id": order.pk, **vehicle_data(order.id_vehiculo),
                    "folio": f"Orden #{order.pk}", "folio_recepcion": folios.get(order.pk), "estado": order.estado,
                }))
        results.sort(key=lambda row: row[:3])
        response = Response({"resultados": [row[3] for row in results[:8]]})
        response["Cache-Control"] = "no-store"
        return response
