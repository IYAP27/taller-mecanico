from django.db import transaction
from rest_framework import serializers, viewsets
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import AjustesEjecucion
from .recepcion_permissions import CanAddReception, CanViewReception
from .ejecucion_service import lock_execution
from .presupuestos import order_filter
from .ajuste_service import adjust, read_adjustment


class AdjustmentInputSerializer(serializers.Serializer):
    id_orden=serializers.IntegerField(min_value=1,max_value=2147483647)
    id_ejecucion=serializers.IntegerField(min_value=1,max_value=2147483647)
    clave_operacion=serializers.UUIDField()
    tipo=serializers.ChoiceField(choices=['correccion_servicio','correccion_pieza','devolucion_fisica'])
    cantidad=serializers.IntegerField(min_value=1,max_value=2147483647)
    motivo=serializers.CharField(max_length=1000,allow_blank=False)
    condicion=serializers.ChoiceField(choices=['','apta','danada','no_reutilizable'],required=False,default='')
    confirmar_no_utilizada=serializers.BooleanField(required=False,default=False)

    def to_internal_value(self,data):
        if isinstance(data,dict) and set(data)-set(self.fields):
            raise serializers.ValidationError({'detail':'Los importes, usuario, fecha y movimientos se determinan en el servidor.'})
        return super().to_internal_value(data)

    def validate_clave_operacion(self,value):
        if value.version!=4:raise serializers.ValidationError('Usa una clave UUID v4 para el ajuste.')
        return value

    def validate(self,attrs):
        if attrs['tipo']=='devolucion_fisica':
            if not attrs['condicion'] or attrs['confirmar_no_utilizada']:
                raise serializers.ValidationError('La devolución física exige condición y no es una corrección de pieza no utilizada.')
        elif attrs['condicion']:
            raise serializers.ValidationError('Las correcciones no admiten condición de devolución física.')
        if attrs['tipo']=='correccion_pieza' and attrs['confirmar_no_utilizada'] is not True:
            raise serializers.ValidationError({'confirmar_no_utilizada':'Confirma que las piezas no se utilizaron y siguen físicamente disponibles.'})
        if attrs['tipo']=='correccion_servicio' and attrs['confirmar_no_utilizada']:
            raise serializers.ValidationError('La confirmación de pieza no corresponde a un servicio.')
        return attrs


class AjusteEjecucionViewSet(viewsets.GenericViewSet):
    queryset=AjustesEjecucion.objects.all()
    serializer_class=AdjustmentInputSerializer
    authentication_classes=[SessionAuthentication]

    def get_permissions(self):
        return [IsAuthenticated(),CanAddReception() if self.action=='create' else CanViewReception()]

    @transaction.atomic
    def create(self,request):
        lock_execution()
        serializer=self.get_serializer(data=request.data);serializer.is_valid(raise_exception=True)
        adjustment,repeated=adjust(serializer.validated_data,request.user)
        return Response({'ajuste':read_adjustment(adjustment),'repetida':repeated},status=200 if repeated else 201)

    @transaction.atomic
    def list(self,request):
        lock_execution()
        order_id=order_filter(request)
        if order_id is None:raise serializers.ValidationError({'id_orden':'Selecciona una orden.'})
        return Response([read_adjustment(a) for a in self.queryset.filter(id_orden_id=order_id).order_by('id_ajuste')])

    @transaction.atomic
    def retrieve(self,request,pk=None):
        lock_execution()
        return Response(read_adjustment(self.get_object()))
