"""Completa exclusivamente clientes/vehículos ficticios; simulación predeterminada."""
import json
import uuid
from collections import Counter
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from taller.demo_environment import verify_demo_database
from taller.models import Clientes, Vehiculos

MINIMO = 50


def verificar_esquema():
    with connection.cursor() as cursor:
        cursor.execute("""SELECT table_name,column_name FROM information_schema.columns
            WHERE table_schema='public' AND (table_name,column_name) IN
            (('clientes','rfc'),('vehiculos','numero_serie_motor'),('citas','folio'),('recepciones','id_cita'))""")
        if len(cursor.fetchall()) != 4:
            raise CommandError('Falta el esquema requerido: revisar SQL 011 y 012 antes de cargar.')


def crear_cliente():
    token = uuid.uuid4().hex
    return Clientes.objects.create(
        nombre=f'DEMO FICTICIO Cliente {token[:10]}', telefono='NO CONTACTAR',
        correo=f'demo-{token}@example.invalid', rfc=None,
    )


def crear_vehiculo(cliente_id):
    for _ in range(32):
        placa = f'DEMO-{uuid.uuid4().hex[:10].upper()}'
        if not Vehiculos.objects.filter(placas__iexact=placa).exists():
            return Vehiculos.objects.create(
                id_cliente_id=cliente_id, placas=placa,
                marca='Marca ficticia demo', modelo='Vehículo ficticio demo', anio=2024,
                motorizacion='', numero_serie_motor=None,
            )
    raise CommandError('No se pudo generar una placa única; operación revertida.')


class Command(BaseCommand):
    help = 'Simula completar 50 clientes y 50 vehículos. Escribe solo con --aplicar e identidad demo válida.'

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group()
        group.add_argument('--simular', action='store_true', help='Solo lectura; es el modo predeterminado.')
        group.add_argument('--aplicar', action='store_true', help='Inserta únicamente los faltantes en una transacción.')

    def handle(self, *args, **options):
        aplicar = options['aplicar']
        try:
            with transaction.atomic():
                with connection.cursor() as cursor:
                    if not aplicar:
                        cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
                    else:
                        cursor.execute("SET LOCAL lock_timeout = '10s'")
                verify_demo_database()
                verificar_esquema()
                if aplicar:
                    # Serializa también las altas/bajas normales mientras se calculan los faltantes.
                    with connection.cursor() as cursor:
                        cursor.execute('LOCK TABLE public.clientes, public.vehiculos IN SHARE ROW EXCLUSIVE MODE')
                    verify_demo_database()
                actuales = {'clientes': Clientes.objects.count(), 'vehiculos': Vehiculos.objects.count()}
                faltantes = {tabla: max(0, MINIMO - cantidad) for tabla, cantidad in actuales.items()}
                creados = {'clientes': 0, 'vehiculos': 0}
                propietarios = []
                if aplicar:
                    # Verificación repetida inmediatamente antes de la primera inserción.
                    verify_demo_database()
                    nuevos = [crear_cliente().pk for _ in range(faltantes['clientes'])]
                    ids = nuevos or list(Clientes.objects.order_by('id_cliente').values_list('id_cliente', flat=True)[:MINIMO])
                    for index in range(faltantes['vehiculos']):
                        # Cada diez vehículos se repite un propietario; no se exige una relación 1:1.
                        owner = ids[(index - index // 10) % len(ids)]
                        crear_vehiculo(owner)
                        propietarios.append(owner)
                    creados = dict(faltantes)
                previstos = {tabla: cantidad + faltantes[tabla] for tabla, cantidad in actuales.items()}
                resultado = {
                    'modo': 'aplicar' if aplicar else 'simular', 'identidad_demo': 'verificada',
                    'minimo': MINIMO, 'actuales': actuales, 'faltantes': faltantes,
                    'conteos_previstos': previstos, 'creados': creados,
                }
                if aplicar:
                    resultado['finales'] = {'clientes': Clientes.objects.count(), 'vehiculos': Vehiculos.objects.count()}
                    resultado['clientes_con_vehiculos_nuevos'] = len(set(propietarios))
                    resultado['clientes_con_varios_vehiculos_nuevos'] = sum(n > 1 for n in Counter(propietarios).values())
            # Se anuncia éxito únicamente después del commit.
            self.stdout.write(json.dumps(resultado, ensure_ascii=False, sort_keys=True))
        except CommandError:
            raise
        except Exception as exc:
            raise CommandError(f'No se completó completar_demo ({type(exc).__name__}). Resultado no confirmado; revisar identidad, esquema, permisos o conexión y consultar --simular antes de reintentar. Detalles privados omitidos.') from None
