# This is an auto-generated Django model module.
# You'll have to do the following manually to clean this up:
#   * Rearrange models' order
#   * Make sure each model has one field with primary_key=True
#   * Make sure each ForeignKey and OneToOneField has `on_delete` set to the desired behavior
#   * Remove `managed = False` lines if you wish to allow Django to create, modify, and delete the table
# Feel free to rename the models, but don't rename db_table values or field names.
from django.db import models
from django.core.validators import RegexValidator
from django.conf import settings
from django.utils import timezone
from django.db.models.functions import Lower, Concat, Cast, Greatest, Length


class Categoriasrefacciones(models.Model):
    id_categoria = models.AutoField(primary_key=True)
    nombre = models.CharField(unique=True, max_length=80)

    class Meta:
        managed = False
        db_table = 'categoriasrefacciones'


class Citas(models.Model):
    folio = models.GeneratedField(expression=Concat(models.Value('CIT-'), models.Func(
        Cast('id_cita', models.TextField()), Greatest(models.Value(8), Length(Cast('id_cita', models.TextField()))),
        models.Value('0'), function='lpad')), output_field=models.TextField(), db_persist=True)
    id_cita = models.AutoField(primary_key=True)
    id_vehiculo = models.ForeignKey('Vehiculos', models.PROTECT, db_column='id_vehiculo')
    fecha = models.DateField()
    horario = models.CharField(max_length=5)
    motivo = models.CharField(max_length=200)
    estado = models.CharField(max_length=20, default="Nueva")

    class Meta:
        managed = False
        db_table = 'citas'


class Clientes(models.Model):
    rfc = models.CharField(max_length=13, blank=True, null=True, validators=[RegexValidator(
        regex=r'\A[A-ZÑ&]{3,4}[0-9]{2}(0[1-9]|1[0-2])(0[1-9]|[12][0-9]|3[01])[A-Z0-9]{3}\Z',
        message='Escribe un RFC de persona física o moral con formato válido. No verifica inscripción ante el SAT.')])
    id_cliente = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=100)
    telefono = models.CharField(max_length=20)
    correo = models.CharField(max_length=120, blank=True, null=True)
    apellidos = models.CharField(max_length=100, blank=True, null=True)
    telefono_alternativo = models.CharField(max_length=20, blank=True, null=True)
    calle_numero = models.CharField(max_length=200, blank=True, null=True)
    colonia = models.CharField(max_length=100, blank=True, null=True)
    municipio = models.CharField(max_length=100, blank=True, null=True)
    estado = models.CharField(max_length=100, blank=True, null=True)
    codigo_postal = models.CharField(
        max_length=5,
        blank=True,
        null=True,
        validators=[RegexValidator(
            regex=r"\A[0-9]{5}\Z",
            message="Escribe un código postal de cinco dígitos.",
        )],
    )

    class Meta:
        managed = False
        db_table = 'clientes'
        constraints = [models.CheckConstraint(
            condition=(
                models.Q(codigo_postal__isnull=True)
                | models.Q(codigo_postal="")
                | models.Q(codigo_postal__regex=r"^[0-9]{5}$")
            ),
            name="clientes_codigo_postal_check",
        )]


class Compras(models.Model):
    id_compra = models.AutoField(primary_key=True)
    id_proveedor = models.ForeignKey('Proveedores', models.PROTECT, db_column='id_proveedor')
    fecha = models.DateField()
    referencia = models.CharField(max_length=80)

    class Meta:
        managed = False
        db_table = 'compras'


class Detallecompra(models.Model):
    id_detalle_compra = models.AutoField(primary_key=True)
    id_compra = models.ForeignKey(Compras, models.PROTECT, db_column='id_compra')
    id_refaccion = models.ForeignKey('Refacciones', models.PROTECT, db_column='id_refaccion')
    cantidad = models.IntegerField()
    costo_unitario = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        managed = False
        db_table = 'detallecompra'
        unique_together = (('id_compra', 'id_refaccion'),)


