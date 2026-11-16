#!/usr/bin/env python3
"""Conteos y accesos de Inicio en la copia de pruebas; fixtures con rollback."""
import json
import logging
import os
import sys
import unittest
import uuid
from unittest.mock import patch
from test_db_guard import test_configuration, verify_destination
from ciclo_test_helpers import finish, cancel


def main():
    test_configuration()
    os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings_test'
    import django
    django.setup()
    from django.contrib.auth.models import User, Group, Permission
    from django.db import connection, transaction
    from django.utils import timezone
    from rest_framework.test import APIClient
    from taller.models import (Clientes, Vehiculos, Mecanicos, Ordenestrabajo, Servicios,
        Detalleorden, Pagos, OperacionesOrden, MovimientosVehiculo, UbicacionesVehiculo, Recepciones)
    from taller.views import OrdenTrabajoViewSet
    logging.disable(logging.CRITICAL)
    verify_destination(connection)
    models = [User, Clientes, Vehiculos, Mecanicos, Ordenestrabajo, Servicios, Detalleorden,
              Pagos, OperacionesOrden, MovimientosVehiculo, UbicacionesVehiculo, Recepciones]
    before = [model.objects.count() for model in models]
    with transaction.atomic():
        verify_destination(connection)
        nonce = uuid.uuid4().hex[:7]
        receiver = User.objects.create_user(username='inicio_recepcion_' + nonce, password=None)
        receiver.groups.add(Group.objects.get(name='Recepción'))
        limited = User.objects.create_user(username='inicio_limitado_' + nonce, password=None)
        viewer = User.objects.create_user(username='inicio_consulta_' + nonce, password=None)
        viewer.user_permissions.add(Permission.objects.get(content_type__app_label='taller', codename='view_recepciones'))
        supervisor = User.objects.create_user(username='inicio_super_' + nonce, password=None, is_superuser=True)
        customer = Clientes.objects.create(nombre='Cliente Ficticio Inicio', telefono='5550000000')
        mechanic = Mecanicos.objects.create(nombre='Mecánico Ficticio Inicio', especialidad='Pruebas', telefono='5550000000')
        service = Servicios.objects.create(descripcion='Servicio Ficticio Inicio', costo_base='25')

        def client(actor=None):
            api = APIClient(HTTP_HOST='localhost')
            if actor:
                api.force_authenticate(user=actor)
            return api
        api, restricted, readonly, admin, anonymous = [client(u) for u in [receiver, limited, viewer, supervisor, None]]

        def order(state='Pendiente', car=None):
            car = car or Vehiculos.objects.create(id_cliente=customer, placas='I' + uuid.uuid4().hex[:10], marca='Ficticia', modelo='Inicio', anio=2024)
            return Ordenestrabajo.objects.create(id_vehiculo=car, id_mecanico=mechanic, fecha=timezone.localdate(), estado=state, motivo='Prueba ficticia Inicio')
        def closed():
            item = order()
            assert finish(api, item.pk).status_code == 201, 'No se pudo cerrar fixture ficticia.'
            item.refresh_from_db()
            return item
        def movement(item, kind):
            r = api.post(f'/api/ordenestrabajo/{item.pk}/mover/', {'accion': kind, 'observacion': 'Prueba ficticia Inicio'}, format='json')
            assert r.status_code == 201, 'No se pudo preparar ubicación ficticia.'
        def home(actor=api):
            r = actor.get('/api/inicio/')
            assert r.status_code == 200, 'Inicio no respondió correctamente.'
            return r.json()
        def listing(kind, actor=api):
            r = actor.get('/api/ordenestrabajo/', {'vista': kind})
            assert r.status_code == 200, 'El listado no respondió correctamente.'
            return r.json()

        pending, in_progress = order(), order('En proceso')
        ready = closed()
        cancelled = order()
        assert cancel(api, cancelled.pk).status_code == 201
        delivered = closed()
        assert api.post('/api/ciclo-ordenes/', {'id_orden': delivered.pk, 'tipo': 'entregar',
            'clave_operacion': str(uuid.uuid4()), 'recibe_nombre': 'Persona Ficticia'}, format='json').status_code == 201
        debt = order()
        Detalleorden.objects.create(id_orden=debt, id_servicio=service, cantidad=1, precio_unitario='25')
        assert finish(api, debt.pk).status_code == 201
        credit = order()
        # Pago histórico ficticio: verifica saldo a favor sin crear un sobrepago por la API.
        Pagos.objects.create(id_orden=credit, fecha=timezone.localdate(), monto='10', metodo='Efectivo')
        assert finish(api, credit.pk).status_code == 201
        outside = closed()
        movement(outside, 'sin_asignar'); movement(outside, 'salida')
        other_presence = closed()
        current = order(car=other_presence.id_vehiculo)
        movement(current, 'sin_asignar')
        inconsistent = closed()
        MovimientosVehiculo.objects.create(id_orden=inconsistent, tipo='ingreso', usuario=receiver, observacion='Fixture inconsistente para bloqueo')
        own_ids = set(Ordenestrabajo.objects.filter(id_vehiculo__id_cliente=customer).values_list('pk', flat=True))

        class InicioTests(unittest.TestCase):
            def test_conteos_coinciden_con_ambos_listados(self):
                data = home()
                for kind in ['en_curso', 'listos_entrega']:
                    self.assertEqual(data[kind]['cantidad'], len(listing(kind)))
                    self.assertTrue(data[kind]['permitido'])

            def test_estados_en_curso(self):
                ids = {row['id_orden'] for row in listing('en_curso')}
                self.assertEqual(ids & own_ids, {pending.pk, in_progress.pk, current.pk})

            def test_listos_reutilizan_saldos_entrega_y_ubicacion(self):
                ids = {row['id_orden'] for row in listing('listos_entrega')}
                self.assertEqual(ids & own_ids, {ready.pk, cancelled.pk, outside.pk})
                for item in [ready, cancelled, outside, delivered, debt, credit, other_presence, inconsistent]:
                    r = api.get('/api/ciclo-ordenes/', {'id_orden': item.pk})
                    self.assertEqual(r.status_code, 200)
                    self.assertEqual(item.pk in ids, r.json()['acciones']['entregar']['disponible'])

            def test_entregar_actualiza_conteo_y_lista(self):
                with transaction.atomic():
                    count = home()['listos_entrega']['cantidad']
                    r = api.post('/api/ciclo-ordenes/', {'id_orden': ready.pk, 'tipo': 'entregar',
                        'clave_operacion': str(uuid.uuid4()), 'recibe_nombre': 'Persona Ficticia'}, format='json')
                    self.assertEqual(r.status_code, 201)
                    self.assertEqual(home()['listos_entrega']['cantidad'], count - 1)
                    self.assertNotIn(ready.pk, [row['id_orden'] for row in listing('listos_entrega')])
                    transaction.set_rollback(True)

            def test_permiso_limitado_no_consulta_listos_ni_recibe(self):
                data = home(restricted)
                self.assertFalse(data['recibir_vehiculo']['permitido'])
                self.assertFalse(data['listos_entrega']['permitido'])
                self.assertIsNone(data['listos_entrega']['cantidad'])
                self.assertEqual(data['en_curso']['cantidad'], len(listing('en_curso', restricted)))
                self.assertEqual(restricted.get('/api/ordenestrabajo/', {'vista': 'listos_entrega'}).status_code, 403)
                self.assertEqual(restricted.post('/api/recepciones/', {}, format='json').status_code, 403)

            def test_consulta_recepcion_no_concede_registro(self):
                data = home(readonly)
                self.assertTrue(data['listos_entrega']['permitido'])
                self.assertFalse(data['recibir_vehiculo']['permitido'])
                self.assertEqual(data['listos_entrega']['cantidad'], len(listing('listos_entrega', readonly)))
                self.assertEqual(readonly.post('/api/recepciones/', {}, format='json').status_code, 403)

            def test_recepcion_y_superusuario(self):
                for actor in [api, admin]:
                    self.assertTrue(home(actor)['recibir_vehiculo']['permitido'])
                    self.assertTrue(home(actor)['listos_entrega']['permitido'])

            def test_queryset_restringido_se_respeta(self):
                original = OrdenTrabajoViewSet.get_queryset
                with patch.object(OrdenTrabajoViewSet, 'get_queryset', lambda view: original(view).filter(pk__in=[pending.pk, ready.pk])):
                    data = home()
                    self.assertEqual(data['en_curso']['cantidad'], 1)
                    self.assertEqual(data['listos_entrega']['cantidad'], 1)
                    self.assertEqual(len(listing('en_curso')), 1)
                    self.assertEqual(len(listing('listos_entrega')), 1)

            def test_anonimo_escritura_y_filtro_invalido(self):
                self.assertEqual(anonymous.get('/api/inicio/').status_code, 403)
                self.assertEqual(anonymous.get('/api/ordenestrabajo/', {'vista': 'en_curso'}).status_code, 403)
                self.assertEqual(api.post('/api/inicio/', {}, format='json').status_code, 405)
                self.assertEqual(api.get('/api/ordenestrabajo/', {'vista': 'desconocida'}).status_code, 400)
                self.assertEqual(api.get('/api/inicio/')['Cache-Control'], 'no-store')

        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(InicioTests))
        transaction.set_rollback(True)
    preserved = before == [model.objects.count() for model in models]
    print(json.dumps({'test_database_verified': True, 'tests_run': result.testsRun,
                      'passed': result.wasSuccessful(), 'fixtures_rolled_back': preserved}))
    connection.close()
    return 0 if result.wasSuccessful() and preserved else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        print(f'Prueba detenida: {type(exc).__name__}; detalles sensibles omitidos.', file=sys.stderr)
        sys.exit(1)
