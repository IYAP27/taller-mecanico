from django.core.management.base import BaseCommand
from taller.recepcion_files import compensate
from taller.recepcion_permissions import verify_test_database
from taller.models import OperacionesArchivosRecepcion
from taller.recepcion_journal_db import DatabaseJournal


class Command(BaseCommand):
    help = "Recupera diarios PostgreSQL; no elimina fotografías con referencia."

    def handle(self, *args, **options):
        verify_test_database()
        done = pending = 0
        for pk in OperacionesArchivosRecepcion.objects.values_list('pk', flat=True).iterator():
            if compensate(DatabaseJournal(pk)):
                done += 1
            else:
                pending += 1
        self.stdout.write(f"Operaciones revisadas: {done}. Pendientes o activas: {pending}.")
