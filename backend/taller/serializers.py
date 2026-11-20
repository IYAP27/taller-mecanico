from rest_framework import serializers
from rest_framework.validators import UniqueTogetherValidator
from .models import Clientes, Servicios, Mecanicos, Vehiculos, Proveedores, Categoriasrefacciones, Refacciones, Ordenestrabajo, Detalleorden, Refaccionesorden, Pagos, Compras, Detallecompra, Citas, Diagnosticos
from decimal import Decimal
from django.db import transaction
from .models import AplicacionesRefaccion
from .compatibilidad import normalizar

class ClienteSerializer(serializers.ModelSerializer):
    rfc = serializers.CharField(max_length=13, required=False, allow_blank=True, allow_null=True)

    def validate_rfc(self, valor):
        import re
        valor = valor.strip().upper() if valor else None
        if valor and not re.fullmatch(r'[A-ZÑ&]{3,4}[0-9]{2}(0[1-9]|1[0-2])(0[1-9]|[12][0-9]|3[01])[A-Z0-9]{3}', valor):
            raise serializers.ValidationError('Escribe un RFC de persona física (13 caracteres) o moral (12) con formato válido. Validar formato no verifica inscripción ante el SAT.')
        return valor

    correo = serializers.EmailField(
        max_length=120,
        required=False,
        allow_blank=True,
        allow_null=True,
    )
    codigo_postal = serializers.RegexField(
        regex=r"\A[0-9]{5}\Z",
        max_length=5,
        required=False,
        allow_blank=True,
        allow_null=True,
        error_messages={"invalid": "Escribe un código postal de cinco dígitos."},
    )

    class Meta:
        model = Clientes
        fields = [
            "id_cliente", "nombre", "apellidos", "telefono", "rfc",
            "telefono_alternativo", "correo", "calle_numero", "colonia",
            "municipio", "estado", "codigo_postal",
        ]
        read_only_fields = ["id_cliente"]

class ServicioSerializer(serializers.ModelSerializer):
    costo_base = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0,
    )

    class Meta:
        model = Servicios
        fields = ["id_servicio", "descripcion", "costo_base"]
        read_only_fields = ["id_servicio"]

class MecanicoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Mecanicos
        fields = [
            "id_mecanico",
            "nombre",
            "especialidad",
            "telefono",
        ]
        read_only_fields = ["id_mecanico"]

class VehiculoSerializer(serializers.ModelSerializer):
    id_cliente = serializers.PrimaryKeyRelatedField(
        queryset=Clientes.objects.all(),
    )

    cliente_nombre = serializers.CharField(
        source="id_cliente.nombre",
        read_only=True,
    )

    anio = serializers.IntegerField(
        min_value=1900,
        max_value=2100,
    )

    class Meta:
        model = Vehiculos
        fields = [
            "id_vehiculo",
            "id_cliente",
            "cliente_nombre",
            "placas",
            "marca",
            "modelo",
            "anio",
            "motorizacion", "numero_serie_motor",
        ]
        read_only_fields = ["id_vehiculo"]

class ProveedorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Proveedores
        fields = [
            "id_proveedor",
            "nombre",
            "telefono",
            "rfc",
        ]
        read_only_fields = ["id_proveedor"]

class CategoriaRefaccionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Categoriasrefacciones
        fields = ["id_categoria", "nombre"]
        read_only_fields = ["id_categoria"]

class AplicacionRefaccionSerializer(serializers.ModelSerializer):
    anio_inicial = serializers.IntegerField(min_value=1900, max_value=2100)
    anio_final = serializers.IntegerField(min_value=1900, max_value=2100)
    motorizacion = serializers.CharField(max_length=100, allow_blank=True, required=False, default="")

    def validate(self, attrs):
        missing = [field for field in ["marca", "modelo", "anio_inicial", "anio_final"] if field not in attrs]
        if missing:
            raise serializers.ValidationError({field: "Completa esta aplicación." for field in missing})
        for field in ["marca", "modelo", "motorizacion"]:
            attrs[field] = normalizar(attrs.get(field, ""))
            if len(attrs[field]) > (100 if field == "motorizacion" else 50):
                raise serializers.ValidationError({field: "El valor normalizado supera la longitud permitida."})
        if not attrs["marca"] or not attrs["modelo"]:
            raise serializers.ValidationError("Marca y modelo son obligatorios.")
        if attrs["anio_final"] < attrs["anio_inicial"]:
            raise serializers.ValidationError("El año final debe ser mayor o igual al inicial.")
        return attrs

    class Meta:
        model = AplicacionesRefaccion
        fields = ["id_aplicacion", "marca", "modelo", "anio_inicial", "anio_final", "motorizacion"]
        read_only_fields = ["id_aplicacion"]


