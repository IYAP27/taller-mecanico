from getpass import getpass
import sys
from django.contrib.auth.models import User, Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from taller.demo_environment import verify_demo_database


class Command(BaseCommand):
    help = 'Crea una cuenta nueva de demo con contraseña oculta, sin staff ni superusuario.'

    def add_arguments(self, parser):
        parser.add_argument('--username', required=True)
        parser.add_argument('--rol', required=True, choices=['recepcion', 'cobros', 'consulta'])

    @transaction.atomic
    def handle(self, **options):
        verify_demo_database()
        username = options['username']
        if User.objects.filter(username=username).exists():
            raise CommandError('La cuenta ya existe; no se cambia su contraseña ni sus permisos.')
        if not sys.stdin.isatty():
            raise CommandError('Usa una terminal interactiva para introducir la contraseña sin eco.')
        user = User(username=username, is_staff=False, is_superuser=False)
        try:
            user.full_clean(exclude=['password'])
            password = getpass('Contraseña nueva (no se muestra): ')
            if password != getpass('Repetir contraseña (no se muestra): '):
                raise CommandError('Las contraseñas no coinciden.')
            validate_password(password, user)
        except ValidationError as error:
            raise CommandError(' '.join(error.messages)) from None
        user.set_password(password)
        user.save()
        groups = {'recepcion': 'Recepción', 'cobros': 'Cobros demo'}
        if options['rol'] in groups:
            user.groups.add(Group.objects.get(name=groups[options['rol']]))
        self.stdout.write('Cuenta de demo creada con el rol solicitado; sin privilegios de administrador.')
