"""API financiera: sesión/CSRF y permisos específicos, nunca CRUD de pagos."""
from decimal import Decimal
from django.conf import settings
from django.db import transaction
from rest_framework import serializers, viewsets
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from .models import Pagos, AnulacionesPago, Reembolsos
from .presupuestos import order_filter
from .cobro_service import (lock_order, operate, read_operation, read_payment, read_annulment, read_refund, summary)


def financial_permissions(user):
    enabled=getattr(settings,'RECEPCIONES_ENABLED',False) and user.is_authenticated
    view=bool(enabled and user.has_perm('taller.view_pagos'))
    return {'consultar':view,'cobrar':bool(view and user.has_perm('taller.add_pagos')),
            'anular':bool(view and user.has_perm('taller.anular_pagos')),
            'reembolsar':bool(view and user.has_perm('taller.reembolsar_pagos'))}


class FinancePermission(BasePermission):
    message='Tu cuenta necesita permisos financieros específicos para esta acción.'
    def has_permission(self,request,view):
        perms=financial_permissions(request.user)
        return perms[view.write_permission if view.action=='create' else 'consultar']


class StrictInput(serializers.Serializer):
    id_orden=serializers.IntegerField(min_value=1,max_value=2147483647)
    clave_operacion=serializers.UUIDField()
    def to_internal_value(self,data):
        if isinstance(data,dict) and set(data)-set(self.fields):
            raise serializers.ValidationError({'detail':'No se admiten campos adicionales; fecha y usuario se toman del servidor.'})
        return super().to_internal_value(data)
    def validate_clave_operacion(self,value):
        if value.version!=4:raise serializers.ValidationError('Usa una clave UUID v4.')
        return value


METHODS=['Efectivo','Tarjeta','Transferencia']
class PaymentInput(StrictInput):
    monto=serializers.DecimalField(max_digits=10,decimal_places=2,min_value=Decimal('0.01'))
    metodo=serializers.ChoiceField(choices=METHODS)
    referencia=serializers.CharField(max_length=200,required=False,allow_blank=True,default='')
    observacion=serializers.CharField(max_length=1000,required=False,allow_blank=True,default='')


class AnnulmentInput(StrictInput):
    id_pago=serializers.IntegerField(min_value=1,max_value=2147483647)
    motivo=serializers.CharField(max_length=1000,allow_blank=False)


class AllocationInput(serializers.Serializer):
    id_pago=serializers.IntegerField(min_value=1,max_value=2147483647)
    monto=serializers.DecimalField(max_digits=10,decimal_places=2,min_value=Decimal('0.01'))
    def to_internal_value(self,data):
        if isinstance(data,dict) and set(data)-set(self.fields):raise serializers.ValidationError({'detail':'Solo pago e importe.'})
        return super().to_internal_value(data)


class RefundInput(StrictInput):
    monto=serializers.DecimalField(max_digits=24,decimal_places=2,min_value=Decimal('0.01'))
    metodo=serializers.ChoiceField(choices=METHODS)
    referencia=serializers.CharField(max_length=200,required=False,allow_blank=True,default='')
    motivo=serializers.CharField(max_length=1000,allow_blank=False)
    aplicaciones=AllocationInput(many=True,allow_empty=False,max_length=200)
    def validate_aplicaciones(self,value):
        if len({a['id_pago'] for a in value})!=len(value):raise serializers.ValidationError('No repitas pagos dentro del reembolso.')
        return value


class FinancialOperationViewSet(viewsets.GenericViewSet):
    authentication_classes=[SessionAuthentication]
    permission_classes=[IsAuthenticated,FinancePermission]
    @transaction.atomic
    def create(self,request):
        serializer=self.get_serializer(data=request.data);serializer.is_valid(raise_exception=True)
        operation,repeated=operate(self.kind,serializer.validated_data,request.user)
        return Response({**read_operation(operation),'repetida':repeated},status=200 if repeated else 201)
    @transaction.atomic
    def list(self,request):
        order_id=order_filter(request)
        if order_id is None:raise serializers.ValidationError({'id_orden':'Selecciona una orden.'})
        order=lock_order(order_id)
        return Response([self.reader(obj) for obj in self.queryset.filter(id_orden=order).order_by(self.lookup_field)])
    @transaction.atomic
    def retrieve(self,request,pk=None):
        # Bloqueo compartido primero, antes de consultar el registro y su orden.
        from .ejecucion_service import lock_execution
        lock_execution()
        obj=self.get_object();lock_order(obj.id_orden_id)
        return Response(self.reader(obj))


class PagoViewSet(FinancialOperationViewSet):
    queryset=Pagos.objects.all()
    serializer_class=PaymentInput
    kind='cobro'
    write_permission='cobrar'
    lookup_field='pk'
    reader=staticmethod(read_payment)


class AnulacionPagoViewSet(FinancialOperationViewSet):
    queryset=AnulacionesPago.objects.all()
    serializer_class=AnnulmentInput
    kind='anulacion'
    write_permission='anular'
    reader=staticmethod(read_annulment)


class ReembolsoViewSet(FinancialOperationViewSet):
    queryset=Reembolsos.objects.all()
    serializer_class=RefundInput
    kind='reembolso'
    write_permission='reembolsar'
    reader=staticmethod(read_refund)


class CobrosViewSet(viewsets.GenericViewSet):
    authentication_classes=[SessionAuthentication]
    permission_classes=[IsAuthenticated,FinancePermission]
    @transaction.atomic
    def list(self,request):
        order_id=order_filter(request)
        if order_id is None:raise serializers.ValidationError({'id_orden':'Selecciona una orden.'})
        order=lock_order(order_id)
        return Response({'id_orden':order.pk,'estado_orden':order.estado,'usuario_actual':request.user.pk,
            'permisos':financial_permissions(request.user),'resumen':summary(order),
            'pagos':[read_payment(p) for p in Pagos.objects.filter(id_orden=order).order_by('id_pago')],
            'anulaciones':[read_annulment(a) for a in AnulacionesPago.objects.filter(id_orden=order).order_by('id_anulacion')],
            'reembolsos':[read_refund(r) for r in Reembolsos.objects.filter(id_orden=order).order_by('id_reembolso')]})
