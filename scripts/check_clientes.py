#!/usr/bin/env python3
"""Pruebas DRF sobre PostgreSQL aislado: fixtures ficticias y rollback por prueba.

No usa el test runner que crearía otra base ni ejecuta migraciones. La secuencia
de clientes de la copia puede avanzar; los registros ficticios no se conservan.
"""

import json
import logging
import os
import sys
import unittest

from test_db_guard import UnsafeDatabase, test_configuration, verify_destination


def main():
    test_configuration()
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings_test"
    import django
    django.setup()

    from django.contrib.auth.models import User
    from django.core.exceptions import ValidationError
    from django.db import connection, transaction, IntegrityError
    from rest_framework.test import APIClient
    from taller.models import Clientes

    logging.disable(logging.CRITICAL)
    optional = [
        "apellidos", "telefono_alternativo", "correo", "calle_numero",
        "colonia", "municipio", "estado", "codigo_postal",
    ]
    complete = {
        "nombre":"Cliente Ficticio", "apellidos":"Prueba Local",
        "telefono":"5550000000", "telefono_alternativo":"5550000001",
        "correo":"cliente@example.invalid", "calle_numero":"Calle de Prueba 10",
        "colonia":"Colonia Ficticia", "municipio":"Municipio de Prueba",
        "estado":"Estado de Prueba", "codigo_postal":"01234",
    }

    def existing_values():
        verify_destination(connection)
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*), md5(coalesce(jsonb_agg(to_jsonb(c) ORDER BY id_cliente)::text, '[]')) FROM public.clientes c")
            return cursor.fetchone()

    class ClientesIntegrationTests(unittest.TestCase):
        def setUp(self):
            verify_destination(connection)
            self.atomic = transaction.atomic()
            self.atomic.__enter__()
            self.addCleanup(self.rollback)
            self.client = APIClient(HTTP_HOST="localhost")
            # Usuario en memoria: no se crean cuentas ni se utilizan las reales.
            self.client.force_authenticate(user=User(username="verificacion_ficticia", is_active=True))

        def rollback(self):
            transaction.set_rollback(True)
            self.atomic.__exit__(None, None, None)

        def request(self, method, url, data=None):
            # Antes de cada operación, incluso dentro de una transacción activa.
            verify_destination(connection)
            return getattr(self.client, method)(url, data, format="json")

        def create(self, data=None):
            result = self.request("post", "/api/clientes/", complete if data is None else data)
            self.assertEqual(result.status_code, 201)
            return result.json()

        def test_crear_consultar_y_editar_con_domicilio(self):
            created = self.create()
            url = f"/api/clientes/{created['id_cliente']}/"
            result = self.request("get", url)
            self.assertEqual(result.status_code, 200)
            for key, value in complete.items():
                self.assertEqual(result.json()[key], value)
            updated = {**complete,"apellidos":"Apellido Ficticio Editado","calle_numero":"Calle de Prueba 20","codigo_postal":"00123"}
            result = self.request("put", url, updated)
            self.assertEqual(result.status_code, 200)
            result = self.request("get", url).json()
            for key, value in updated.items():
                self.assertEqual(result[key], value)
            self.assertIsInstance(result["codigo_postal"], str)

        def test_payload_anterior_sigue_siendo_valido(self):
            legacy = {"nombre":"Nombre Completo Ficticio Sin Dividir","telefono":"5550000010","correo":None}
            created = self.create(legacy)
            self.assertEqual(created["nombre"], legacy["nombre"])
            for key in optional:
                self.assertIsNone(created[key])
            result = self.request("put", f"/api/clientes/{created['id_cliente']}/", legacy)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json()["nombre"], legacy["nombre"])
            self.assertIsNone(result.json()["apellidos"])

        def test_registro_en_formato_anterior_se_puede_enriquecer(self):
            verify_destination(connection)
            with connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO public.clientes (nombre,telefono,correo) VALUES (%s,%s,%s) RETURNING id_cliente",
                    ["Cliente Histórico Ficticio Completo","5550000011",None],
                )
                client_id = cursor.fetchone()[0]
            url = f"/api/clientes/{client_id}/"
            previous = self.request("get", url).json()
            for key in optional:
                self.assertIsNone(previous[key])
            result = self.request("patch", url, {"apellidos":"Apellido Añadido","codigo_postal":"00234"})
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json()["nombre"], "Cliente Histórico Ficticio Completo")
            self.assertEqual(result.json()["telefono"], "5550000011")
            self.assertEqual(result.json()["codigo_postal"], "00234")
            # Un consumidor anterior que omite campos nuevos no los borra al editar.
            result = self.request("put", url, {key:previous[key] for key in ("nombre","telefono","correo")})
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json()["apellidos"], "Apellido Añadido")
            self.assertEqual(result.json()["codigo_postal"], "00234")

        def test_opcionales_admiten_null_y_cadena_vacia(self):
            created = self.create()
            url = f"/api/clientes/{created['id_cliente']}/"
            for blank in (None, ""):
                with self.subTest(blank=blank):
                    result = self.request("patch", url, {key:blank for key in optional})
                    self.assertEqual(result.status_code, 200)
                    result = self.request("get", url).json()
                    for key in optional:
                        self.assertEqual(result[key], blank)

        def test_api_rechaza_codigos_postales_invalidos(self):
            for value in ("1234","123456","12A45","12 45","１２３４５","١٢٣٤٥","+1234"):
                with self.subTest(postal=value):
                    result = self.request("post", "/api/clientes/", {**complete,"codigo_postal":value})
                    self.assertEqual(result.status_code, 400)
                    self.assertIn("codigo_postal", result.json())

        def test_limites_y_campos_obligatorios(self):
            for key, value in {"apellidos":"x"*101,"telefono_alternativo":"1"*21,"calle_numero":"x"*201,"colonia":"x"*101,"municipio":"x"*101,"estado":"x"*101,"nombre":"","telefono":"","correo":"correo-invalido"}.items():
                with self.subTest(field=key):
                    result = self.request("post", "/api/clientes/", {**complete,key:value})
                    self.assertEqual(result.status_code, 400)
                    self.assertIn(key, result.json())

        def test_postgresql_rechaza_codigo_invalido_sin_la_api(self):
            created = self.create()
            for value in ("12A45","1234","１２３４５"):
                with self.subTest(postal=value):
                    with self.assertRaises(IntegrityError):
                        with transaction.atomic():
                            verify_destination(connection)
                            with connection.cursor() as cursor:
                                cursor.execute("UPDATE public.clientes SET codigo_postal=%s WHERE id_cliente=%s",[value,created["id_cliente"]])
                    self.assertEqual(self.request("get",f"/api/clientes/{created['id_cliente']}/").json()["codigo_postal"],"01234")

        def test_modelo_valida_codigo_postal(self):
            self.assertFalse(Clientes._meta.managed)
            customer = Clientes(**complete)
            customer.full_clean()
            self.assertEqual(customer.codigo_postal,"01234")
            customer.codigo_postal="12A45"
            with self.assertRaises(ValidationError):
                customer.full_clean()

    before = existing_values()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ClientesIntegrationTests)
    try:
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        preserved = existing_values() == before
        print(json.dumps({"database":verify_destination(connection),"tests_run":result.testsRun,"passed":result.wasSuccessful(),"existing_client_records_preserved":preserved,"fictitious_records_rolled_back":preserved,"original_database_connected":False},ensure_ascii=False))
        return 0 if result.wasSuccessful() and preserved else 1
    finally:
        connection.close()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        detail = str(exc) if isinstance(exc,UnsafeDatabase) else f"{type(exc).__name__}; SQLSTATE={getattr(exc,'sqlstate',None)}; detalles sensibles omitidos"
        print(f"Pruebas detenidas: {detail}",file=sys.stderr)
        sys.exit(1)