class Detalleorden(models.Model):
    id_detalle = models.AutoField(primary_key=True)
    id_orden = models.ForeignKey('Ordenestrabajo', models.PROTECT, db_column='id_orden')
    id_servicio = models.ForeignKey('Servicios', models.PROTECT, db_column='id_servicio')
    cantidad = models.IntegerField()
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)

    ejecucion = models.OneToOneField("EjecucionesOrden", models.PROTECT, db_column="id_ejecucion", null=True, related_name="cargo_servicio")

    class Meta:
        managed = False
        db_table = 'detalleorden'
        constraints = [models.UniqueConstraint(fields=["id_orden", "id_servicio"], condition=models.Q(ejecucion__isnull=True), name="uq_detalleorden_historico")]


class Diagnosticos(models.Model):
    id_diagnostico = models.AutoField(primary_key=True)
    id_orden = models.ForeignKey('Ordenestrabajo', models.PROTECT, db_column='id_orden')
    fecha = models.DateField()
    descripcion = models.CharField(max_length=5000)
    trabajo_recomendado = models.CharField(max_length=5000, blank=True, default="")
    registrado_en = models.DateTimeField(null=True, editable=False)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, db_column="usuario", null=True, editable=False)

    class Meta:
        managed = False
        db_table = 'diagnosticos'


class Mecanicos(models.Model):
    id_mecanico = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=100)
    especialidad = models.CharField(max_length=80)
    telefono = models.CharField(max_length=20)

    class Meta:
        managed = False
        db_table = 'mecanicos'


class Ordenestrabajo(models.Model):
    id_orden = models.AutoField(primary_key=True)
    id_vehiculo = models.ForeignKey('Vehiculos', models.PROTECT, db_column='id_vehiculo')
    id_mecanico = models.ForeignKey(Mecanicos, models.PROTECT, db_column='id_mecanico', blank=True, null=True)
    fecha = models.DateField()
    motivo = models.CharField(max_length=200)
    estado = models.CharField(max_length=20)

    class Meta:
        managed = False
        db_table = 'ordenestrabajo'


class Pagos(models.Model):
    id_pago = models.AutoField(primary_key=True)
    id_orden = models.ForeignKey(Ordenestrabajo, models.PROTECT, db_column='id_orden')
    fecha = models.DateField()
    monto = models.DecimalField(max_digits=10, decimal_places=2)
    metodo = models.CharField(max_length=20)

    class Meta:
        managed = False
        db_table = 'pagos'
        permissions = [
            ('anular_pagos', 'Anular registros de pago'),
            ('reembolsar_pagos', 'Registrar dinero reembolsado'),
        ]


class Proveedores(models.Model):
    id_proveedor = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=100)
    telefono = models.CharField(max_length=20)
    rfc = models.CharField(unique=True, max_length=13)

    class Meta:
        managed = False
        db_table = 'proveedores'


class Refacciones(models.Model):
    id_refaccion = models.AutoField(primary_key=True)
    id_categoria = models.ForeignKey(Categoriasrefacciones, models.PROTECT, db_column='id_categoria')
    nombre = models.CharField(max_length=100)
    codigo = models.CharField(unique=True, max_length=30)
    precio_venta = models.DecimalField(max_digits=10, decimal_places=2)
    stock_minimo = models.IntegerField()
    clasificacion = models.CharField(max_length=16, default="sin_clasificar", choices=[
        ("sin_clasificar", "Sin clasificar"), ("universal", "Universal"),
        ("especifica", "Específica por vehículo"),
    ])

    class Meta:
        managed = False
        db_table = 'refacciones'


class Refaccionesorden(models.Model):
    id_refaccion_orden = models.AutoField(primary_key=True)
    id_orden = models.ForeignKey(Ordenestrabajo, models.PROTECT, db_column='id_orden')
    id_refaccion = models.ForeignKey(Refacciones, models.PROTECT, db_column='id_refaccion')
    cantidad = models.IntegerField()
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)

    ejecucion = models.OneToOneField("EjecucionesOrden", models.PROTECT, db_column="id_ejecucion", null=True, related_name="cargo_refaccion")

    class Meta:
        managed = False
        db_table = 'refaccionesorden'
        constraints = [models.UniqueConstraint(fields=["id_orden", "id_refaccion"], condition=models.Q(ejecucion__isnull=True), name="uq_refaccionesorden_historico")]


class Servicios(models.Model):
    id_servicio = models.AutoField(primary_key=True)
    descripcion = models.CharField(max_length=100)
    costo_base = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        managed = False
        db_table = 'servicios'


