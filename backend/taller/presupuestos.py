"""API de diagnóstico, presupuestos versionados y decisiones manuales."""
from django.db import transaction
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import Diagnosticos, Presupuestos
from .serializers import DiagnosticoSerializer
from .recepcion_permissions import CanViewReception, CanAddReception, verify_test_database
from .presupuesto_service import (lock_budgets, create_draft, save_draft, issue, decide,
                                 availability, BudgetConflict)


def order_filter(request):
    value = request.query_params.get('id_orden')
    if value is None:
        return None
    try:
        result = int(value)
        if not 1 <= result <= 2147483647:
            raise ValueError
        return result
    except (ValueError, TypeError):
        raise ValidationError({'id_orden': 'Indica una orden válida.'})


class DiagnosticoViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin,
                        mixins.CreateModelMixin, viewsets.GenericViewSet):
    serializer_class = DiagnosticoSerializer
    queryset = Diagnosticos.objects.all().order_by('-id_diagnostico')
    authentication_classes = [SessionAuthentication]

    def get_permissions(self):
        return [IsAuthenticated(), CanAddReception() if self.action == 'create' else CanViewReception()]

    def get_queryset(self):
        verify_test_database()
        qs = super().get_queryset()
        order_id = order_filter(self.request)
        return qs.filter(id_orden_id=order_id) if order_id is not None else qs

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        lock_budgets()
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        now = timezone.now()
        from zoneinfo import ZoneInfo
        serializer.save(fecha=now.astimezone(ZoneInfo('America/Mexico_City')).date(), registrado_en=now, usuario=self.request.user)


class LineInputSerializer(serializers.Serializer):
    tipo = serializers.ChoiceField(choices=['servicio','refaccion'])
    id_servicio = serializers.IntegerField(min_value=1, max_value=2147483647, required=False, allow_null=True)
    id_refaccion = serializers.IntegerField(min_value=1, max_value=2147483647, required=False, allow_null=True)
    cantidad = serializers.IntegerField(min_value=1, max_value=2147483647)
    precio_unitario = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, required=False)
    descripcion = serializers.CharField(max_length=1000, required=False, allow_blank=False)
    confirmar_compatibilidad = serializers.BooleanField(required=False, default=False)
    observacion_compatibilidad = serializers.CharField(max_length=1000, required=False, allow_blank=True, default='')

    def validate(self, attrs):
        service = attrs.get('id_servicio'); part = attrs.get('id_refaccion')
        if not ((attrs['tipo']=='servicio' and service and part is None)
                or (attrs['tipo']=='refaccion' and part and service is None)):
            raise ValidationError('Selecciona únicamente el catálogo que corresponde al tipo de partida.')
        return attrs


class DraftCreateSerializer(serializers.Serializer):
    id_orden = serializers.IntegerField(min_value=1, max_value=2147483647)
    partidas = LineInputSerializer(many=True, required=False, max_length=200)
    confirmar_alcance_adicional = serializers.BooleanField(required=False,default=False)


class DraftUpdateSerializer(serializers.Serializer):
    revision = serializers.IntegerField(min_value=1)
    partidas = LineInputSerializer(many=True, max_length=200)
    confirmar_alcance_adicional = serializers.BooleanField(required=False,default=False)


class RevisionSerializer(serializers.Serializer):
    revision = serializers.IntegerField(min_value=1)


class DecisionSerializer(RevisionSerializer):
    decision = serializers.ChoiceField(choices=['Autorizado','Rechazado'])
    persona = serializers.CharField(max_length=150, allow_blank=False)
    medio = serializers.ChoiceField(choices=['telefono','whatsapp','presencial'])
    observacion = serializers.CharField(max_length=1000, required=False, allow_blank=True, default='')


