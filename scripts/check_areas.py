#!/usr/bin/env python3
"""Áreas y ubicaciones en .env.pruebas: fixtures ficticias y carreras reales."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch
import uuid

from test_db_guard import test_configuration, verify_destination
from ciclo_test_helpers import finish,cancel


def main():
    test_configuration()
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings_test"
    import django
    django.setup()
    from django.conf import settings
    from django.contrib.auth.models import User, Group, Permission
    from django.core.files.storage import storages
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.db import connection, connections, transaction, IntegrityError
    from django.test import override_settings
    from django.utils import timezone
    from rest_framework.test import APIClient
    from psycopg import sql
    from PIL import Image
    from taller.models import AreasTaller, UbicacionesVehiculo, MovimientosVehiculo, Clientes, Vehiculos, Mecanicos, Ordenestrabajo, Recepciones, FotosRecepcion
    from taller.ubicacion_service import register_movement, lock_yard
    logging.disable(logging.CRITICAL)

    def snapshot():
        verify_destination(connection)
        result = {}
        for name in ["clientes","vehiculos","mecanicos","ordenestrabajo","recepciones","fotosrecepcion","areastaller","ubicacionesvehiculo","movimientosvehiculo","auth_user","auth_user_groups","auth_user_user_permissions","pagos","refaccionesorden","detallecompra"]:
            with connection.cursor() as c:
                c.execute(sql.SQL("SELECT count(*),md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text)::text,'[]')) FROM {} t").format(sql.Identifier(name)))
                result[name] = c.fetchone()
        return result

    def make_fixtures():
        verify_destination(connection)
        nonce = uuid.uuid4().hex[:9]
        user = User.objects.create_user(username="areas_fict_"+nonce,password=None)
        user.groups.add(Group.objects.get(name="Recepción"))
        customer = Clientes.objects.create(nombre="Cliente Ficticio Áreas",telefono="5550000000")
        vehicles = [Vehiculos.objects.create(id_cliente=customer,placas="A"+str(i)+nonce,marca="Ficticia",modelo="Prueba",anio=2020) for i in range(2)]
        orders = [Ordenestrabajo.objects.create(id_vehiculo=v,id_mecanico=None,fecha=timezone.localdate(),motivo="Orden ficticia de prueba",estado="Pendiente") for v in vehicles]
        return user,customer,vehicles,orders,nonce

    def fake_photo():
        out = BytesIO()
        with Image.new("RGB",(8,8),"blue") as image:image.save(out,format="PNG")
        return SimpleUploadedFile("ficticia.png",out.getvalue(),content_type="image/png")

    class AreaTests(unittest.TestCase):
        def setUp(self):
            verify_destination(connection)
            self.atomic = transaction.atomic(); self.atomic.__enter__()
            self.addCleanup(self.rollback)
            self.tmp = TemporaryDirectory(prefix="taller-areas-"); self.addCleanup(self.tmp.cleanup)
            root = Path(self.tmp.name)/"media"
            aliases = dict(settings.STORAGES); aliases["recepciones"]={"BACKEND":"taller.recepcion_storage.PrivateReceptionStorage"}
            override = override_settings(RECEPCIONES_PRIVATE_ROOT=root,RECEPCIONES_OPERATIONS_ROOT=root/"operations",STORAGES=aliases)
            override.enable(); self.addCleanup(override.disable)
            self.user,self.customer,self.vehicles,self.orders,self.nonce = make_fixtures()
            self.client = APIClient(HTTP_HOST="localhost"); self.client.force_authenticate(user=self.user)

        def rollback(self):
            transaction.set_rollback(True); self.atomic.__exit__(None,None,None)

        def request(self, method, path, data=None, format="json"):
            verify_destination(connection)
            return getattr(self.client,method)(path,data,format=format)

        def area(self, label="A",capacidad=1,activo=True):
            response = self.request("post","/api/areas/",{"nombre":f"Área Ficticia {label} {self.nonce}","capacidad":capacidad,"activo":activo})
            self.assertEqual(response.status_code,201)
            return response.json()

        def move(self, order=None, area=None, action="mover", **extra):
            return self.request("post",f"/api/ordenestrabajo/{(order or self.orders[0]).pk}/mover/",{"accion":action,"id_area":area,"observacion":"Movimiento ficticio",**extra})

        def receive(self, vehicle=None,area=None,files=None):
            payload = {"id_vehiculo":(vehicle or self.vehicles[0]).pk,"entregado_por":"Persona Ficticia","motivo":"Ingreso ficticio","kilometraje":0,"combustible":"vacio"}
            if area is not None:payload["id_area"]=area
            if files is not None:payload["fotos"]=files
            return self.request("post","/api/recepciones/",payload,"multipart" if files is not None else "json")

        def test_catalogo_validaciones_y_nombres_unicos(self):
            area = self.area()
            self.assertEqual((area["ocupacion"],area["disponibles"],area["vehiculos"]),(0,1,[]))
            duplicate = self.request("post","/api/areas/",{"nombre":"  "+area["nombre"].lower()+"  ","capacidad":2})
            self.assertEqual(duplicate.status_code,400)
            for value in [0,-1,1.5,2147483648]:
                self.assertEqual(self.request("post","/api/areas/",{"nombre":"Ficticia inválida","capacidad":value}).status_code,400)
            self.assertEqual(self.request("post","/api/areas/",{"nombre":" ","capacidad":1}).status_code,400)
            changed = self.request("patch",f"/api/areas/{area['id_area']}/",{"descripcion":"Descripción ficticia","capacidad":3,"activo":False})
            self.assertEqual(changed.status_code,200)
            self.assertEqual(changed.json()["disponibles"],0)
            self.assertEqual(self.request("patch",f"/api/areas/{area['id_area']}/",{"activo":True}).status_code,200)

        def test_recepcion_con_area_y_datos_de_vehiculo_presentes(self):
            area = self.area()
            response = self.receive(area=area["id_area"])
            self.assertEqual(response.status_code,201)
            order_id = response.json()["id_orden"]
            current = UbicacionesVehiculo.objects.get(id_orden_id=order_id)
            self.assertEqual(current.id_area_id,area["id_area"])
            self.assertEqual(MovimientosVehiculo.objects.get(id_orden_id=order_id).tipo,"ingreso")
            detail = self.request("get",f"/api/areas/{area['id_area']}/").json()
            self.assertEqual((detail["ocupacion"],detail["disponibles"]),(1,0))
            present = detail["vehiculos"][0]
            self.assertEqual(present["placas"],self.vehicles[0].placas)
            self.assertEqual(present["cliente_nombre"],self.customer.nombre)
            self.assertEqual(present["id_orden"],order_id)
            self.assertEqual(present["estado"],"Pendiente")
            self.assertIsNone(present["mecanico_nombre"])

        def test_recepcion_sin_area_registra_presencia_sin_inventar_catalogo(self):
            before = AreasTaller.objects.count()
            response = self.receive()
            self.assertEqual(response.status_code,201)
            order_id = response.json()["id_orden"]
            data = self.request("get",f"/api/ordenestrabajo/{order_id}/ubicacion/").json()
            self.assertEqual(data["situacion"],"en_taller")
            self.assertIsNone(data["area_actual"])
            self.assertEqual(data["historial"][0]["tipo"],"ingreso")
            self.assertEqual(AreasTaller.objects.count(),before)
            self.assertIn(order_id,[x["id_orden"] for x in self.request("get","/api/areas/sin-asignar/").json()])

        def test_tablero_coherente_separa_area_y_sin_asignar(self):
            area = self.area()
            self.move(area=area["id_area"])
            self.move(order=self.orders[1],action="sin_asignar")
            response = self.request("get","/api/areas/tablero/")
            self.assertEqual(response.status_code,200)
            data = response.json()
            placed = [item["id_vehiculo"] for row in data["areas"] for item in row["vehiculos"]]
            unassigned = [item["id_vehiculo"] for item in data["sin_asignar"]]
            self.assertIn(self.vehicles[0].pk,placed)
            self.assertIn(self.vehicles[1].pk,unassigned)
            self.assertFalse(set(placed)&set(unassigned))

        def test_recepcion_llena_o_inactiva_revierte_toda_la_operacion(self):
            full = self.area(); inactive = self.area("Inactiva",activo=False)
            self.assertEqual(self.move(area=full["id_area"]).status_code,201)
            before = (Ordenestrabajo.objects.count(),Recepciones.objects.count(),FotosRecepcion.objects.count(),MovimientosVehiculo.objects.count())
            for area_id in [full["id_area"],inactive["id_area"]]:
                response = self.receive(vehicle=self.vehicles[1],area=area_id,files=[fake_photo()])
                self.assertEqual(response.status_code,409)
                self.assertEqual((Ordenestrabajo.objects.count(),Recepciones.objects.count(),FotosRecepcion.objects.count(),MovimientosVehiculo.objects.count()),before)

        def test_traslado_origen_destino_usuario_y_fecha_del_servidor(self):
            a,b = self.area(),self.area("B")
            self.move(area=a["id_area"])
            response = self.move(area=b["id_area"],usuario=0,fecha="1900-01-01",origen=999999)
            self.assertEqual(response.status_code,201)
            event = response.json()["historial"][0]
            self.assertEqual((event["origen"],event["destino"],event["usuario"]),(a["id_area"],b["id_area"],self.user.pk))
            self.assertFalse(event["fecha"].startswith("1900"))
            self.assertEqual(self.request("get",f"/api/areas/{a['id_area']}/").json()["ocupacion"],0)
            self.assertEqual(self.request("get",f"/api/areas/{b['id_area']}/").json()["ocupacion"],1)

        def test_sin_asignar_libera_area_pero_conserva_presencia(self):
            area = self.area(); self.move(area=area["id_area"])
            response = self.move(action="sin_asignar")
            self.assertEqual(response.status_code,201)
            self.assertEqual(response.json()["situacion"],"en_taller")
            self.assertIsNone(response.json()["area_actual"])
            self.assertEqual(response.json()["historial"][0]["tipo"],"sin_asignar")
            self.assertEqual(self.request("get",f"/api/areas/{area['id_area']}/").json()["ocupacion"],0)

        def test_terminada_y_cancelada_no_liberan_lugar_salida_si(self):
            area = self.area(); self.move(area=area["id_area"])
            mechanic=Mecanicos.objects.create(nombre='Mecánico Ficticio Áreas',telefono='5550000001',especialidad='Pruebas')
            self.assertEqual(self.request('post',f'/api/ordenestrabajo/{self.orders[0].pk}/asignar-mecanico/',{'id_mecanico':mechanic.pk}).status_code,200)
            self.assertEqual(finish(self.client,self.orders[0].pk).status_code,201)
            self.assertEqual(self.request("get",f"/api/areas/{area['id_area']}/").json()["ocupacion"],1)
            response = self.move(action="salida")
            self.assertEqual(response.status_code,201)
            self.assertEqual(response.json()["situacion"],"fuera")
            self.assertEqual(response.json()["orden"]["estado"],"Terminada")
            self.assertFalse(UbicacionesVehiculo.objects.filter(id_orden=self.orders[0]).exists())
            self.assertEqual(self.request("get",f"/api/areas/{area['id_area']}/").json()["disponibles"],1)
            self.assertEqual(self.move(action="salida").status_code,409)
            self.assertEqual(self.move(area=area["id_area"]).json()["historial"][0]["tipo"],"ingreso")
            # La cancelación se verifica en otra orden abierta, sin reabrir la terminada.
            self.assertEqual(cancel(self.client,self.orders[1].pk).status_code,201)

        def test_orden_anterior_sigue_sin_asignacion_ni_historial(self):
            before = MovimientosVehiculo.objects.count()
            data = self.request("get",f"/api/ordenestrabajo/{self.orders[0].pk}/ubicacion/").json()
            self.assertEqual((data["situacion"],data["area_actual"],data["historial"]),("sin_registro",None,[]))
            self.assertEqual(MovimientosVehiculo.objects.count(),before)
            self.assertEqual(self.move(action="salida").status_code,201)
            event = MovimientosVehiculo.objects.get(id_orden=self.orders[0])
            self.assertEqual((event.tipo,event.origen_id,event.destino_id),("salida",None,None))

        def test_mismo_vehiculo_no_ocupa_dos_ordenes(self):
            a,b = self.area(),self.area("B")
            self.move(area=a["id_area"])
            verify_destination(connection)
            duplicate = Ordenestrabajo.objects.create(id_vehiculo=self.vehicles[0],id_mecanico=None,fecha=timezone.localdate(),motivo="Orden duplicada ficticia",estado="Pendiente")
            self.assertEqual(self.move(order=duplicate,area=b["id_area"]).status_code,409)
            self.assertEqual(self.move(order=duplicate,action="salida").status_code,409)
            self.assertEqual(UbicacionesVehiculo.objects.filter(id_vehiculo=self.vehicles[0]).count(),1)
            before = Recepciones.objects.count()
            self.assertEqual(self.receive().status_code,409)
            self.assertEqual(Recepciones.objects.count(),before)

        def test_no_desactivar_ocupada_ni_reducir_capacidad_ni_borrar_historial(self):
            area = self.area(capacidad=2)
            self.move(area=area["id_area"]); self.move(order=self.orders[1],area=area["id_area"])
            url = f"/api/areas/{area['id_area']}/"
            self.assertEqual(self.request("patch",url,{"activo":False}).status_code,409)
            self.assertEqual(self.request("patch",url,{"capacidad":1}).status_code,409)
            self.assertEqual(self.request("delete",url).status_code,409)
            self.move(action="salida"); self.move(order=self.orders[1],action="salida")
            self.assertEqual(self.request("patch",url,{"activo":False}).status_code,200)
            self.assertEqual(self.request("delete",url).status_code,409)
            unused = self.area("Sin uso")
            self.assertEqual(self.request("delete",f"/api/areas/{unused['id_area']}/").status_code,204)

        def test_api_y_sql_conservan_vehiculo_con_historial(self):
            area = self.area(); self.move(area=area["id_area"]); self.move(action="salida")
            self.assertEqual(self.request("patch",f"/api/ordenestrabajo/{self.orders[0].pk}/",{"id_vehiculo":self.vehicles[1].pk}).status_code,409)
            with self.assertRaises(IntegrityError):
                with transaction.atomic():
                    verify_destination(connection)
                    Ordenestrabajo.objects.filter(pk=self.orders[0].pk).update(id_vehiculo=self.vehicles[1])

        def test_base_de_datos_tambien_rechaza_sobrecupo_y_area_inactiva(self):
            full = self.area(); inactive = self.area("Inactiva",activo=False)
            self.move(area=full["id_area"])
            for area_id in [full["id_area"],inactive["id_area"]]:
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        verify_destination(connection)
                        UbicacionesVehiculo.objects.create(id_vehiculo=self.vehicles[1],id_orden=self.orders[1],id_area_id=area_id)
            with self.assertRaises(IntegrityError):
                with transaction.atomic():
                    verify_destination(connection)
                    UbicacionesVehiculo.objects.create(id_vehiculo=self.vehicles[1],id_orden=self.orders[0],id_area=None)

        def test_permisos_servidor_y_superusuario(self):
            area = self.area()
            verify_destination(connection)
            denied = User.objects.create_user(username="sin_perm_"+self.nonce,password=None)
            reader = User.objects.create_user(username="lector_"+self.nonce,password=None)
            reader.user_permissions.add(Permission.objects.get(content_type__app_label="taller",codename="view_recepciones"))
            for actor in [None,denied]:
                self.client.force_authenticate(user=actor)
                self.assertEqual(self.request("get","/api/areas/").status_code,403)
                self.assertEqual(self.request("get","/api/areas/tablero/").status_code,403)
                self.assertEqual(self.request("get",f"/api/ordenestrabajo/{self.orders[0].pk}/ubicacion/").status_code,403)
                self.assertEqual(self.move(area=area["id_area"]).status_code,403)
                self.assertEqual(self.request("patch",f"/api/areas/{area['id_area']}/",{"activo":False}).status_code,403)
            self.client.force_authenticate(user=reader)
            self.assertEqual(self.request("get","/api/areas/").status_code,200)
            self.assertEqual(self.request("get","/api/areas/tablero/").status_code,200)
            self.assertEqual(self.move(area=area["id_area"]).status_code,403)
            verify_destination(connection)
            admin = User.objects.create_user(username="admin_fict_"+self.nonce,password=None,is_superuser=True,is_staff=True)
            self.client.force_authenticate(user=admin)
            self.assertEqual(self.move(area=area["id_area"]).status_code,201)

        def test_fallo_de_fotos_revierte_tambien_area_y_movimiento(self):
            area = self.area()
            before = (Recepciones.objects.count(),Ordenestrabajo.objects.count(),UbicacionesVehiculo.objects.count(),MovimientosVehiculo.objects.count())
            with patch.object(storages["recepciones"],"save",side_effect=OSError("fallo ficticio")):
                response = self.receive(area=area["id_area"],files=[fake_photo()])
            self.assertEqual(response.status_code,503)
            self.assertEqual((Recepciones.objects.count(),Ordenestrabajo.objects.count(),UbicacionesVehiculo.objects.count(),MovimientosVehiculo.objects.count()),before)
            self.assertEqual(self.request("get",f"/api/areas/{area['id_area']}/").json()["disponibles"],1)

        def test_movimientos_invalidos_no_escriben_historial(self):
            before = MovimientosVehiculo.objects.count()
            for data in [{"accion":"mover"},{"accion":"mover","id_area":-1},{"accion":"salida","id_area":1},{"accion":"desconocida"}]:
                self.assertEqual(self.request("post",f"/api/ordenestrabajo/{self.orders[0].pk}/mover/",data).status_code,400)
            self.assertEqual(MovimientosVehiculo.objects.count(),before)
            self.assertFalse(AreasTaller._meta.managed or UbicacionesVehiculo._meta.managed or MovimientosVehiculo._meta.managed)

    @contextmanager
    def committed_fixtures(same_vehicle=False, initial_occupant=False):
        with transaction.atomic():
            lock_yard()
            user,customer,vehicles,orders,nonce = make_fixtures()
            if same_vehicle:
                orders[1].id_vehiculo=vehicles[0]; orders[1].save()
            areas = [AreasTaller.objects.create(nombre=f"Área Ficticia Carrera {i} {nonce}",capacidad=2 if initial_occupant else 1) for i in range(2)]
            if initial_occupant:register_movement(orders[0].pk,user,"mover",areas[0].pk)
        try:
            yield user,orders,areas
        finally:
            with transaction.atomic():
                lock_yard()
                UbicacionesVehiculo.objects.filter(id_orden__in=orders).delete()
                MovimientosVehiculo.objects.filter(id_orden__in=orders).delete()
                for order in orders:order.delete()
                for area in areas:area.delete()
                for vehicle in vehicles:vehicle.delete()
                customer.delete(); user.delete()

    class ConcurrencyTests(unittest.TestCase):
        def race(self,user,operations):
            barrier = Barrier(2)
            def run(operation):
                try:
                    verify_destination(connections["default"])
                    with connections["default"].cursor() as cursor:
                        cursor.execute("SET lock_timeout='5s'")
                        cursor.execute("SET statement_timeout='10s'")
                    actor = User.objects.get(pk=user.pk)
                    client = APIClient(HTTP_HOST="localhost"); client.force_authenticate(user=actor)
                    barrier.wait(timeout=8)
                    method,path,data = operation
                    return getattr(client,method)(path,data,format="json").status_code
                finally:
                    connections["default"].close()
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(run,operation) for operation in operations]
                return [future.result(timeout=20) for future in futures]

        def test_dos_solicitudes_para_el_ultimo_lugar(self):
            with committed_fixtures() as (user,orders,areas):
                results = self.race(user,[("post",f"/api/ordenestrabajo/{order.pk}/mover/",{"accion":"mover","id_area":areas[0].pk}) for order in orders])
                self.assertEqual(sorted(results),[201,409])
                self.assertEqual(UbicacionesVehiculo.objects.filter(id_area=areas[0]).count(),1)
                self.assertEqual(MovimientosVehiculo.objects.filter(id_orden__in=orders).count(),1)

        def test_mismo_vehiculo_dos_ordenes_concurrentes(self):
            with committed_fixtures(same_vehicle=True) as (user,orders,areas):
                results = self.race(user,[("post",f"/api/ordenestrabajo/{order.pk}/mover/",{"accion":"mover","id_area":area.pk}) for order,area in zip(orders,areas)])
                self.assertEqual(sorted(results),[201,409])
                self.assertEqual(UbicacionesVehiculo.objects.filter(id_orden__in=orders).count(),1)

        def test_desactivar_y_ocupar_no_dejan_area_inactiva_ocupada(self):
            with committed_fixtures() as (user,orders,areas):
                results = self.race(user,[("post",f"/api/ordenestrabajo/{orders[0].pk}/mover/",{"accion":"mover","id_area":areas[0].pk}),("patch",f"/api/areas/{areas[0].pk}/",{"activo":False})])
                self.assertIn(results,[[201,409],[409,200]])
                areas[0].refresh_from_db()
                occupied = UbicacionesVehiculo.objects.filter(id_area=areas[0]).count()
                self.assertTrue(areas[0].activo or occupied==0)

        def test_reducir_cupo_y_ocupar_ultimo_lugar(self):
            with committed_fixtures(initial_occupant=True) as (user,orders,areas):
                results = self.race(user,[("post",f"/api/ordenestrabajo/{orders[1].pk}/mover/",{"accion":"mover","id_area":areas[0].pk}),("patch",f"/api/areas/{areas[0].pk}/",{"capacidad":1})])
                self.assertIn(results,[[201,409],[409,200]])
                areas[0].refresh_from_db()
                self.assertLessEqual(UbicacionesVehiculo.objects.filter(id_area=areas[0]).count(),areas[0].capacidad)

    before = snapshot()
    try:
        suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(AreaTests),unittest.defaultTestLoader.loadTestsFromTestCase(ConcurrencyTests)])
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        preserved = snapshot()==before
        print(json.dumps({"database":verify_destination(connection),"tests_run":result.testsRun,"passed":result.wasSuccessful(),"existing_records_preserved":preserved,"concurrency_uses_separate_connections":True,"fictitious_areas_orders_users_removed":preserved},ensure_ascii=False))
        return 0 if result.wasSuccessful() and preserved else 1
    finally:
        connections.close_all()


if __name__ == "__main__":
    try:sys.exit(main())
    except Exception as exc:
        print(f"Pruebas detenidas: {type(exc).__name__}; detalles sensibles omitidos.",file=sys.stderr)
        sys.exit(1)