class Vehiculos(models.Model):
    numero_serie_motor = models.CharField(max_length=100, blank=True, null=True)
    id_vehiculo = models.AutoField(primary_key=True)
    id_cliente = models.ForeignKey(Clientes, models.PROTECT, db_column='id_cliente')
    placas = models.CharField(unique=True, max_length=15)
    marca = models.CharField(max_length=50)
    modelo = models.CharField(max_length=50)
    anio = models.IntegerField()
    motorizacion = models.CharField(max_length=100, blank=True, default="")

    class Meta:
        managed = False
        db_table = 'vehiculos'


class AplicacionesRefaccion(models.Model):
    id_aplicacion = models.AutoField(primary_key=True)
    id_refaccion = models.ForeignKey(Refacciones, models.CASCADE, db_column="id_refaccion", related_name="aplicaciones")
    marca = models.CharField(max_length=50)
    modelo = models.CharField(max_length=50)
    anio_inicial = models.IntegerField()
    anio_final = models.IntegerField()
    motorizacion = models.CharField(max_length=100, blank=True, default="")

    class Meta:
        managed = False
        db_table = "aplicacionesrefaccion"
        ordering = ["id_aplicacion"]


class ValidacionesCompatibilidad(models.Model):
    id_validacion = models.AutoField(primary_key=True)
    detalle = models.ForeignKey(Refaccionesorden, models.SET_NULL, db_column="id_detalle", null=True, related_name="validaciones_compatibilidad")
    detalle_original = models.IntegerField()
    id_orden = models.ForeignKey(Ordenestrabajo, models.PROTECT, db_column="id_orden", related_name="validaciones_compatibilidad")
    id_refaccion = models.ForeignKey(Refacciones, models.PROTECT, db_column="id_refaccion")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, db_column="usuario")
    fecha = models.DateTimeField(default=timezone.now)
    estado = models.CharField(max_length=16)
    observacion = models.CharField(max_length=1000, blank=True, default="")
    evidencia = models.JSONField()

    class Meta:
        managed = False
        db_table = "validacionescompatibilidad"
        ordering = ["-id_validacion"]


class Presupuestos(models.Model):
    id_presupuesto = models.AutoField(primary_key=True)
    id_orden = models.ForeignKey(Ordenestrabajo, models.PROTECT, db_column="id_orden", related_name="presupuestos")
    version = models.IntegerField()
    revision = models.IntegerField(default=1)
    estado = models.CharField(max_length=32, default="Borrador")
    creado_en = models.DateTimeField(default=timezone.now)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, db_column="creado_por", related_name="presupuestos_creados")
    emitido_en = models.DateTimeField(null=True)
    emitido_por = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, db_column="emitido_por", related_name="presupuestos_emitidos", null=True)
    origen = models.ForeignKey("self", models.PROTECT, null=True, db_column="origen")
    total = models.DecimalField(max_digits=24, decimal_places=2, default=0)
    contexto = models.JSONField(default=dict)

    class Meta:
        managed = False
        db_table = "presupuestos"
        ordering = ["-version"]
        unique_together = [("id_orden", "version")]


class PartidasPresupuesto(models.Model):
    id_partida = models.AutoField(primary_key=True)
    presupuesto = models.ForeignKey(Presupuestos, models.PROTECT, db_column="id_presupuesto", related_name="partidas")
    posicion = models.IntegerField()
    tipo = models.CharField(max_length=10)
    servicio = models.ForeignKey(Servicios, models.PROTECT, null=True, db_column="id_servicio")
    refaccion = models.ForeignKey(Refacciones, models.PROTECT, null=True, db_column="id_refaccion")
    codigo = models.CharField(max_length=30, blank=True, default="")
    descripcion = models.CharField(max_length=1000)
    cantidad = models.IntegerField()
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(max_digits=24, decimal_places=2)
    compatibilidad = models.JSONField(null=True)

    class Meta:
        managed = False
        db_table = "partidaspresupuesto"
        ordering = ["posicion"]


class DecisionesPresupuesto(models.Model):
    id_decision = models.AutoField(primary_key=True)
    presupuesto = models.OneToOneField(Presupuestos, models.PROTECT, db_column="id_presupuesto", related_name="decision")
    decision = models.CharField(max_length=10)
    persona = models.CharField(max_length=150)
    medio = models.CharField(max_length=12)
    observacion = models.CharField(max_length=1000, blank=True, default="")
    fecha = models.DateTimeField(default=timezone.now)
    usuario_comunica = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, db_column="usuario_comunica")

    class Meta:
        managed = False
        db_table = "decisionespresupuesto"