class RefaccionSerializer(serializers.ModelSerializer):
    id_categoria = serializers.PrimaryKeyRelatedField(
        queryset=Categoriasrefacciones.objects.all(),
    )

    categoria_nombre = serializers.CharField(
        source="id_categoria.nombre",
        read_only=True,
    )

    precio_venta = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0,
    )

    stock_minimo = serializers.IntegerField(
        min_value=0,
        max_value=2147483647,
    )

    aplicaciones = AplicacionRefaccionSerializer(many=True, required=False)

    def validate(self, attrs):
        classification = attrs.get("clasificacion", getattr(self.instance, "clasificacion", "sin_clasificar"))
        apps = attrs.get("aplicaciones")
        if apps is None:
            apps = list(self.instance.aplicaciones.values("marca", "modelo", "anio_inicial", "anio_final", "motorizacion")) if self.instance else []
        if classification != "especifica" and apps:
            raise serializers.ValidationError({"aplicaciones": "Solo las específicas admiten aplicaciones. Retira explícitamente las aplicaciones al cambiar la clasificación."})
        keys = [(normalizar(a["marca"]), normalizar(a["modelo"]), a["anio_inicial"], a["anio_final"], normalizar(a["motorizacion"])) for a in apps]
        if len(keys) != len(set(keys)):
            raise serializers.ValidationError({"aplicaciones": "Hay aplicaciones duplicadas; revisa marca, modelo, años y motorización."})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        apps = validated_data.pop("aplicaciones", [])
        part = super().create(validated_data)
        for app in apps:
            AplicacionesRefaccion.objects.create(id_refaccion=part, **app)
        return part

    @transaction.atomic
    def update(self, instance, validated_data):
        apps = validated_data.pop("aplicaciones", None)
        part = super().update(instance, validated_data)
        if apps is not None:
            part.aplicaciones.all().delete()
            for app in apps:
                AplicacionesRefaccion.objects.create(id_refaccion=part, **app)
        return part

    class Meta:
        model = Refacciones
        fields = [
            "id_refaccion",
            "id_categoria",
            "categoria_nombre",
            "nombre",
            "codigo",
            "precio_venta",
            "stock_minimo",
            "clasificacion",
            "aplicaciones",
        ]
        read_only_fields = ["id_refaccion"]

class OrdenTrabajoSerializer(serializers.ModelSerializer):
    id_vehiculo = serializers.PrimaryKeyRelatedField(
        queryset=Vehiculos.objects.all(),
    )

    id_mecanico = serializers.PrimaryKeyRelatedField(
        queryset=Mecanicos.objects.all(),
        required=False,
        allow_null=True,
    )

    vehiculo_placas = serializers.CharField(
        source="id_vehiculo.placas",
        read_only=True,
    )

    cliente_nombre = serializers.CharField(
        source="id_vehiculo.id_cliente.nombre",
        read_only=True,
    )

    mecanico_nombre = serializers.CharField(
        source="id_mecanico.nombre",
        read_only=True,
        allow_null=True,
    )

    cita_folio = serializers.CharField(source="recepcion.cita.folio", read_only=True, allow_null=True)
    recepcion_id = serializers.IntegerField(source="recepcion.id_recepcion", read_only=True, allow_null=True)

    def validate(self, attrs):
        if not self.instance and attrs.get('estado') in ['Terminada','Cancelada']:
            raise serializers.ValidationError({'estado':'Crea la orden abierta y usa las acciones explícitas de Resumen para terminar o cancelar.'})
        if self.instance and hasattr(self.instance, "recepcion"):
            if ("id_vehiculo" in attrs and attrs["id_vehiculo"].pk != self.instance.id_vehiculo_id
                or "motivo" in attrs and attrs["motivo"] != self.instance.motivo):
                raise serializers.ValidationError(
                    "La orden tiene recepción: conserva el vehículo y el motivo de ingreso registrados."
                )
        return attrs

    estado = serializers.ChoiceField(
        choices=[
            "Pendiente",
            "En proceso",
            "Terminada",
            "Cancelada",
        ],
    )

    class Meta:
        model = Ordenestrabajo
        fields = [
            "id_orden",
            "id_vehiculo",
            "vehiculo_placas",
            "cliente_nombre",
            "id_mecanico",
            "mecanico_nombre",
            "recepcion_id", "cita_folio",
            "fecha",
            "motivo",
            "estado",
        ]
        read_only_fields = ["id_orden"]

