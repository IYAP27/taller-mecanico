#!/usr/bin/env python3
"""Integración real en .env.pruebas; filas ficticias con rollback y fotos en /tmp."""
from io import BytesIO, StringIO
import json
import logging
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from test_db_guard import test_configuration, verify_destination


def main():
    test_configuration()
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings_test"
    import django
    django.setup()
    from PIL import Image
    from django.conf import settings
    from django.contrib.auth.models import User, Group, Permission
    from django.core.exceptions import SuspiciousFileOperation
    from django.core.files.base import ContentFile
    from django.core.files.storage import storages
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.core.management import call_command
    from django.db import connection, transaction, IntegrityError, close_old_connections
    from django.core.signals import request_finished
    from django.test import override_settings
    from rest_framework.test import APIClient
    from taller.models import Clientes, Vehiculos, Mecanicos, Ordenestrabajo, Recepciones, FotosRecepcion
    from taller.recepcion_files import recover_journal
    from taller.ubicacion_service import register_movement
    from taller.recepcion_uploads import MAX_BYTES

    logging.disable(logging.CRITICAL)

    def close_stream(response):
        # Como el test client de Django: no cerrar la conexión de la transacción
        # de fixtures al cerrar una respuesta de archivo manualmente.
        request_finished.disconnect(close_old_connections)
        try:
            response.close()
        finally:
            request_finished.connect(close_old_connections)

    def photo(fmt="PNG", name="seleccion.png", data=None):
        if data is None:
            out = BytesIO()
            image = Image.new("RGB", (16,12), "blue")
            if fmt == "JPEG":
                exif = Image.Exif()
                exif[0x010e] = "metadatos ficticios que deben eliminarse"
                image.save(out, format=fmt, exif=exif)
            else:
                image.save(out, format=fmt)
            image.close()
            data = out.getvalue()
        return SimpleUploadedFile(name, data, content_type={"PNG":"image/png","JPEG":"image/jpeg","WEBP":"image/webp"}[fmt])

    def snapshot():
        verify_destination(connection)
        result = {}
        for table in ["clientes","vehiculos","mecanicos","ordenestrabajo","recepciones","fotosrecepcion","pagos","refaccionesorden","detallecompra","auth_user","auth_user_groups","auth_user_user_permissions","areastaller","ubicacionesvehiculo","movimientosvehiculo"]:
            with connection.cursor() as cursor:
                from psycopg import sql
                cursor.execute(sql.SQL("SELECT count(*),md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text)::text,'[]')) FROM {} t").format(sql.Identifier(table)))
                result[table] = cursor.fetchone()
        return result

    class ReceptionTests(unittest.TestCase):
        def setUp(self):
            verify_destination(connection)
            self.atomic = transaction.atomic()
            self.atomic.__enter__()
            self.addCleanup(self.rollback)
            self.tmp = TemporaryDirectory(prefix="taller-recepcion-")
            self.addCleanup(self.tmp.cleanup)
            self.root = Path(self.tmp.name) / "media"
            aliases = dict(settings.STORAGES)
            aliases["recepciones"] = {"BACKEND":"taller.recepcion_storage.PrivateReceptionStorage"}
            self.override = override_settings(
                RECEPCIONES_PRIVATE_ROOT=self.root,
                RECEPCIONES_OPERATIONS_ROOT=self.root / "operations", STORAGES=aliases,
            )
            self.override.enable()
            self.addCleanup(self.override.disable)
            verify_destination(connection)
            self.user = User.objects.create_user(username="receptor_ficticio", password=None)
            self.user.groups.add(Group.objects.get(name="Recepción"))
            self.no_permission = User.objects.create_user(username="sin_permiso_ficticio", password=None)
            self.customer = Clientes.objects.create(nombre="Cliente Ficticio Recepción", telefono="5550000000")
            self.vehicle = Vehiculos.objects.create(id_cliente=self.customer, placas="FICT-RECEP", marca="Ficticia", modelo="Prueba", anio=2020)
            self.mechanic = Mecanicos.objects.create(nombre="Mecánico Ficticio", especialidad="Pruebas", telefono="5550000001")
            self.client = APIClient(HTTP_HOST="localhost")
            self.client.force_authenticate(user=self.user)
            self.payload = {"id_vehiculo":self.vehicle.pk,"entregado_por":"Persona Ficticia","motivo":"Falla ficticia de prueba","kilometraje":12345,"combustible":"1/2"}

        def rollback(self):
            transaction.set_rollback(True)
            self.atomic.__exit__(None,None,None)

        def request(self, method, url, data=None, format="json"):
            verify_destination(connection)
            return getattr(self.client,method)(url,data,format=format)

        def create(self, files=None, extra=None):
            data = {**self.payload,**(extra or {})}
            if files is not None:
                data.update(fotos=files, fotos_descripciones=json.dumps(["Foto ficticia"] * len(files)))
            response = self.request("post","/api/recepciones/",data,"multipart" if files is not None else "json")
            self.assertEqual(response.status_code,201)
            return response.json()

        def file_paths(self):
            return list((self.root / "recepciones").rglob("*.*"))

        def counts(self):
            return (Ordenestrabajo.objects.count(),Recepciones.objects.count(),FotosRecepcion.objects.count())

        def test_crear_y_consultar_sin_mecanico_ni_datos_duplicados(self):
            data = self.create(extra={"folio":"NO-CONFIABLE","usuario_recibe":self.no_permission.pk,"fecha_ingreso":"1900-01-01T00:00:00Z"})
            reception = Recepciones.objects.get(pk=data["id_recepcion"])
            self.assertEqual(reception.usuario_recibe_id,self.user.pk)
            self.assertRegex(data["folio"],r"^REC-[0-9]{8,10}$")
            self.assertFalse(data["fecha_ingreso"].startswith("1900"))
            self.assertIsNone(reception.id_orden.id_mecanico_id)
            self.assertEqual(reception.id_orden.estado,"Pendiente")
            self.assertEqual(reception.id_orden.id_vehiculo_id,self.vehicle.pk)
            self.assertEqual(reception.id_orden.motivo,self.payload["motivo"])
            self.assertNotIn("id_vehiculo",[f.name for f in Recepciones._meta.fields])
            detail = self.request("get",f"/api/ordenestrabajo/{data['id_orden']}/recepcion/")
            self.assertEqual(detail.status_code,200)
            self.assertEqual(detail.json()["recepcion"]["folio"],data["folio"])
            register_movement(data["id_orden"],self.user,"salida")
            second = self.create()
            self.assertNotEqual(second["folio"],data["folio"])
            self.assertFalse(Recepciones._meta.managed)
            self.assertFalse(FotosRecepcion._meta.managed)

        def test_imagenes_reales_jpeg_png_webp_y_contenido_privado(self):
            data = self.create([photo("JPEG",name="../../original.jpg"),photo(),photo("WEBP",name="seleccion.webp")])
            self.assertEqual(len(data["fotos"]),3)
            for item in data["fotos"]:
                row = FotosRecepcion.objects.get(pk=item["id_foto"])
                self.assertRegex(row.clave,r"^recepciones/[0-9]+/[0-9a-f]{32}\.(jpg|png|webp)$")
                self.assertNotIn("clave",item)
                response = self.request("get",item["contenido_url"])
                self.assertEqual(response.status_code,200)
                self.assertEqual(response["Cache-Control"],"private, no-store")
                self.assertEqual(response["X-Content-Type-Options"],"nosniff")
                raw = b"".join(response.streaming_content)
                close_stream(response)
                with Image.open(BytesIO(raw)) as decoded:
                    self.assertEqual(decoded.size,(16,12))
                    self.assertFalse(decoded.getexif())

        def test_diez_fotos_y_descripciones_opcionales(self):
            data = self.create([photo(name=f"foto-{i}.png") for i in range(10)])
            self.assertEqual(len(data["fotos"]),10)
            self.assertEqual(len(self.file_paths()),10)
            self.assertEqual(len({row["id_foto"] for row in data["fotos"]}),10)

        def test_orden_anterior_no_recibe_recepcion_ficticia_y_puede_asignarse(self):
            verify_destination(connection)
            order = Ordenestrabajo.objects.create(id_vehiculo=self.vehicle,id_mecanico=None,fecha="2026-01-01",motivo="Orden anterior ficticia",estado="Pendiente")
            before = Recepciones.objects.count()
            response = self.request("get",f"/api/ordenestrabajo/{order.pk}/recepcion/")
            self.assertEqual(response.json(),{"recepcion":None})
            self.assertEqual(Recepciones.objects.count(),before)
            detail = self.request("get",f"/api/ordenestrabajo/{order.pk}/").json()
            self.assertIsNone(detail["recepcion_id"])
            self.assertIsNone(detail["mecanico_nombre"])
            changed = self.request("patch",f"/api/ordenestrabajo/{order.pk}/",{"id_mecanico":self.mechanic.pk})
            self.assertEqual(changed.status_code,200)
            self.assertEqual(changed.json()["id_mecanico"],self.mechanic.pk)

        def test_asignar_mecanico_con_recepcion_sin_modificar_datos_ingreso(self):
            data = self.create()
            url = f"/api/ordenestrabajo/{data['id_orden']}/"
            changed = self.request("patch",url,{"id_mecanico":self.mechanic.pk})
            self.assertEqual(changed.status_code,200)
            self.assertEqual(changed.json()["recepcion_id"],data["id_recepcion"])
            rejected = self.request("patch",url,{"motivo":"Cambiar evidencia de ingreso"})
            self.assertEqual(rejected.status_code,400)

        def test_campos_invalidos_no_crean_orden_ni_recepcion(self):
            before = self.counts()
            for field,value in [("kilometraje",-1),("kilometraje",1.5),("kilometraje",2147483648),("combustible","desconocido"),("entregado_por","  "),("motivo",""),("motivo","x"*201),("id_vehiculo",2147483647),("observaciones","x"*2001)]:
                with self.subTest(field=field,value=str(value)[:15]):
                    response = self.request("post","/api/recepciones/",{**self.payload,field:value})
                    self.assertEqual(response.status_code,400)
                    self.assertEqual(self.counts(),before)

        def test_rechazo_contenido_falso_truncado_y_lote_mixto(self):
            before = self.counts()
            valid = photo().read()
            for invalid in [b"no es una imagen",b'<svg xmlns="http://www.w3.org/2000/svg"/>',valid[:-12]]:
                response = self.request("post","/api/recepciones/",{**self.payload,"fotos":[photo(),photo(data=invalid)]},"multipart")
                self.assertEqual(response.status_code,400)
                self.assertEqual(self.counts(),before)
                self.assertEqual(self.file_paths(),[])

        def test_rechazo_oversize_y_mas_de_diez_archivos(self):
            before = self.counts()
            for files in [[photo(data=b"x"*(MAX_BYTES+1))],[photo() for _ in range(11)]]:
                response = self.request("post","/api/recepciones/",{**self.payload,"fotos":files},"multipart")
                self.assertEqual(response.status_code,400)
                self.assertEqual(self.counts(),before)
                self.assertEqual(self.file_paths(),[])

        def test_rechazo_dimensiones_y_animaciones(self):
            import struct
            import zlib
            def chunk(kind, raw):
                return struct.pack('!I',len(raw))+kind+raw+struct.pack('!I',zlib.crc32(kind+raw)&0xffffffff)
            # Cabecera pequeña de 25 MP: rechazar antes de decodificar píxeles.
            huge_header = b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!IIBBBBB',5000,5000,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(b'\x00\x00\x00\x00'))+chunk(b'IEND',b'')
            image = Image.new("RGB",(8193,1))
            out = BytesIO()
            image.save(out,format="PNG")
            image.close()
            frame1,frame2 = Image.new("RGB",(16,12),"blue"),Image.new("RGB",(16,12),"red")
            animated = BytesIO()
            frame1.save(animated,format="WEBP",save_all=True,append_images=[frame2],duration=100)
            frame1.close(); frame2.close()
            for raw in [out.getvalue(),animated.getvalue(),huge_header]:
                response = self.request("post","/api/recepciones/",{**self.payload,"fotos":[photo(data=raw)]},"multipart")
                self.assertEqual(response.status_code,400)
                self.assertEqual(self.file_paths(),[])

        def test_limpieza_concurrente_no_adquiere_bloqueo_de_carga_activa(self):
            import psycopg
            cfg, expected, _ = test_configuration()
            storage = storages["recepciones"]
            real_save = storage.save
            def inspect_lock(name, content, *args, **kwargs):
                record = json.loads(next((self.root/"operations").glob("*.json")).read_text())
                with psycopg.connect(dbname=expected,user=cfg["USER"],password=cfg["PASSWORD"],host=cfg["HOST"],port=cfg["PORT"],connect_timeout=5,options="-c default_transaction_read_only=on") as other:
                    verify_destination(other)
                    with other.cursor() as cursor:
                        cursor.execute("SELECT pg_try_advisory_xact_lock(%s,%s)",[74202,record["lock"]])
                        self.assertFalse(cursor.fetchone()[0])
                return real_save(name,content,*args,**kwargs)
            with patch.object(storage,"save",side_effect=inspect_lock):
                data = self.create([photo()])
            self.assertEqual(len(data["fotos"]),1)

        def test_sin_sesion_y_sin_permisos_no_pueden_cargar_ni_consultar(self):
            data = self.create([photo()])
            for user in [None,self.no_permission]:
                self.client.force_authenticate(user=user)
                for url in [f"/api/recepciones/{data['id_recepcion']}/",f"/api/ordenestrabajo/{data['id_orden']}/recepcion/",data["fotos"][0]["contenido_url"]]:
                    with patch.object(storages["recepciones"],"open") as opened:
                        response = self.request("get",url)
                        self.assertEqual(response.status_code,403)
                        opened.assert_not_called()
                response = self.request("post","/api/recepciones/",self.payload)
                self.assertEqual(response.status_code,403)

        def test_permiso_solo_consulta_no_permite_crear(self):
            data = self.create([photo()])
            verify_destination(connection)
            reader = User.objects.create_user(username="lector_ficticio",password=None)
            reader.user_permissions.add(Permission.objects.get(content_type__app_label="taller",codename="view_recepciones"))
            self.client.force_authenticate(user=reader)
            response = self.request("get",data["fotos"][0]["contenido_url"])
            self.assertEqual(response.status_code,200)
            close_stream(response)
            self.assertEqual(self.request("post","/api/recepciones/",self.payload).status_code,403)

        def test_fallo_segunda_carga_compensa_archivos_parciales(self):
            before = self.counts()
            storage = storages["recepciones"]
            real_save = storage.save
            counter = 0
            def fail_after_save(name,content,*args,**kwargs):
                nonlocal counter
                result = real_save(name,content,*args,**kwargs)
                counter += 1
                if counter == 2:raise OSError("fallo simulado")
                return result
            with patch.object(storage,"save",side_effect=fail_after_save):
                response = self.request("post","/api/recepciones/",{**self.payload,"fotos":[photo(),photo()]},"multipart")
            self.assertEqual(response.status_code,503)
            self.assertEqual(self.counts(),before)
            self.assertEqual(self.file_paths(),[])
            self.assertEqual(list((self.root/"operations").glob("*.json")),[])

        def test_fallo_db_despues_de_guardar_archivo_compensa(self):
            before = self.counts()
            with patch.object(FotosRecepcion.objects,"create",side_effect=IntegrityError("fallo simulado")):
                response = self.request("post","/api/recepciones/",{**self.payload,"fotos":[photo()]},"multipart")
            self.assertEqual(response.status_code,503)
            self.assertEqual(self.counts(),before)
            self.assertEqual(self.file_paths(),[])

        def test_diario_durable_permite_recuperar_fallo_de_limpieza(self):
            before = self.counts()
            storage = storages["recepciones"]
            real_save = storage.save
            def fail_after_save(name,content,*args,**kwargs):
                real_save(name,content,*args,**kwargs)
                raise OSError("fallo simulado")
            with patch.object(storage,"save",side_effect=fail_after_save),patch.object(storage,"delete",side_effect=OSError("fallo de limpieza simulado")):
                response = self.request("post","/api/recepciones/",{**self.payload,"fotos":[photo()]},"multipart")
            self.assertEqual(response.status_code,503)
            self.assertEqual(self.counts(),before)
            self.assertEqual(len(list((self.root/"operations").glob("*.json"))),1)
            call_command("cleanup_recepcion_files",stdout=StringIO())
            self.assertEqual(self.file_paths(),[])
            self.assertEqual(list((self.root/"operations").glob("*.json")),[])

        def test_recuperacion_conserva_archivos_confirmados(self):
            with patch("taller.recepciones.clear_journal"):
                data = self.create([photo()])
            journal = next((self.root/"operations").glob("*.json"))
            self.assertTrue(recover_journal(journal))
            self.assertEqual(len(self.file_paths()),1)
            response = self.request("get",data["fotos"][0]["contenido_url"])
            self.assertEqual(response.status_code,200)
            close_stream(response)

        def test_diario_de_otra_base_no_elimina_archivos(self):
            with patch("taller.recepciones.clear_journal"):
                self.create([photo()])
            journal = next((self.root/"operations").glob("*.json"))
            record = json.loads(journal.read_text())
            record["database"] = "taller_pruebas_otra_base"
            journal.write_text(json.dumps(record))
            with self.assertRaises(ValueError):
                recover_journal(journal)
            self.assertEqual(len(self.file_paths()),1)
            self.assertTrue(journal.exists())

        def test_rutas_fuera_del_directorio_no_se_leen_ni_escriben(self):
            storage = storages["recepciones"]
            for key in ["../escape.png","/etc/passwd","recepciones/1/../../escape.png"]:
                with self.assertRaises(SuspiciousFileOperation):storage.save(key,ContentFile(b"invalid"))
                with self.assertRaises(SuspiciousFileOperation):storage.open(key)
            outside = Path(self.tmp.name)/"outside"
            outside.mkdir()
            link = self.root/"recepciones/999999"
            link.parent.mkdir(parents=True,exist_ok=True)
            link.symlink_to(outside,target_is_directory=True)
            with self.assertRaises(SuspiciousFileOperation):
                storage.save("recepciones/999999/"+"a"*32+".png",ContentFile(b"invalid"))
            self.assertEqual(list(outside.iterdir()),[])
            with self.assertRaises(NotImplementedError):storage.url("recepciones/1/"+"a"*32+".png")

    before = snapshot()
    try:
        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ReceptionTests))
        preserved = snapshot() == before
        print(json.dumps({"database":verify_destination(connection),"tests_run":result.testsRun,"passed":result.wasSuccessful(),"existing_records_preserved":preserved,"fixtures_rolled_back":preserved,"photos_tested_in_private_temporary_storage":True},ensure_ascii=False))
        return 0 if result.wasSuccessful() and preserved else 1
    finally:
        connection.close()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"Pruebas detenidas: {type(exc).__name__}; detalles sensibles omitidos.",file=sys.stderr)
        sys.exit(1)