class EventosPresupuesto(models.Model):
    id_evento = models.AutoField(primary_key=True)
    presupuesto = models.ForeignKey(Presupuestos, models.PROTECT, db_column="id_presupuesto", related_name="historial")
    tipo = models.CharField(max_length=16)
    estado_anterior = models.CharField(max_length=32, blank=True, default="")
    estado_nuevo = models.CharField(max_length=32)
    fecha = models.DateTimeField(default=timezone.now)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, db_column="usuario")
    detalle = models.JSONField(default=dict)

    class Meta:
        managed = False
        db_table = "eventospresupuesto"
        ordering = ["id_evento"]


class Recepciones(models.Model):
    cita = models.OneToOneField(Citas, models.PROTECT, db_column='id_cita', null=True, related_name='recepcion')
    cita_operacion = models.UUIDField(null=True, unique=True)
    cita_huella = models.CharField(max_length=64, null=True)
    id_recepcion = models.AutoField(primary_key=True)
    id_orden = models.OneToOneField(Ordenestrabajo, models.PROTECT, db_column="id_orden", related_name="recepcion")
    folio = models.CharField(max_length=32, unique=True, editable=False)
    fecha_ingreso = models.DateTimeField(default=timezone.now, editable=False)
    usuario_recibe = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, db_column="usuario_recibe", editable=False)
    entregado_por = models.CharField(max_length=150)
    kilometraje = models.PositiveIntegerField()
    combustible = models.CharField(max_length=5, choices=[
        ("vacio", "Vacío"), ("1/4", "1/4"), ("1/2", "1/2"),
        ("3/4", "3/4"), ("lleno", "Lleno"),
    ])
    danos_visibles = models.TextField(max_length=2000, blank=True, default="")
    observaciones = models.TextField(max_length=2000, blank=True, default="")
    pertenencias = models.TextField(max_length=2000, blank=True, default="")

    class Meta:
        managed = False
        db_table = "recepciones"
        default_permissions = ("add", "view")


class FotosRecepcion(models.Model):
    id_foto = models.AutoField(primary_key=True)
    id_recepcion = models.ForeignKey(Recepciones, models.PROTECT, db_column="id_recepcion", related_name="fotos")
    clave = models.CharField(max_length=255, unique=True)
    descripcion = models.CharField(max_length=300, blank=True, default="")
    tipo = models.CharField(max_length=20)
    bytes = models.PositiveIntegerField()
    ancho = models.PositiveIntegerField()
    alto = models.PositiveIntegerField()

    class Meta:
        managed = False
        db_table = "fotosrecepcion"
        default_permissions = ()


class AreasTaller(models.Model):
    id_area = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=100)
    descripcion = models.CharField(max_length=1000, blank=True, default="")
    capacidad = models.PositiveIntegerField()
    activo = models.BooleanField(default=True)

    class Meta:
        managed = False
        db_table = "areastaller"
        default_permissions = ()
        ordering = ["nombre", "id_area"]
        constraints = [models.UniqueConstraint(Lower("nombre"), name="areas_nombre_ci_unique")]


class UbicacionesVehiculo(models.Model):
    id_vehiculo = models.OneToOneField(Vehiculos, models.PROTECT, primary_key=True, db_column="id_vehiculo", related_name="presencia_actual")
    id_orden = models.OneToOneField(Ordenestrabajo, models.PROTECT, db_column="id_orden", related_name="ubicacion_actual")
    id_area = models.ForeignKey(AreasTaller, models.PROTECT, db_column="id_area", null=True, blank=True, related_name="ubicaciones")

    class Meta:
        managed = False
        db_table = "ubicacionesvehiculo"
        default_permissions = ()