class CargoOrigenSerializer(serializers.ModelSerializer):
    origen = serializers.SerializerMethodField()
    ejecucion_id = serializers.IntegerField(source="ejecucion.pk", read_only=True, allow_null=True)
    partida_id = serializers.IntegerField(source="ejecucion.partida_id", read_only=True, allow_null=True)
    presupuesto_version = serializers.IntegerField(source="ejecucion.partida.presupuesto.version", read_only=True, allow_null=True)
    descripcion = serializers.SerializerMethodField()
    subtotal = serializers.SerializerMethodField()
    cantidad_revertida = serializers.SerializerMethodField()
    cantidad_neta = serializers.SerializerMethodField()
    importe_ajustado = serializers.SerializerMethodField()
    subtotal_neto = serializers.SerializerMethodField()

    def get_cantidad_revertida(self,obj):
        from django.db.models import Sum
        return (obj.ejecucion.ajustes.aggregate(n=Sum('cantidad'))['n'] or 0) if obj.ejecucion_id else 0

    def get_cantidad_neta(self,obj):
        return obj.cantidad-self.get_cantidad_revertida(obj)

    def get_importe_ajustado(self,obj):
        from django.db.models import Sum
        return format(obj.ajustes_cargo.aggregate(n=Sum('importe'))['n'] or Decimal('0.00'),'.2f')

    def get_subtotal_neto(self,obj):
        return format(obj.cantidad*obj.precio_unitario-Decimal(self.get_importe_ajustado(obj)),'.2f')

    def get_origen(self, obj):
        return "ejecucion_autorizada" if obj.ejecucion_id else "historico_sin_evidencia_de_autorizacion"

    def get_descripcion(self, obj):
        if obj.ejecucion_id:
            return obj.ejecucion.descripcion
        return obj.id_servicio.descripcion if isinstance(obj, Detalleorden) else obj.id_refaccion.nombre

    def get_subtotal(self, obj):
        return format(obj.cantidad * obj.precio_unitario, ".2f")


class DetalleOrdenSerializer(CargoOrigenSerializer):
    servicio_descripcion = serializers.SerializerMethodField()

    def get_servicio_descripcion(self, obj):
        return self.get_descripcion(obj)

    class Meta:
        model = Detalleorden
        fields = ["id_detalle", "id_orden", "id_servicio", "servicio_descripcion", "descripcion",
                  "cantidad", "cantidad_revertida", "cantidad_neta", "precio_unitario", "subtotal", "importe_ajustado", "subtotal_neto", "origen", "ejecucion_id", "partida_id", "presupuesto_version"]
        read_only_fields = fields


class RefaccionOrdenSerializer(CargoOrigenSerializer):
    refaccion_nombre = serializers.SerializerMethodField()
    refaccion_codigo = serializers.SerializerMethodField()
    historial_compatibilidad = serializers.SerializerMethodField()

    def get_refaccion_nombre(self, obj):
        return self.get_descripcion(obj)

    def get_refaccion_codigo(self, obj):
        return obj.ejecucion.codigo if obj.ejecucion_id else obj.id_refaccion.codigo

    def get_historial_compatibilidad(self, obj):
        return [{"id_validacion": item.pk, "estado": item.estado, "fecha": item.fecha,
                 "usuario": item.usuario_id, "observacion": item.observacion,
                 "evidencia": item.evidencia} for item in obj.validaciones_compatibilidad.all()]

    class Meta:
        model = Refaccionesorden
        fields = ["id_refaccion_orden", "id_orden", "id_refaccion", "refaccion_nombre", "refaccion_codigo", "descripcion",
                  "cantidad", "cantidad_revertida", "cantidad_neta", "precio_unitario", "subtotal", "importe_ajustado", "subtotal_neto", "origen", "ejecucion_id", "partida_id", "presupuesto_version", "historial_compatibilidad"]
        read_only_fields = fields

class PagoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Pagos
        fields = ['id_pago', 'id_orden', 'fecha', 'monto', 'metodo']
        read_only_fields = fields

class CompraSerializer(serializers.ModelSerializer):
    id_proveedor = serializers.PrimaryKeyRelatedField(
        queryset=Proveedores.objects.all(),
    )

    proveedor_nombre = serializers.CharField(
        source="id_proveedor.nombre",
        read_only=True,
    )

    class Meta:
        model = Compras
        fields = [
            "id_compra",
            "id_proveedor",
            "proveedor_nombre",
            "fecha",
            "referencia",
        ]
        read_only_fields = ["id_compra"]


