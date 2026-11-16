"""Inicialización explícita de permisos y datos ficticios en una demo nueva."""
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.contrib.auth.management import create_permissions
from django.apps import apps
from .models import Recepciones


def setup_roles():
    # El estado de migraciones no contiene estos modelos unmanaged; usar el registro actual.
    create_permissions(apps.get_app_config('taller'), verbosity=0)
    reception = ContentType.objects.get_for_model(Recepciones)
    for code, name in [('view_recepciones', 'Consultar recepciones y fotos privadas'), ('add_recepciones', 'Registrar recepciones')]:
        Permission.objects.get_or_create(content_type=reception, codename=code, defaults={'name': name})
    payment = ContentType.objects.get(app_label='taller', model='pagos')
    for code, name in [('view_pagos', 'Consultar cobros'), ('add_pagos', 'Registrar pagos'),
                       ('anular_pagos', 'Anular registros de pago'), ('reembolsar_pagos', 'Registrar reembolsos')]:
        Permission.objects.get_or_create(content_type=payment, codename=code, defaults={'name': name})
    groups = {
        'Recepción': Permission.objects.filter(content_type=reception, codename__in=['view_recepciones', 'add_recepciones']),
        'Cobros demo': Permission.objects.filter(content_type=payment, codename__in=['view_pagos', 'add_pagos']),
    }
    for name, permissions in groups.items():
        group, _ = Group.objects.get_or_create(name=name)
        group.permissions.set(permissions)
