#!/usr/bin/env python3
"""RFC/serie: regresiones API y PostgreSQL únicamente en pg_virtualenv verificado."""
import json,uuid,unittest
from test_db_guard import test_configuration,verify_destination

def main():
    test_configuration()
    from django.core.management import call_command
    from django.contrib.auth.models import User
    from django.db import connection,transaction,DatabaseError
    from rest_framework.test import APIClient
    from taller.models import Clientes,Vehiculos,FotosRecepcion
    call_command('check',verbosity=0)
    class Tests(unittest.TestCase):
        def setUp(self):
            verify_destination(connection)
            self.atomic=transaction.atomic();self.atomic.__enter__();self.addCleanup(self.rollback)
            self.user=User.objects.create_superuser(username='E4_'+uuid.uuid4().hex[:10],password=None)
            self.api=APIClient(HTTP_HOST='localhost');self.api.force_authenticate(user=self.user)
        def rollback(self):transaction.set_rollback(True);self.atomic.__exit__(None,None,None)
        def cliente(self,**extras):
            r=self.api.post('/api/clientes/',{'nombre':'ETAPA4 Cliente Ficticio','telefono':'5550000000',**extras},format='json')
            self.assertEqual(r.status_code,201,r.data);return r.json()
        def vehiculo(self,cliente,**extras):
            r=self.api.post('/api/vehiculos/',{'id_cliente':cliente['id_cliente'],'placas':'E4-'+uuid.uuid4().hex[:8],'marca':'Ficticia','modelo':'Prueba','anio':2024,'motorizacion':'Motorización ficticia',**extras},format='json')
            self.assertEqual(r.status_code,201,r.data);return r.json()
        def test_rfc_opcional_y_normalizado_sin_unicidad(self):
            c=self.cliente();self.assertIsNone(c['rfc'])
            for rfc in ['GODE561231GR8','ABC010101AB1','XAXX010101000','XEXX010101000','A&A010101AAA','AÑ&A0101011A0']:
                c=self.cliente(rfc='  '+rfc.lower()+'  ');self.assertEqual(c['rfc'],rfc)
                self.assertEqual(self.api.get(f"/api/clientes/{c['id_cliente']}/").json()['rfc'],rfc)
            self.cliente(rfc='XAXX010101000');self.cliente(rfc='XAXX010101000')
            for value in ['',None,'   ']:self.assertIsNone(self.cliente(rfc=value)['rfc'])
        def test_rfc_invalido_y_edicion(self):
            for rfc in ['ABC','XAXX01010100','XAXX0101010000','AB010101AAA','ABCDE010101AAA','XAXX011301000','XAXX010132000','XA XX010101000','XAXX01010100!']:
                r=self.api.post('/api/clientes/',{'nombre':'ETAPA4 inválido','telefono':'5550000000','rfc':rfc},format='json');self.assertEqual(r.status_code,400,r.data)
            c=self.cliente(rfc='XAXX010101000');url=f"/api/clientes/{c['id_cliente']}/"
            self.assertEqual(self.api.patch(url,{'rfc':' abc010101ab1 '},format='json').json()['rfc'],'ABC010101AB1')
            self.assertIsNone(self.api.patch(url,{'rfc':''},format='json').json()['rfc'])
            self.assertEqual(self.api.get(url).json()['nombre'],'ETAPA4 Cliente Ficticio')
        def test_numero_motor_opcional_longitud_independencia_y_borrado(self):
            c=self.cliente();v=self.vehiculo(c);self.assertIsNone(v['numero_serie_motor'])
            url=f"/api/vehiculos/{v['id_vehiculo']}/"
            for value in ['M-1','Serie / motor ficticio 123','X'*100,'',None]:
                r=self.api.patch(url,{'numero_serie_motor':value},format='json');self.assertEqual(r.status_code,200,r.data)
                self.assertEqual(r.json()['numero_serie_motor'],value);self.assertEqual(r.json()['motorizacion'],'Motorización ficticia')
            self.assertEqual(self.api.patch(url,{'numero_serie_motor':'X'*101},format='json').status_code,400)
            self.assertIsNone(self.api.get(url).json()['numero_serie_motor'])
        def test_postgresql_rechaza_rfc_invalido(self):
            c=self.cliente()
            for invalido in ['XAXX010101000\n','xaxx010101000','INVALIDO']:
                with self.assertRaises(DatabaseError):
                    with transaction.atomic():Clientes.objects.filter(pk=c['id_cliente']).update(rfc=invalido)
        def test_contexto_cita_con_permiso_y_sin_permiso(self):
            c=self.cliente(rfc='XAXX010101000');v=self.vehiculo(c,numero_serie_motor='ETAPA4-M-1')
            r=self.api.post('/api/citas/',{'id_vehiculo':v['id_vehiculo'],'fecha':'2026-11-19','horario':'09:00','motivo':'ETAPA4 agenda ficticia'},format='json');self.assertEqual(r.status_code,201,r.data)
            url=f"/api/citas/{r.json()['id_cita']}/contexto/";ctx=self.api.get(url).json()
            self.assertEqual(ctx['cliente']['rfc'],'XAXX010101000');self.assertEqual(ctx['vehiculo']['numero_serie_motor'],'ETAPA4-M-1')
            self.api.force_authenticate(user=User.objects.create_user(username='E4_LIMIT_'+uuid.uuid4().hex[:8],password=None))
            denied=self.api.get(url);self.assertEqual(denied.status_code,403);self.assertNotIn('ETAPA4-M-1',str(denied.data))
        def test_alta_cliente_vehiculo_recepcion_con_foto(self):
            from io import BytesIO
            from PIL import Image
            from django.core.files.uploadedfile import SimpleUploadedFile
            from django.core.files.storage import storages
            c=self.cliente(rfc='xaxx010101000');v=self.vehiculo(c,numero_serie_motor='ETAPA4 MOTOR')
            out=BytesIO();Image.new('RGB',(16,12),'blue').save(out,format='PNG')
            r=self.api.post('/api/recepciones/',{'id_vehiculo':v['id_vehiculo'],'motivo':'ETAPA4 ingreso','entregado_por':'Persona ficticia','kilometraje':12,'combustible':'1/2','fotos':SimpleUploadedFile('E4.png',out.getvalue(),content_type='image/png')},format='multipart')
            self.assertEqual(r.status_code,201,r.data)
            self.assertEqual(Clientes.objects.get(pk=c['id_cliente']).rfc,'XAXX010101000')
            self.assertEqual(Vehiculos.objects.get(pk=v['id_vehiculo']).numero_serie_motor,'ETAPA4 MOTOR')
            photos=FotosRecepcion.objects.filter(id_recepcion_id=r.json()['id_recepcion']);self.assertEqual(photos.count(),1)
            for f in photos:storages['recepciones'].delete(f.clave)
    result=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    print(json.dumps({'tests_run':result.testsRun,'ok':result.wasSuccessful()}))
    if not result.wasSuccessful():raise SystemExit(1)
if __name__=='__main__':main()