class MovimientosVehiculo(models.Model):
    id_movimiento = models.AutoField(primary_key=True)
    id_orden = models.ForeignKey(Ordenestrabajo, models.PROTECT, db_column="id_orden", related_name="movimientos_ubicacion")
    tipo = models.CharField(max_length=16, choices=[("ingreso","Ingreso"),("traslado","Traslado"),("sin_asignar","Sin asignar"),("salida","Salida física")])
    origen = models.ForeignKey(AreasTaller, models.PROTECT, db_column="origen", null=True, related_name="movimientos_origen")
    destino = models.ForeignKey(AreasTaller, models.PROTECT, db_column="destino", null=True, related_name="movimientos_destino")
    fecha = models.DateTimeField(default=timezone.now, editable=False)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, db_column="usuario", related_name="movimientos_taller")
    observacion = models.CharField(max_length=1000, blank=True, default="")

    class Meta:
        managed = False
        db_table = "movimientosvehiculo"
        default_permissions = ()
        ordering = ["-fecha", "-id_movimiento"]


class EjecucionesOrden(models.Model):
    id_ejecucion = models.AutoField(primary_key=True)
    clave_operacion = models.UUIDField(unique=True)
    solicitud = models.JSONField()
    id_orden = models.ForeignKey(Ordenestrabajo, models.PROTECT, db_column="id_orden", related_name="ejecuciones")
    partida = models.ForeignKey(PartidasPresupuesto, models.PROTECT, db_column="id_partida", related_name="ejecuciones")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, db_column="usuario")
    fecha = models.DateTimeField(default=timezone.now)
    cantidad = models.IntegerField()
    tipo = models.CharField(max_length=10)
    codigo = models.CharField(max_length=30, blank=True, default="")
    descripcion = models.CharField(max_length=1000)
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(max_digits=24, decimal_places=2)
    compatibilidad = models.JSONField(null=True)

    class Meta:
        managed = False
        db_table = "ejecucionesorden"
        ordering = ["id_ejecucion"]


class AjustesEjecucion(models.Model):
    id_ajuste = models.AutoField(primary_key=True)
    clave_operacion = models.UUIDField(unique=True)
    solicitud = models.JSONField()
    id_orden = models.ForeignKey(Ordenestrabajo, models.PROTECT, db_column="id_orden", related_name="ajustes_ejecucion")
    ejecucion = models.ForeignKey(EjecucionesOrden, models.PROTECT, db_column="id_ejecucion", related_name="ajustes")
    tipo = models.CharField(max_length=24)
    cantidad = models.IntegerField()
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    importe = models.DecimalField(max_digits=24, decimal_places=2)
    motivo = models.CharField(max_length=1000)
    condicion = models.CharField(max_length=20, blank=True, default="")
    confirmar_no_utilizada = models.BooleanField(default=False)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, db_column="usuario")
    fecha = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = "ajustesejecucion"
        ordering = ["id_ajuste"]


class AjustesCargo(models.Model):
    id_ajuste_cargo = models.AutoField(primary_key=True)
    ajuste = models.OneToOneField(AjustesEjecucion, models.PROTECT, db_column="id_ajuste", related_name="ajuste_cargo")
    id_orden = models.ForeignKey(Ordenestrabajo, models.PROTECT, db_column="id_orden", related_name="ajustes_cargo")
    cargo_servicio = models.ForeignKey(Detalleorden, models.PROTECT, db_column="id_cargo_servicio", null=True, related_name="ajustes_cargo")
    cargo_refaccion = models.ForeignKey(Refaccionesorden, models.PROTECT, db_column="id_cargo_refaccion", null=True, related_name="ajustes_cargo")
    importe = models.DecimalField(max_digits=24, decimal_places=2)

    class Meta:
        managed = False
        db_table = "ajustescargo"


class MovimientosInventarioAjuste(models.Model):
    id_movimiento = models.AutoField(primary_key=True)
    ajuste = models.OneToOneField(AjustesEjecucion, models.PROTECT, db_column="id_ajuste", related_name="movimiento_inventario")
    id_refaccion = models.ForeignKey(Refacciones, models.PROTECT, db_column="id_refaccion", related_name="movimientos_ajuste")
    tipo = models.CharField(max_length=24)
    cantidad = models.IntegerField()
    cantidad_disponible = models.IntegerField()
    destino = models.CharField(max_length=20)

    class Meta:
        managed = False
        db_table = "movimientosinventarioajuste"


class OperacionesCobro(models.Model):
    clave_operacion = models.UUIDField(primary_key=True)
    id_orden = models.ForeignKey(Ordenestrabajo, models.PROTECT, db_column='id_orden')
    tipo = models.CharField(max_length=12)
    solicitud = models.JSONField()
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, db_column='usuario')
    fecha = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = 'operacionescobro'