def read_budget(budget):
    lines = list(budget.partidas.all())
    stock = availability([line.refaccion_id for line in lines if line.refaccion_id])
    decision = getattr(budget, 'decision', None)
    return {
        'id_presupuesto':budget.pk, 'id_orden':budget.id_orden_id, 'version':budget.version,
        'revision':budget.revision, 'estado':budget.estado, 'total':format(budget.total,'.2f'),
        'creado_en':budget.creado_en, 'creado_por':budget.creado_por_id,
        'emitido_en':budget.emitido_en, 'emitido_por':budget.emitido_por_id,
        'origen':budget.origen_id, 'contexto':budget.contexto,
        'hay_ejecuciones':budget.id_orden.ejecuciones.exists(),
        'partidas':[{'id_partida':line.pk,'tipo':line.tipo,'id_servicio':line.servicio_id,
            'id_refaccion':line.refaccion_id,'codigo':line.codigo,'descripcion':line.descripcion,
            'cantidad':line.cantidad,'precio_unitario':format(line.precio_unitario,'.2f'),
            'subtotal':format(line.subtotal,'.2f'),'compatibilidad':line.compatibilidad,
            'disponible_actual':stock.get(line.refaccion_id) if line.refaccion_id else None} for line in lines],
        'decision': {'decision':decision.decision,'persona':decision.persona,'medio':decision.medio,
            'observacion':decision.observacion,'fecha':decision.fecha,
            'usuario_comunica':decision.usuario_comunica_id} if decision else None,
        'historial':[{'id_evento':e.pk,'tipo':e.tipo,'estado_anterior':e.estado_anterior,
            'estado_nuevo':e.estado_nuevo,'fecha':e.fecha,'usuario':e.usuario_id,'detalle':e.detalle}
            for e in budget.historial.all()],
    }


class PresupuestoViewSet(viewsets.GenericViewSet):
    queryset = Presupuestos.objects.all().order_by('-version','-id_presupuesto')
    serializer_class = DraftCreateSerializer
    authentication_classes = [SessionAuthentication]

    def get_permissions(self):
        return [IsAuthenticated(), CanViewReception() if self.action in ['list','retrieve'] else CanAddReception()]

    def get_queryset(self):
        verify_test_database()
        qs = super().get_queryset()
        order_id = order_filter(self.request)
        return qs.filter(id_orden_id=order_id) if order_id is not None else qs

    @transaction.atomic
    def list(self, request):
        lock_budgets()
        return Response([read_budget(b) for b in self.get_queryset()])

    @transaction.atomic
    def retrieve(self, request, pk=None):
        lock_budgets()
        return Response(read_budget(self.get_object()))

    @transaction.atomic
    def create(self, request):
        lock_budgets()
        serializer = DraftCreateSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        return Response(read_budget(create_draft(values['id_orden'], request.user, values.get('partidas', []), confirmar_alcance_adicional=values['confirmar_alcance_adicional'])),status=201)

    @transaction.atomic
    def update(self, request, pk=None):
        lock_budgets()
        # PATCH también exige una lista completa y revisión; no admite partidas parciales ambiguas.
        serializer = DraftUpdateSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        return Response(read_budget(save_draft(self.get_object(),request.user,values['revision'],values['partidas'], values['confirmar_alcance_adicional'])))

    def partial_update(self, request, pk=None):
        return self.update(request, pk)

    @action(detail=True, methods=['post'], url_path='emitir')
    @transaction.atomic
    def emitir(self, request, pk=None):
        lock_budgets()
        serializer=RevisionSerializer(data=request.data);serializer.is_valid(raise_exception=True)
        return Response(read_budget(issue(self.get_object(),request.user,serializer.validated_data['revision'])))

    @action(detail=True, methods=['post'], url_path='nueva-version')
    @transaction.atomic
    def nueva_version(self, request, pk=None):
        lock_budgets()
        source = self.get_object()
        if source.estado == 'Borrador':
            raise BudgetConflict('Continúa editando el borrador antes de generar otra versión.')
        return Response(read_budget(create_draft(source.id_orden_id,request.user,source=source)),status=201)

    @action(detail=True, methods=['post'], url_path='decision')
    @transaction.atomic
    def decision(self, request, pk=None):
        lock_budgets()
        serializer=DecisionSerializer(data=request.data);serializer.is_valid(raise_exception=True)
        return Response(read_budget(decide(self.get_object(),request.user,serializer.validated_data)))
