from .citas import CitasViewSet as CitaViewSet
from .cobros import PagoViewSet, CobrosViewSet, AnulacionPagoViewSet, ReembolsoViewSet
from django.urls import path
from rest_framework.routers import DefaultRouter
from .recepciones import ReceptionViewSet, ReceptionPhotoContent
from .ubicaciones import AreaViewSet
from .ejecuciones import EjecucionViewSet
from .ajustes import AjusteEjecucionViewSet
from .ciclo import CicloOrdenViewSet
from .buscador import BusquedaGlobal
from .inicio import InicioView
from .presupuestos import PresupuestoViewSet, DiagnosticoViewSet

from .auth_views import (
    sesion,
    iniciar_sesion,
    cerrar_sesion,
    registrar_usuario,
)
from .views import (
    ClienteViewSet,
    ServicioViewSet,
    MecanicoViewSet,
    VehiculoViewSet,
    ProveedorViewSet,
    CategoriaRefaccionViewSet,
    RefaccionViewSet,
    OrdenTrabajoViewSet,
    DetalleOrdenViewSet,
    RefaccionOrdenViewSet,
    CompraViewSet,
    DetalleCompraViewSet,

)


router = DefaultRouter()
router.register("ciclo-ordenes", CicloOrdenViewSet, basename="ciclo-orden")
router.register("ajustes-ejecucion", AjusteEjecucionViewSet, basename="ajuste-ejecucion")
router.register("ejecuciones", EjecucionViewSet, basename="ejecucion")
router.register("presupuestos", PresupuestoViewSet, basename="presupuesto")
router.register("recepciones", ReceptionViewSet, basename="recepcion")
router.register("areas", AreaViewSet, basename="area")

router.register(
    "clientes",
    ClienteViewSet,
    basename="cliente",
)
router.register(
    "servicios",
    ServicioViewSet,
    basename="servicio",
)
router.register(
    "mecanicos",
    MecanicoViewSet,
    basename="mecanico",
)
router.register(
    "vehiculos",
    VehiculoViewSet,
    basename="vehiculo",
)
router.register(
    "proveedores",
    ProveedorViewSet,
    basename="proveedor",
)
router.register(
    "categoriasrefacciones",
    CategoriaRefaccionViewSet,
    basename="categoria-refaccion",
)
router.register(
    "refacciones",
    RefaccionViewSet,
    basename="refaccion",
)
router.register(
    "ordenestrabajo",
    OrdenTrabajoViewSet,
    basename="orden-trabajo",
)
router.register(
    "detalleorden",
    DetalleOrdenViewSet,
    basename="detalle-orden",
)
router.register(
    "refaccionesorden",
    RefaccionOrdenViewSet,
    basename="refaccion-orden",
)

router.register(
    "pagos",
    PagoViewSet,
    basename="pago",
)

router.register(
    "compras",
    CompraViewSet,
    basename="compra",
)

router.register(
    "detallecompra",
    DetalleCompraViewSet,
    basename="detalle-compra",
)

router.register(
    "citas",
    CitaViewSet,
    basename="cita",
)

router.register(
    "diagnosticos",
    DiagnosticoViewSet,
    basename="diagnostico",
)

router.register("cobros", CobrosViewSet, basename="cobros")
router.register("anulaciones-pago", AnulacionPagoViewSet, basename="anulacion-pago")
router.register("reembolsos", ReembolsoViewSet, basename="reembolso")

urlpatterns = [
    path("inicio/", InicioView.as_view(), name="inicio"),
    path("buscar/", BusquedaGlobal.as_view(), name="busqueda-global"),
    path("recepciones/<int:pk>/fotos/<int:foto_id>/contenido/", ReceptionPhotoContent.as_view(), name="foto-recepcion-contenido"),
    path("auth/sesion/", sesion, name="sesion"),
    path("auth/login/", iniciar_sesion, name="login"),
    path("auth/logout/", cerrar_sesion, name="logout"),
    path("auth/registro/", registrar_usuario, name="registro"),
] + router.urls
