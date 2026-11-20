import hashlib
import json
import logging
from pathlib import PurePosixPath
import uuid
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import storages
from django.core.exceptions import TooManyFilesSent
from django.db import connection, transaction
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status, viewsets, mixins
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Recepciones, FotosRecepcion, Vehiculos, Ordenestrabajo, AreasTaller, Citas, EventosCita, Clientes
from .ubicacion_service import register_movement
from .recepcion_files import prepare_photo, create_journal, clear_journal, compensate
from .recepcion_permissions import CanAddReception, CanViewReception, verify_test_database
from .recepcion_storage import validate_key
from .recepcion_uploads import MAX_PHOTOS

logger = logging.getLogger(__name__)


class ReceptionCreateSerializer(serializers.Serializer):
    id_cliente = serializers.PrimaryKeyRelatedField(queryset=Clientes.objects.all(), required=False)

    def validate(self, attrs):
        cliente = attrs.pop('id_cliente', None)
        if cliente and attrs['id_vehiculo'].id_cliente_id != cliente.pk:
            raise serializers.ValidationError({'id_cliente': 'El vehículo no pertenece al cliente seleccionado.'})
        return attrs

    id_cita = serializers.PrimaryKeyRelatedField(queryset=Citas.objects.all(), required=False, allow_null=True)
    clave_operacion = serializers.UUIDField(required=False)
    id_vehiculo = serializers.PrimaryKeyRelatedField(queryset=Vehiculos.objects.all())
    id_area = serializers.PrimaryKeyRelatedField(queryset=AreasTaller.objects.all(), required=False, allow_null=True)
    entregado_por = serializers.CharField(max_length=150)
    motivo = serializers.CharField(max_length=200)
    kilometraje = serializers.IntegerField(min_value=0, max_value=2147483647)
    combustible = serializers.ChoiceField(choices=Recepciones._meta.get_field("combustible").choices)
    danos_visibles = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")
    observaciones = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")
    pertenencias = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")


class ReceptionPhotoSerializer(serializers.ModelSerializer):
    contenido_url = serializers.SerializerMethodField()

    def get_contenido_url(self, obj):
        return f"/api/recepciones/{obj.id_recepcion_id}/fotos/{obj.pk}/contenido/"

    class Meta:
        model = FotosRecepcion
        fields = ["id_foto","descripcion","tipo","bytes","ancho","alto","contenido_url"]


class ReceptionReadSerializer(serializers.ModelSerializer):
    id_vehiculo = serializers.IntegerField(source="id_orden.id_vehiculo_id")
    vehiculo_placas = serializers.CharField(source="id_orden.id_vehiculo.placas")
    cliente_nombre = serializers.CharField(source="id_orden.id_vehiculo.id_cliente.nombre")
    motivo = serializers.CharField(source="id_orden.motivo")
    usuario_nombre = serializers.CharField(source="usuario_recibe.username")
    fotos = ReceptionPhotoSerializer(many=True, read_only=True)
    cita_folio = serializers.CharField(source="cita.folio",read_only=True,allow_null=True)

    class Meta:
        model = Recepciones
        fields = ["id_recepcion","folio","cita", "cita_folio", "id_orden","id_vehiculo","vehiculo_placas",
                  "cliente_nombre","fecha_ingreso","usuario_recibe","usuario_nombre",
                  "entregado_por","motivo","kilometraje","combustible","danos_visibles",
                  "observaciones","pertenencias","fotos"]


class ReceptionSaveError(APIException):
    status_code = 503
    default_detail = "No se pudo confirmar la recepción completa. Consulta las órdenes antes de reintentar o informa al administrador."


class ReceptionViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    authentication_classes = [SessionAuthentication]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    serializer_class = ReceptionReadSerializer
    queryset = Recepciones.objects.select_related(
        "id_orden__id_vehiculo__id_cliente", "usuario_recibe"
    ).prefetch_related("fotos")

    def get_queryset(self):
        verify_test_database()
        return super().get_queryset()

    def get_permissions(self):
        return [IsAuthenticated(), CanAddReception() if self.action == "create" else CanViewReception()]

    def create(self, request):
        verify_test_database()
        try:
            data = request.data
            files = request.FILES.getlist("fotos")
        except TooManyFilesSent:
            raise ValidationError({"fotos":"Selecciona como máximo 10 fotografías."}) from None
        error = getattr(request._request, "recepcion_upload_error", None)
        if error:
            raise ValidationError({"fotos":error})
        if any(name != "fotos" for name in request.FILES):
            raise ValidationError({"fotos":"Usa el campo fotos para adjuntar imágenes."})
        if len(files) > MAX_PHOTOS:
            raise ValidationError({"fotos":"Selecciona como máximo 10 fotografías."})
        serializer = ReceptionCreateSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        descriptions = data.get("fotos_descripciones")
        if isinstance(descriptions, str):
            try:
                descriptions = json.loads(descriptions)
            except (ValueError, TypeError):
                raise ValidationError({"fotos":"Las descripciones deben ser una lista válida."}) from None
        if descriptions is None:
            descriptions = [""] * len(files)
        if (not isinstance(descriptions, list) or len(descriptions) != len(files)
            or any(not isinstance(value, str) or len(value) > 300 for value in descriptions)):
            raise ValidationError({"fotos":"Debe haber una descripción opcional de hasta 300 caracteres por fotografía."})
        prepared = [prepare_photo(file, desc.strip()) for file, desc in zip(files, descriptions)]
        values = dict(serializer.validated_data)
        appointment = values.pop('id_cita', None)
        operation_key = values.pop('clave_operacion', None)
        if appointment and not operation_key:
            raise ValidationError({'clave_operacion':'La recepción desde cita requiere una clave de operación.'})
        fingerprint = hashlib.sha256(json.dumps({
            'datos': {k: str(v) for k,v in values.items()},
            'fotos': [(hashlib.sha256(p['data']).hexdigest(),p['descripcion']) for p in prepared],
        },sort_keys=True).encode()).hexdigest()
        vehicle = values.pop("id_vehiculo")
        reason = values.pop("motivo")
        area = values.pop("id_area", None)
        now = timezone.now()
        operation = uuid.uuid4().hex
        token = int.from_bytes(hashlib.sha256(operation.encode()).digest()[:4], "big") & 0x7fffffff
        journal = None
        try:
            with transaction.atomic():
                verify_test_database()
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_advisory_xact_lock(%s,%s)", [74202, token])
                if appointment:
                    appointment = Citas.objects.select_for_update().get(pk=appointment.pk)
                    existing = Recepciones.objects.filter(cita=appointment).first()
                    if existing:
                        if existing.cita_operacion == operation_key and existing.cita_huella == fingerprint and existing.usuario_recibe_id == request.user.pk:
                            return Response(ReceptionReadSerializer(existing).data, status=201)
                        raise ValidationError('La cita ya tiene una recepción. Consulta su orden; no se registró otra.')
                    if appointment.id_vehiculo_id != vehicle.pk:
                        raise ValidationError('El vehículo no coincide con la cita.')
                    if appointment.estado not in ('Nueva','Programada'):
                        raise ValidationError('La cita cancelada o atendida histórica no puede recibirse.')
                order = Ordenestrabajo.objects.create(
                    id_vehiculo=vehicle, id_mecanico=None,
                    fecha=timezone.localtime(now, ZoneInfo(settings.RECEPCIONES_TIME_ZONE)).date(),
                    motivo=reason, estado="Pendiente",
                )
                reception = Recepciones.objects.create(
                    id_orden=order, folio=f"REC-{order.pk:08d}", fecha_ingreso=now,
                    usuario_recibe=request.user, cita=appointment,
                    cita_operacion=operation_key if appointment else None,
                    cita_huella=fingerprint if appointment else None, **values,
                )
                if appointment:
                    EventosCita.objects.create(cita=appointment,tipo='recibir',usuario=request.user,motivo='Recepción y orden vinculadas explícitamente.')
                register_movement(order.pk,request.user,"ingreso",area.pk if area else None,
                                  observation="Ingreso por recepción.",moment=now)
                storage = storages["recepciones"]
                keys = [f"recepciones/{reception.pk}/{uuid.uuid4().hex}.{photo['extension']}" for photo in prepared]
                if len(set(keys)) != len(keys) or any(storage.exists(key) for key in keys):
                    raise FileExistsError("No se pueden sobrescribir fotografías.")
                if keys:
                    journal = create_journal(operation, token, keys)
                for key, photo in zip(keys, prepared):
                    actual = storage.save(key, ContentFile(photo["data"]))
                    if actual != key:
                        raise OSError("El backend de almacenamiento debe conservar la clave generada.")
                    FotosRecepcion.objects.create(
                        id_recepcion=reception, clave=key, descripcion=photo["descripcion"],
                        tipo=photo["tipo"], bytes=len(photo["data"]), ancho=photo["ancho"], alto=photo["alto"],
                    )
                result = ReceptionReadSerializer(reception).data
        except APIException:
            if journal:
                compensate(journal)
            raise
        except Exception:
            if journal:
                compensate(journal)
            logger.error("No se completó la recepción. Operación: %s", operation)
            raise ReceptionSaveError() from None
        if journal:
            clear_journal(journal)
        return Response(result, status=status.HTTP_201_CREATED)


class ReceptionPhotoContent(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated, CanViewReception]

    def get(self, request, pk, foto_id):
        verify_test_database()
        photo = get_object_or_404(FotosRecepcion, pk=foto_id, id_recepcion_id=pk)
        key = validate_key(photo.clave)
        try:
            content = storages["recepciones"].open(key, "rb")
        except FileNotFoundError:
            return Response({"detail":"La fotografía no está disponible; informa al administrador."}, status=404)
        except OSError:
            return Response({"detail":"No se pudo consultar el almacenamiento de fotos. Reintenta o informa al administrador."}, status=503)
        response = FileResponse(content, content_type=photo.tipo, filename=PurePosixPath(key).name)
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        response["Cross-Origin-Resource-Policy"] = "same-origin"
        return response
