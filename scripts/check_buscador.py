#!/usr/bin/env python3
"""Búsqueda real en PostgreSQL de pruebas; fixtures ficticios con rollback."""
import json
import logging
import os
import sys
import unittest
import uuid
from unittest.mock import patch

from test_db_guard import test_configuration, verify_destination


def main():
    test_configuration()
    os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings_test'
    import django
    django.setup()
    from django.contrib.auth.models import Group, User, Permission
    from django.db import connection, transaction
    from django.utils import timezone
    from rest_framework.test import APIClient
    from taller.models import Clientes, Vehiculos, Ordenestrabajo, Recepciones
    from taller.views import OrdenTrabajoViewSet, VehiculoViewSet

    logging.disable(logging.CRITICAL)
    verify_destination(connection)
    tracked = [User, Clientes, Vehiculos, Ordenestrabajo, Recepciones]
    before = [model.objects.count() for model in tracked]
    with transaction.atomic():
        verify_destination(connection)
        token = uuid.uuid4().hex[:5].upper()
        receiver = User.objects.create_user(username='busca_recepcion_' + token, password=None)
        receiver.groups.add(Group.objects.get(name='Recepción'))
        limited = User.objects.create_user(username='busca_cobros_' + token, password=None)
        limited.user_permissions.add(Permission.objects.get(content_type__app_label='taller', codename='view_pagos'))
        customer = Clientes.objects.create(nombre='Cliente Ficticio Buscador', telefono='5550000000')
        car = Vehiculos.objects.create(id_cliente=customer, placas=f'BG-{token}-42', marca='Ficticia', modelo='Búsqueda', anio=2024)

        def client(actor):
            api = APIClient(HTTP_HOST='localhost')
            if actor:
                api.force_authenticate(user=actor)
            return api

        api, restricted, anonymous = client(receiver), client(limited), client(None)
        created = api.post('/api/recepciones/', {'id_vehiculo': car.pk, 'entregado_por': 'Persona Ficticia',
            'motivo': 'Prueba ficticia de búsqueda', 'kilometraje': 0, 'combustible': '1/2'}, format='json')
        assert created.status_code == 201, 'No se pudo preparar la recepción ficticia.'
        order = Ordenestrabajo.objects.get(pk=created.json()['id_orden'])
        folio = created.json()['folio']
        for index in range(11):
            other = Vehiculos.objects.create(id_cliente=customer, placas=f'BG{token}42{index}', marca='Ficticia', modelo='Otra', anio=2023)
            Ordenestrabajo.objects.create(id_vehiculo=other, fecha=timezone.localdate(), motivo='Ficticio', estado='Pendiente')

        def search(query, actor=api):
            response = actor.get('/api/buscar/', {'q': query})
            assert response.status_code == 200, 'La búsqueda no respondió correctamente.'
            return response.json()['resultados']

        class SearchTests(unittest.TestCase):
            def test_placa_parcial(self):
                results = search(token.lower())
                self.assertEqual(len(results), 8)
                self.assertTrue(all(token in item['placas'].replace('-', '').upper() for item in results))

            def test_guiones_espacios_mayusculas_y_prioridad(self):
                for query in [car.placas.lower(), f' bg {token.lower()} - 42 ', f'BG{token}42']:
                    results = search(query)
                    self.assertEqual(results[0]['id'], order.pk)
                    self.assertEqual(results[0]['tipo'], 'orden')
                    self.assertEqual(results[1]['id'], car.pk)
                    self.assertEqual(results[1]['tipo'], 'vehiculo')
                    self.assertEqual(results[0]['folio_recepcion'], folio)

            def test_folios_exactos_visibles(self):
                for query in [f'#{order.pk}', f'Orden #{order.pk}', str(order.pk), folio.lower()]:
                    self.assertEqual(search(query)[0]['id'], order.pk)

            def test_abrir_orden_y_consultar_ordenes_vehiculo(self):
                result = search(folio)[0]
                response = api.get(f"/api/ordenestrabajo/{result['id']}/")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()['id_vehiculo'], car.pk)
                response = api.get('/api/ordenestrabajo/', {'id_vehiculo': car.pk})
                self.assertEqual(response.status_code, 200)
                self.assertEqual([row['id_orden'] for row in response.json()], [order.pk])

            def test_cuenta_limitada_no_expone_ni_busca_folio_recepcion(self):
                self.assertFalse(limited.has_perm('taller.view_recepciones'))
                results = search(car.placas, restricted)
                self.assertTrue(results)
                self.assertTrue(all(row['folio_recepcion'] is None for row in results))
                self.assertEqual(search(folio, restricted), [])
                self.assertEqual(restricted.get(f'/api/ordenestrabajo/{order.pk}/recepcion/').status_code, 403)
                # Los recursos básicos siguen siendo consultables según su API actual.
                self.assertEqual(restricted.get(f'/api/ordenestrabajo/{order.pk}/').status_code, 200)

            def test_reutiliza_filtros_del_recurso(self):
                original_orders = OrdenTrabajoViewSet.get_queryset
                original_vehicles = VehiculoViewSet.get_queryset
                with patch.object(OrdenTrabajoViewSet, 'get_queryset', lambda view: original_orders(view).exclude(pk=order.pk)), \
                     patch.object(VehiculoViewSet, 'get_queryset', lambda view: original_vehicles(view).exclude(pk=car.pk)):
                    results = search(car.placas)
                    self.assertFalse(any(row['tipo'] == 'orden' and row['id'] == order.pk for row in results))
                    self.assertFalse(any(row['tipo'] == 'vehiculo' and row['id'] == car.pk for row in results))

            def test_sin_sesion_y_metodo_escritura(self):
                self.assertEqual(anonymous.get('/api/buscar/', {'q': token}).status_code, 403)
                self.assertEqual(api.post('/api/buscar/', {'q': token}, format='json').status_code, 405)

            def test_vacio_sin_resultados_limites_y_filtros_invalidos(self):
                for query in ['', '  ', '---', 'ZZ' + uuid.uuid4().hex]:
                    self.assertEqual(search(query), [])
                self.assertEqual(api.get('/api/buscar/', {'q': 'x' * 65}).status_code, 400)
                for value in ['abc', '-1', '999999999999999', '0']:
                    self.assertEqual(api.get('/api/ordenestrabajo/', {'id_vehiculo': value}).status_code, 400)
                self.assertEqual(api.get('/api/buscar/', {'q': token})['Cache-Control'], 'no-store')

        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(SearchTests))
        transaction.set_rollback(True)
    preserved = before == [model.objects.count() for model in tracked]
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