class DetalleCompraSerializer(serializers.ModelSerializer):
    id_compra = serializers.PrimaryKeyRelatedField(
        queryset=Compras.objects.all(),
    )

    id_refaccion = serializers.PrimaryKeyRelatedField(
        queryset=Refacciones.objects.all(),
    )

    refaccion_nombre = serializers.CharField(
        source="id_refaccion.nombre",
        read_only=True,
    )

    refaccion_codigo = serializers.CharField(
        source="id_refaccion.codigo",
        read_only=True,
    )

    cantidad = serializers.IntegerField(
        min_value=1,
        max_value=2147483647,
    )

    costo_unitario = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.00"),
    )

    subtotal = serializers.SerializerMethodField()

    def get_subtotal(self, obj):
        return format(obj.cantidad * obj.costo_unitario, ".2f")

    class Meta:
        model = Detallecompra
        fields = [
            "id_detalle_compra",
            "id_compra",
            "id_refaccion",
            "refaccion_nombre",
            "refaccion_codigo",
            "cantidad",
            "costo_unitario",
            "subtotal",
        ]
        read_only_fields = ["id_detalle_compra"]

        validators = [
            UniqueTogetherValidator(
                queryset=Detallecompra.objects.all(),
                fields=["id_compra", "id_refaccion"],
                message=(
                    "Esta refacción ya está registrada en esta compra. "
                    "Edita su cantidad o costo."
                ),
            ),
        ]

class CitaSerializer(serializers.ModelSerializer):
    id_cliente = serializers.PrimaryKeyRelatedField(queryset=Clientes.objects.all(), required=False, write_only=True)

    id_vehiculo = serializers.PrimaryKeyRelatedField(
        queryset=Vehiculos.objects.all(),
    )

    vehiculo_placas = serializers.CharField(
        source="id_vehiculo.placas",
        read_only=True,
    )

    cliente_nombre = serializers.CharField(
        source="id_vehiculo.id_cliente.nombre",
        read_only=True,
    )

    horario = serializers.RegexField(
        regex=r"^([01][0-9]|2[0-3]):[0-5][0-9]$",
        max_length=5,
        error_messages={
            "invalid": "Usa el formato HH:MM, por ejemplo 09:30.",
        },
    )

    estado = serializers.SerializerMethodField()
    estado_original = serializers.CharField(source='estado', read_only=True)
    folio = serializers.CharField(read_only=True)
    recepcion_id = serializers.IntegerField(source='recepcion.pk', read_only=True, allow_null=True)
    orden_id = serializers.IntegerField(source='recepcion.id_orden_id', read_only=True, allow_null=True)
    recibible = serializers.SerializerMethodField()
    aviso = serializers.SerializerMethodField()

    def get_estado(self, obj):
        from .citas import avance
        return avance(obj)

    def get_recibible(self, obj):
        return obj.estado in ('Nueva','Programada') and not getattr(obj,'recepcion',None)

    def get_aviso(self, obj):
        r=getattr(obj,'recepcion',None)
        if r and r.id_orden.estado=='Cancelada': return 'La orden vinculada fue cancelada; la cita conserva su historial.'
        if obj.estado=='Cancelada': return 'La cita fue cancelada; no se canceló una orden automáticamente.'
        if obj.estado=='Atendida' and not r: return 'Atendida histórica sin vínculo verificable. No se inventa una recepción.'
        if obj.estado=='Programada' and not r: return 'Estado original Programada conservado; se muestra como Nueva.'
        return ''

    def validate(self, attrs):
        cliente = attrs.pop('id_cliente', None)
        vehiculo = attrs.get('id_vehiculo') or getattr(self.instance, 'id_vehiculo', None)
        if cliente and vehiculo and vehiculo.id_cliente_id != cliente.pk:
            raise serializers.ValidationError({'id_cliente': 'El vehículo no pertenece al cliente seleccionado.'})
        if 'estado' in self.initial_data:
            raise serializers.ValidationError({'estado':'El estado inicial es automático y el avance proviene de la orden. Usa Cancelar cita para cancelar.'})
        return attrs

    class Meta:
        model = Citas
        fields = [
            "id_cliente", "id_cita", "folio", "estado_original", "recibible", "aviso", "orden_id", "recepcion_id",
            "id_vehiculo",
            "vehiculo_placas",
            "cliente_nombre",
            "fecha",
            "horario",
            "motivo",
            "estado",
        ]
        read_only_fields = ["id_cita"]

class DiagnosticoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Diagnosticos
        fields = ["id_diagnostico", "id_orden", "fecha", "descripcion", "trabajo_recomendado", "registrado_en", "usuario"]
        read_only_fields = ["id_diagnostico", "fecha", "registrado_en", "usuario"]
