from django.core.files.storage import storages
from django.core.management.base import BaseCommand, CommandError
from taller.demo_environment import verify_demo_database


class Command(BaseCommand):
    help = 'Comprueba acceso del backend a un bucket privado, sin subir archivos.'

    def handle(self, **options):
        verify_demo_database()
        try:
            storages['recepciones'].check_private_bucket()
        except OSError:
            raise CommandError('No se confirmó acceso a un bucket privado; revisa las variables del alojamiento.') from None
        self.stdout.write('Bucket privado verificado. No se cargaron fotografías.')
