from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone
from taller.demo_environment import verify_demo_database
from taller.models import (Clientes, Vehiculos, Mecanicos, AreasTaller, Servicios,
    Categoriasrefacciones, Refacciones, Proveedores, Compras, Detallecompra, Ordenestrabajo)


class Command(BaseCommand):
    help = 'Carga catálogos y stock ficticios una sola vez; no crea trabajos ni entregas simuladas.'

    @transaction.atomic
    def handle(self, **options):
        verify_demo_database()
        with connection.cursor() as cursor:
            cursor.execute('SELECT semilla_cargada FROM public.taller_demo_entorno WHERE singleton=true FOR UPDATE')
            if cursor.fetchone()[0]:
                self.stdout.write('La semilla ya fue cargada; no se duplicaron registros.')
                return
        if any(model.objects.exists() for model in [Clientes, Vehiculos, Mecanicos, AreasTaller, Servicios,
                Categoriasrefacciones, Refacciones, Proveedores, Compras, Ordenestrabajo]):
            raise CommandError('Hay datos existentes; no se mezclan ni se sobrescriben con la semilla.')
        customer = Clientes.objects.create(nombre='Cliente Demo Ficticio', apellidos='Pruebas', telefono='5550000000', correo='cliente@example.invalid')
        for index in [1, 2]:
            Vehiculos.objects.create(id_cliente=customer, placas=f'DEMO-00{index}', marca='Marca Ficticia', modelo=f'Modelo Demo {index}', anio=2022)
        Mecanicos.objects.create(nombre='Mecánico Demo Ficticio', especialidad='Demostración', telefono='5550000001')
        AreasTaller.objects.create(nombre='Área Demo Ficticia A', descripcion='Solo para demostración; no representa el taller real.', capacidad=2)
        AreasTaller.objects.create(nombre='Área Demo Ficticia B', descripcion='Solo para demostración.', capacidad=2)
        Servicios.objects.create(descripcion='Servicio de revisión ficticio', costo_base='150.00')
        category = Categoriasrefacciones.objects.create(nombre='Refacciones Demo Ficticias')
        part = Refacciones.objects.create(id_categoria=category, codigo='DEMO-PIEZA-001', nombre='Pieza de demostración ficticia',
            precio_venta='80.00', stock_minimo=1, clasificacion='universal')
        provider = Proveedores.objects.create(nombre='Proveedor Demo Ficticio', telefono='5550000002', rfc='DEMO000000AAA')
        purchase = Compras.objects.create(id_proveedor=provider, fecha=timezone.localdate(), referencia='SEMILLA DEMO FICTICIA')
        Detallecompra.objects.create(id_compra=purchase, id_refaccion=part, cantidad=5, costo_unitario='40.00')
        with connection.cursor() as cursor:
            cursor.execute('UPDATE public.taller_demo_entorno SET semilla_cargada=true WHERE singleton=true')
        self.stdout.write('Catálogos ficticios cargados; dos vehículos y cinco unidades de stock. Sin órdenes ni pagos ficticiamente ejecutados.')
