"""Citas: conservar el estado histórico; derivar el avance de la orden real."""
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.authentication import SessionAuthentication
from rest_framework.response import Response
from .models import Citas, Recepciones, EventosCita
from .serializers import CitaSerializer
from .recepcion_permissions import CanViewReception, verify_test_database


def avance(cita):
    recepcion = getattr(cita, 'recepcion', None)
    if recepcion:
        orden = recepcion.id_orden
        if any(e.tipo=='entregar' for e in orden.operaciones_ciclo.all()):
            return 'Concluida'
        return {'Pendiente':'Atendida','En proceso':'En proceso','Terminada':'Concluida sin entregar','Cancelada':'Cancelada'}[orden.estado]
    return 'Nueva' if cita.estado in ('Nueva','Programada') else cita.estado


class CitasViewSet(viewsets.ModelViewSet):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]
    serializer_class = CitaSerializer
    queryset = Citas.objects.select_related('id_vehiculo__id_cliente','recepcion__id_orden').prefetch_related('recepcion__id_orden__operaciones_ciclo').order_by('fecha','horario','id_cita')

    def get_queryset(self):
        verify_test_database()
        return super().get_queryset()

    def perform_create(self, serializer):
        verify_test_database()
        with transaction.atomic():
            cita = serializer.save(estado='Nueva')
            EventosCita.objects.create(cita=cita, tipo='crear', usuario=self.request.user, motivo=f'Agenda: {cita.fecha} {cita.horario}. Vehículo #{cita.id_vehiculo_id}. Motivo agendado: {cita.motivo}')

    def update(self, request, *args, **kwargs):
        with transaction.atomic():
            get_object_or_404(self.get_queryset().select_for_update(of=('self',)),pk=kwargs['pk'])
            return super().update(request,*args,**kwargs)

    def perform_update(self, serializer):
        cita = serializer.instance
        if getattr(cita,'recepcion',None) or cita.estado in ('Atendida','Cancelada'):
            raise ValidationError('La cita recibida, histórica atendida o cancelada se conserva como historial.')
        antes=f'{cita.fecha} {cita.horario}. Vehículo #{cita.id_vehiculo_id}. Motivo: {cita.motivo}'
        serializer.save()
        despues=f'{cita.fecha} {cita.horario}. Vehículo #{cita.id_vehiculo_id}. Motivo: {cita.motivo}'
        EventosCita.objects.create(cita=cita,tipo='editar',usuario=self.request.user,motivo=f'Antes: {antes} | Después: {despues}')

    def destroy(self, request, *args, **kwargs):
        raise ValidationError('Las citas conservan su historial. Usa Cancelar cita con un motivo.')

    @action(detail=True, methods=['post'])
    def cancelar(self, request, pk=None):
        verify_test_database()
        motivo = serializers.CharField(max_length=1000).run_validation(request.data.get('motivo'))
        with transaction.atomic():
            cita = get_object_or_404(Citas.objects.select_for_update(),pk=pk)
            if getattr(cita,'recepcion',None):
                raise ValidationError('La cita ya fue recibida. Revisa la orden; cancelar cita no cancela trabajos.')
            if cita.estado not in ('Nueva','Programada'):
                raise ValidationError('La cita no puede cancelarse de nuevo ni alterar su historial.')
            cita.estado='Cancelada'; cita.save(update_fields=['estado'])
            EventosCita.objects.create(cita=cita,tipo='cancelar',usuario=request.user,motivo=motivo)
        return Response(self.get_serializer(cita).data)

    @action(detail=True, methods=['get'], permission_classes=[IsAuthenticated,CanViewReception])
    def contexto(self, request, pk=None):
        cita=self.get_object()
        vehiculo=cita.id_vehiculo;cliente=vehiculo.id_cliente
        anteriores=Recepciones.objects.filter(id_orden__id_vehiculo=vehiculo)
        propia=getattr(cita,'recepcion',None)
        if propia: anteriores=anteriores.filter(fecha_ingreso__lt=propia.fecha_ingreso)
        anterior=anteriores.select_related('id_orden').order_by('-fecha_ingreso','-id_recepcion').first()
        eventos=[{'tipo':e.tipo,'fecha':e.fecha,'usuario':e.usuario_id,'motivo':e.motivo} for e in cita.eventos.order_by('fecha','id_evento')]
        por_vehiculo=self.get_queryset().filter(id_vehiculo=vehiculo)
        por_cliente=self.get_queryset().filter(id_vehiculo__id_cliente=cliente)
        def historial(q):return self.get_serializer(q.order_by('-fecha','-horario','-id_cita'),many=True).data
        return Response({'cita':self.get_serializer(cita).data,
            'vehiculo':{'id_vehiculo':vehiculo.pk,'placas':vehiculo.placas,'marca':vehiculo.marca,'modelo':vehiculo.modelo,'anio':vehiculo.anio,'numero_serie_motor':vehiculo.numero_serie_motor},
            'cliente':{'id_cliente':cliente.pk,'nombre':cliente.nombre,'apellidos':cliente.apellidos,'telefono':cliente.telefono,'correo':cliente.correo,'rfc':cliente.rfc},
            'recepcion_anterior': {'folio':anterior.folio,'fecha':anterior.fecha_ingreso,'motivo':anterior.id_orden.motivo} if anterior else None,
            'recepcion_actual': {'folio':propia.folio,'motivo':propia.id_orden.motivo,'fecha':propia.fecha_ingreso} if propia else None,
            'eventos':eventos,'historial_vehiculo':historial(por_vehiculo),'historial_cliente':historial(por_cliente)})
