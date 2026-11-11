"""Acciones explícitas de ciclo, sin edición ni borrado del historial."""
from django.db import transaction
from rest_framework import serializers, viewsets
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import OperacionesOrden
from .recepcion_permissions import CanViewReception,CanAddReception
from .presupuestos import order_filter
from .ciclo_service import lock_cycle,snapshot,operate,read_event


class PendingInput(serializers.Serializer):
    id_partida=serializers.IntegerField(min_value=1,max_value=2147483647)
    cantidad=serializers.IntegerField(min_value=1,max_value=2147483647)
    motivo=serializers.CharField(max_length=1000,allow_blank=False)
    def to_internal_value(self,data):
        if isinstance(data,dict) and set(data)-set(self.fields):raise serializers.ValidationError({'detail':'Solo partida, cantidad y motivo.'})
        return super().to_internal_value(data)


class CycleInput(serializers.Serializer):
    id_orden=serializers.IntegerField(min_value=1,max_value=2147483647)
    clave_operacion=serializers.UUIDField()
    tipo=serializers.ChoiceField(choices=['terminar','cancelar','entregar'])
    observacion=serializers.CharField(max_length=1000,allow_blank=True,required=False,default='')
    motivo=serializers.CharField(max_length=1000,allow_blank=True,required=False,default='')
    recibe_nombre=serializers.CharField(max_length=150,allow_blank=True,required=False,default='')
    confirmar_pendientes=serializers.BooleanField(required=False,default=False)
    pendientes_sin_ejecutar=PendingInput(many=True,required=False,default=list)
    def to_internal_value(self,data):
        if isinstance(data,dict) and set(data)-set(self.fields):raise serializers.ValidationError({'detail':'Fecha, usuario, estado y salida los determina el servidor.'})
        return super().to_internal_value(data)
    def validate_clave_operacion(self,value):
        if value.version!=4:raise serializers.ValidationError('Usa una clave UUID v4.')
        return value
    def validate(self,attrs):
        kind=attrs['tipo'];pending=attrs['pendientes_sin_ejecutar']
        if len({p['id_partida'] for p in pending})!=len(pending):raise serializers.ValidationError('No repitas partidas pendientes.')
        if kind=='cancelar' and not attrs['motivo']:raise serializers.ValidationError({'motivo':'Indica el motivo obligatorio de cancelación.'})
        if kind=='entregar' and not attrs['recibe_nombre']:raise serializers.ValidationError({'recibe_nombre':'Indica el nombre de quien recibe el vehículo.'})
        if kind!='cancelar' and attrs['motivo'] or kind!='entregar' and attrs['recibe_nombre']:
            raise serializers.ValidationError('Los campos no corresponden a esta operación.')
        if kind!='terminar' and (pending or attrs['confirmar_pendientes']):raise serializers.ValidationError('Solo terminar reparación admite revisión de partidas pendientes.')
        return attrs


class CicloOrdenViewSet(viewsets.GenericViewSet):
    queryset=OperacionesOrden.objects.all()
    serializer_class=CycleInput
    authentication_classes=[SessionAuthentication]
    def get_permissions(self):return [IsAuthenticated(),CanAddReception() if self.action=='create' else CanViewReception()]
    @transaction.atomic
    def create(self,request):
        serializer=self.get_serializer(data=request.data);serializer.is_valid(raise_exception=True)
        event,repeated=operate(serializer.validated_data,request.user)
        return Response({'operacion':read_event(event),'repetida':repeated},status=200 if repeated else 201)
    @transaction.atomic
    def list(self,request):
        order_id=order_filter(request)
        if order_id is None:raise serializers.ValidationError({'id_orden':'Selecciona una orden.'})
        return Response(snapshot(lock_cycle(order_id),request.user))
    @transaction.atomic
    def retrieve(self,request,pk=None):
        from .ejecucion_service import lock_execution
        lock_execution()
        event=self.get_object();lock_cycle(event.id_orden_id)
        return Response(read_event(event))
