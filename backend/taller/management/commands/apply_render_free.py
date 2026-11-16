"""Instalación explícita y única del SQL 010; nunca se invoca al arrancar."""
from pathlib import Path
import sqlparse
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from taller.demo_environment import verify_demo_database


class Command(BaseCommand):
    help = 'Aplica SQL 010 en la demo identificada; no reinstala ni carga semilla.'

    @transaction.atomic
    def handle(self, **options):
        verify_demo_database()
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_advisory_xact_lock(74209, 10)')
            cursor.execute("SELECT to_regclass('public.operacionesarchivosrecepcion')")
            if cursor.fetchone()[0] is not None:
                raise CommandError('El diario ya existe; no se reaplica SQL 010.')
            source = Path(__file__).resolve().parents[4] / 'database/changes/010_diario_fotos_postgresql.sql'
            for statement in sqlparse.split(source.read_text()):
                clean = sqlparse.format(statement, strip_comments=True).strip().rstrip(';').upper()
                if clean not in ('BEGIN', 'COMMIT'):
                    cursor.execute(statement)
        self.stdout.write('SQL 010 aplicado transaccionalmente a la demo verificada. Sin modificar datos existentes.')
