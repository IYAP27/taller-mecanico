from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404
from rest_framework import serializers, viewsets
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
from .models import EjecucionesOrden, Ordenestrabajo, Presupuestos
from .presupuestos import order_filter
from .presupuesto_service import availability
from .compatibilidad import evaluar
from .recepcion_permissions import CanViewReception, CanAddReception
from .ejecucion_service import lock_execution, execute, read_execution
from .ajuste_service import adjustment_totals, read_adjustment
from .models import AjustesEjecucion


class ExecutionInputSerializer(serializers.Serializer):
    id_orden = serializers.IntegerField(min_value=1,max_value=2147483647)
    id_partida = serializers.IntegerField(min_value=1,max_value=2147483647)
    cantidad = serializers.IntegerField(min_value=1,max_value=2147483647)
    clave_operacion = serializers.UUIDField()
    confirmar_compatibilidad = serializers.BooleanField(required=False,default=False)
    observacion_compatibilidad = serializers.CharField(max_length=1000,required=False,allow_blank=True,default='')

    def validate_clave_operacion(self, value):
        if value.version != 4:
            raise ValidationError('Usa una clave UUID v4 para esta operación.')
        return value

    def to_internal_value(self, data):
        if isinstance(data,dict) and set(data)-set(self.fields):
            raise ValidationError({'detail':'Solo se admiten partida, cantidad, clave y confirmación; precio y descripción provienen de lo autorizado.'})
        return super().to_internal_value(data)


def execution_snapshot(order_id, user):
    order=get_object_or_404(Ordenestrabajo,pk=order_id)
    groups=[]
    for budget in Presupuestos.objects.filter(id_orden=order).order_by('-version'):
        lines=[]
        for line in budget.partidas.select_related('refaccion').all():
            done=line.ejecuciones.aggregate(n=Sum('cantidad'))['n'] or 0
            reverted=AjustesEjecucion.objects.filter(ejecucion__partida=line).aggregate(n=Sum('cantidad'))['n'] or 0
            authorized=hasattr(budget,'decision') and budget.decision.decision=='Autorizado'
            current=budget.estado=='Autorizado' and authorized
            remaining=line.cantidad-done if authorized else None
            lines.append({'id_partida':line.pk,'tipo':line.tipo,'codigo':line.codigo,'descripcion':line.descripcion,
                'cantidad_autorizada':line.cantidad if authorized else None,
                'cantidad_cotizada':line.cantidad,'ejecutada':done,'revertida':reverted,'ejecutada_neta':done-reverted,'pendiente':remaining,
                'precio_unitario':format(line.precio_unitario,'.2f'),
                'ejecutable':current and order.estado in ['Pendiente','En proceso'] and order.id_mecanico_id is not None and remaining>0,
                'compatibilidad_actual':evaluar(line.refaccion,order.id_vehiculo) if line.refaccion_id else None,
                'disponible_actual':availability([line.refaccion_id])[line.refaccion_id] if line.refaccion_id else None})
        groups.append({'id_presupuesto':budget.pk,'version':budget.version,'estado':budget.estado,
                       'autorizada':hasattr(budget,'decision') and budget.decision.decision=='Autorizado', 'partidas':lines})
    return {'id_orden':order.pk,'estado_orden':order.estado,'mecanico_asignado':order.id_mecanico_id is not None,'usuario_actual':user.pk,'versiones':groups,
        'ejecuciones':[{**read_execution(e),**adjustment_totals(e),
            'ajustes':[read_adjustment(a) for a in e.ajustes.all()]} for e in EjecucionesOrden.objects.filter(id_orden=order)
                       .select_related('partida__presupuesto','cargo_servicio','cargo_refaccion')],
        'nota':'Los ajustes no reabren cantidades autorizadas. Los pendientes de versiones sustituidas no se transfieren; las partidas de una nueva versión son alcance adicional explícito.'}


class EjecucionViewSet(viewsets.GenericViewSet):
    queryset=EjecucionesOrden.objects.all()
    serializer_class=ExecutionInputSerializer
    authentication_classes=[SessionAuthentication]

    def get_permissions(self):
        return [IsAuthenticated(), CanAddReception() if self.action=='create' else CanViewReception()]

    @transaction.atomic
    def create(self,request):
        lock_execution()
        serializer=self.get_serializer(data=request.data);serializer.is_valid(raise_exception=True)
        execution,repeated=execute(serializer.validated_data,request.user)
        return Response({'ejecucion':read_execution(execution),'repetida':repeated},status=200 if repeated else 201)

    @transaction.atomic
    def list(self,request):
        lock_execution()
        order_id=order_filter(request)
        if order_id is None:
            raise ValidationError({'id_orden':'Selecciona una orden para consultar su ejecución.'})
        return Response(execution_snapshot(order_id,request.user))

    @transaction.atomic
    def retrieve(self,request,pk=None):
        lock_execution()
        return Response(read_execution(self.get_object()))