class RegistrosCobro(models.Model):
    id_registro = models.AutoField(primary_key=True)
    operacion = models.OneToOneField(OperacionesCobro, models.PROTECT, db_column='clave_operacion', related_name='cobro')
    id_orden = models.ForeignKey(Ordenestrabajo, models.PROTECT, db_column='id_orden')
    pago = models.OneToOneField(Pagos, models.PROTECT, db_column='id_pago', related_name='registro')
    referencia = models.CharField(max_length=200, default='')
    observacion = models.CharField(max_length=1000, default='')

    class Meta:
        managed = False
        db_table = 'registroscobro'


class AnulacionesPago(models.Model):
    id_anulacion = models.AutoField(primary_key=True)
    operacion = models.OneToOneField(OperacionesCobro, models.PROTECT, db_column='clave_operacion', related_name='anulacion')
    id_orden = models.ForeignKey(Ordenestrabajo, models.PROTECT, db_column='id_orden')
    pago = models.OneToOneField(Pagos, models.PROTECT, db_column='id_pago', related_name='anulacion')
    monto = models.DecimalField(max_digits=10, decimal_places=2)
    motivo = models.CharField(max_length=1000)

    class Meta:
        managed = False
        db_table = 'anulacionespago'


class Reembolsos(models.Model):
    id_reembolso = models.AutoField(primary_key=True)
    operacion = models.OneToOneField(OperacionesCobro, models.PROTECT, db_column='clave_operacion', related_name='reembolso')
    id_orden = models.ForeignKey(Ordenestrabajo, models.PROTECT, db_column='id_orden')
    monto = models.DecimalField(max_digits=24, decimal_places=2)
    metodo = models.CharField(max_length=20)
    referencia = models.CharField(max_length=200, default='')
    motivo = models.CharField(max_length=1000)

    class Meta:
        managed = False
        db_table = 'reembolsos'


class AplicacionesReembolso(models.Model):
    id_aplicacion = models.AutoField(primary_key=True)
    reembolso = models.ForeignKey(Reembolsos, models.PROTECT, db_column='id_reembolso', related_name='aplicaciones')
    id_orden = models.ForeignKey(Ordenestrabajo, models.PROTECT, db_column='id_orden')
    pago = models.ForeignKey(Pagos, models.PROTECT, db_column='id_pago', related_name='reembolsos')
    monto = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        managed = False
        db_table = 'aplicacionesreembolso'
        unique_together = (('reembolso', 'pago'),)


class OperacionesArchivosRecepcion(models.Model):
    operacion = models.UUIDField(primary_key=True)
    entorno = models.UUIDField()
    bloqueo = models.IntegerField()
    claves = models.JSONField()
    creada = models.DateTimeField(default=timezone.now)

    class Meta:
        managed = False
        db_table = 'operacionesarchivosrecepcion'


class OperacionesOrden(models.Model):
    clave_operacion = models.UUIDField(primary_key=True)
    id_orden = models.ForeignKey(Ordenestrabajo, models.PROTECT, db_column='id_orden', related_name='operaciones_ciclo')
    tipo = models.CharField(max_length=12)
    solicitud = models.JSONField()
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, db_column='usuario')
    fecha = models.DateTimeField(default=timezone.now)
    estado_anterior = models.CharField(max_length=20)
    estado_resultante = models.CharField(max_length=20)
    observacion = models.CharField(max_length=1000, default='')
    motivo = models.CharField(max_length=1000, default='')
    recibe_nombre = models.CharField(max_length=150, default='')
    salida = models.OneToOneField(MovimientosVehiculo, models.PROTECT, db_column='id_salida', null=True, blank=True, related_name='entrega')
    contexto = models.JSONField()

    class Meta:
        managed = False
        db_table = 'operacionesorden'
        unique_together = (('id_orden', 'tipo'),)


class EventosCita(models.Model):
    id_evento = models.BigAutoField(primary_key=True)
    cita = models.ForeignKey(Citas, models.PROTECT, db_column='id_cita', related_name='eventos')
    tipo = models.CharField(max_length=16)
    fecha = models.DateTimeField(default=timezone.now)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, db_column='usuario')
    motivo = models.TextField(default='')
    class Meta:
        managed = False
        db_table = 'eventoscita'
