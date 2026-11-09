from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from taller.recepcion_files import compensate
from taller.recepcion_permissions import verify_test_database


class Command(BaseCommand):
    help = "Recupera operaciones interrumpidas; conserva todas las fotos que tienen referencia."

    def handle(self, *args, **options):
        verify_test_database()
        root = Path(settings.RECEPCIONES_OPERATIONS_ROOT)
        done = pending = 0
        for path in sorted(root.glob("*.json")):
            if compensate(path):
                done += 1
            else:
                pending += 1
        self.stdout.write(f"Operaciones revisadas: {done}. Pendientes o activas: {pending}.")
