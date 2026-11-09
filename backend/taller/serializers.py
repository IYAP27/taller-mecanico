from rest_framework import serializers
from rest_framework.validators import UniqueTogetherValidator
from .models import Clientes, Servicios, Mecanicos, Vehiculos, Proveedores, Categoriasrefacciones, Refacciones, Ordenestrabajo, Detalleorden, Refaccionesorden, Pagos, Compras, Detallecompra, Citas, Diagnosticos
from decimal import Decimal

class ClienteSerializer(serializers.ModelSerializer):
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
            "id_cliente", "nombre", "apellidos", "telefono",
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

    recepcion_id = serializers.IntegerField(source="recepcion.id_recepcion", read_only=True, allow_null=True)

    def validate(self, attrs):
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
            "recepcion_id",
            "fecha",
            "motivo",
            "estado",
        ]
        read_only_fields = ["id_orden"]

class DetalleOrdenSerializer(serializers.ModelSerializer):
    id_orden = serializers.PrimaryKeyRelatedField(
        queryset=Ordenestrabajo.objects.all(),
    )

    id_servicio = serializers.PrimaryKeyRelatedField(
        queryset=Servicios.objects.all(),
    )

    servicio_descripcion = serializers.CharField(
        source="id_servicio.descripcion",
        read_only=True,
    )

    cantidad = serializers.IntegerField(
        min_value=1,
        max_value=2147483647,
    )

    precio_unitario = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0,
    )

    subtotal = serializers.SerializerMethodField()

    def get_subtotal(self, obj):
        return format(obj.cantidad * obj.precio_unitario, ".2f")

    class Meta:
        model = Detalleorden
        fields = [
            "id_detalle",
            "id_orden",
            "id_servicio",
            "servicio_descripcion",
            "cantidad",
            "precio_unitario",
            "subtotal",
        ]
        read_only_fields = ["id_detalle"]

        validators = [
            UniqueTogetherValidator(
                queryset=Detalleorden.objects.all(),
                fields=["id_orden", "id_servicio"],
                message=(
                    "Este servicio ya está registrado en esta orden. "
                    "Edita su cantidad o precio."
                ),
            ),
        ]

class RefaccionOrdenSerializer(serializers.ModelSerializer):
    id_orden = serializers.PrimaryKeyRelatedField(
        queryset=Ordenestrabajo.objects.all(),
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

    precio_unitario = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0,
    )

    subtotal = serializers.SerializerMethodField()

    def get_subtotal(self, obj):
        return format(obj.cantidad * obj.precio_unitario, ".2f")

    class Meta:
        model = Refaccionesorden
        fields = [
            "id_refaccion_orden",
            "id_orden",
            "id_refaccion",
            "refaccion_nombre",
            "refaccion_codigo",
            "cantidad",
            "precio_unitario",
            "subtotal",
        ]
        read_only_fields = ["id_refaccion_orden"]

        validators = [
            UniqueTogetherValidator(
                queryset=Refaccionesorden.objects.all(),
                fields=["id_orden", "id_refaccion"],
                message=(
                    "Esta refacción ya está registrada en esta orden. "
                    "Edita su cantidad o precio."
                ),
            ),
        ]
    
class PagoSerializer(serializers.ModelSerializer):
    id_orden = serializers.PrimaryKeyRelatedField(
        queryset=Ordenestrabajo.objects.all(),
    )

    monto = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )

    metodo = serializers.ChoiceField(
        choices=[
            "Efectivo",
            "Tarjeta",
            "Transferencia",
        ],
    )

    class Meta:
        model = Pagos
        fields = [
            "id_pago",
            "id_orden",
            "fecha",
            "monto",
            "metodo",
        ]
        read_only_fields = ["id_pago"]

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

    estado = serializers.ChoiceField(
        choices=[
            "Programada",
            "Atendida",
            "Cancelada",
        ],
    )

    class Meta:
        model = Citas
        fields = [
            "id_cita",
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
    id_orden = serializers.PrimaryKeyRelatedField(
        queryset=Ordenestrabajo.objects.all(),
    )

    class Meta:
        model = Diagnosticos
        fields = [
            "id_diagnostico",
            "id_orden",
            "fecha",
            "descripcion",
        ]
        read_only_fields = ["id_diagnostico"]
