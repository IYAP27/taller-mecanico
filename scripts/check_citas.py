#!/usr/bin/env python3
"""Citas y recepción real: clúster temporal verificado, nunca Supabase."""
import json,uuid,unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from test_db_guard import test_configuration,verify_destination,reset_fixture_database

def main():
    test_configuration()
    from django.contrib.auth.models import User
    from django.db import connection,connections,transaction,IntegrityError,DatabaseError
    from django.core.management import call_command
    from rest_framework.test import APIClient
    from taller.models import Clientes,Vehiculos,Citas,Recepciones,Ordenestrabajo,Mecanicos,Servicios,EventosCita
    from ciclo_test_helpers import finish
    call_command('check',verbosity=0)
    def client(user):
        c=APIClient(HTTP_HOST='localhost');c.force_authenticate(user=user);return c
    class Tests(unittest.TestCase):
        def setUp(self):
            verify_destination(connection);reset_fixture_database()
            self.user=User.objects.create_superuser(username='ETAPA3_FICTICIO',password=None)
            self.api=client(self.user)
            c=Clientes.objects.create(nombre='ETAPA3 Cliente Ficticio',telefono='5550000000')
            self.car=Vehiculos.objects.create(id_cliente=c,placas='ETAPA3-TEST',marca='Ficticia',modelo='Demo',anio=2024)
        def cita(self,**extra):
            r=self.api.post('/api/citas/',{'id_vehiculo':self.car.pk,'fecha':'2026-11-19','horario':'09:00','motivo':'ETAPA3 motivo agendado',**extra},format='json')
            self.assertEqual(r.status_code,201,r.data);return r.json()
        def recep(self,cita=None,**extra):
            return {'id_vehiculo':self.car.pk,'entregado_por':'Persona Ficticia','motivo':'ETAPA3 falla al ingresar','kilometraje':10,'combustible':'1/2',**({'id_cita':cita['id_cita'],'clave_operacion':str(uuid.uuid4())} if cita else {}),**extra}
        def post(self,data):return self.api.post('/api/recepciones/',data,format='multipart')
        def state(self,c):return self.api.get(f"/api/citas/{c['id_cita']}/").json()['estado']
        def test_cliente_vehiculo_coinciden(self):
            otro=Clientes.objects.create(nombre='OTRO CLIENTE FICTICIO',telefono='NO CONTACTAR')
            for cid,expected in [(otro.pk,400),(self.car.id_cliente_id,201)]:
                r=self.api.post('/api/citas/',{'id_cliente':cid,'id_vehiculo':self.car.pk,'fecha':'2026-11-19','horario':'09:00','motivo':'Correspondencia ficticia'},format='json')
                self.assertEqual(r.status_code,expected,r.data)
                self.assertEqual(self.post(self.recep(id_cliente=cid)).status_code,expected)
            cita=self.cita()
            self.assertEqual(self.api.patch(f"/api/citas/{cita['id_cita']}/",{'id_cliente':otro.pk},format='json').status_code,400)

        def test_folio_creacion_historia_y_permisos(self):
            c=self.cita();self.assertTrue(c['folio'].startswith('CIT-'));self.assertEqual(c['estado'],'Nueva')
            self.assertEqual(self.api.patch(f"/api/citas/{c['id_cita']}/",{'motivo':'Nueva agenda ficticia','fecha':'2026-11-20'},format='json').status_code,200)
            evento=EventosCita.objects.get(cita_id=c['id_cita'],tipo='editar')
            self.assertIn('ETAPA3 motivo agendado',evento.motivo);self.assertIn('Nueva agenda ficticia',evento.motivo)
            self.assertEqual(self.api.post('/api/citas/',{'id_vehiculo':self.car.pk,'fecha':'2026-11-19','horario':'09:00','motivo':'x','estado':'Atendida'},format='json').status_code,400)
            old=Citas.objects.create(id_vehiculo=self.car,fecha='2026-11-18',horario='10:00',motivo='Dato histórico',estado='Atendida')
            self.assertEqual(self.api.get(f'/api/citas/{old.pk}/').json()['estado'],'Atendida')
            self.assertFalse(self.api.get(f'/api/citas/{old.pk}/').json()['recibible'])
            self.assertFalse(EventosCita.objects.filter(cita=old).exists())
            limited=client(User.objects.create_user(username='ETAPA3_LIMITADO',password=None))
            self.assertEqual(limited.get(f"/api/citas/{c['id_cita']}/contexto/").status_code,403)
            self.assertEqual(limited.post('/api/recepciones/',self.recep(c),format='multipart').status_code,403)
            self.assertEqual(self.api.delete(f"/api/citas/{c['id_cita']}/").status_code,400)
        def test_vinculo_reintento_diferente_vehiculo_y_cancelaciones(self):
            c=self.cita();data=self.recep(c)
            other=Vehiculos.objects.create(id_cliente=self.car.id_cliente,placas='OTRO-ETAPA3',marca='X',modelo='Y',anio=2020)
            self.assertEqual(self.post({**data,'id_vehiculo':other.pk}).status_code,400)
            r=self.post(data);self.assertEqual(r.status_code,201,r.data)
            self.assertEqual(self.post(data).json()['id_recepcion'],r.json()['id_recepcion'])
            self.assertEqual(self.post({**data,'motivo':'Otro'}).status_code,400)
            self.assertEqual(Recepciones.objects.count(),1);self.assertEqual(self.state(c),'Atendida')
            self.assertEqual(self.api.patch(f"/api/citas/{c['id_cita']}/",{'motivo':'Otro'},format='json').status_code,400)
            self.assertEqual(self.api.post(f"/api/citas/{c['id_cita']}/cancelar/",{'motivo':'x'},format='json').status_code,400)
            fresh=self.cita();self.assertEqual(self.api.post(f"/api/citas/{fresh['id_cita']}/cancelar/",{'motivo':'Cancelación ficticia'},format='json').status_code,200)
            self.assertEqual(self.post(self.recep(fresh)).status_code,400)
            old=Citas.objects.create(id_vehiculo=self.car,fecha='2026-11-18',horario='11:00',motivo='Anterior',estado='Programada')
            self.assertEqual(self.api.get(f'/api/citas/{old.pk}/').json()['estado'],'Nueva')
        def test_flujo_completo_y_recepcion_directa(self):
            direct=self.post(self.recep());self.assertEqual(direct.status_code,201,direct.data)
            # Salida de la recepción directa, sin inventar vínculo con ninguna cita.
            oid=direct.json()['id_orden']
            self.assertEqual(self.api.post(f'/api/ordenestrabajo/{oid}/mover/',{'accion':'salida','observacion':'Salida ficticia'},format='json').status_code,201)
            c=self.cita();r=self.post(self.recep(c));self.assertEqual(r.status_code,201,r.data);oid=r.json()['id_orden']
            ctx=self.api.get(f"/api/citas/{c['id_cita']}/contexto/").json();self.assertEqual(ctx['recepcion_anterior']['motivo'],'ETAPA3 falla al ingresar')
            m=Mecanicos.objects.create(nombre='ETAPA3 Mecánico',especialidad='Pruebas',telefono='5550000000')
            self.assertEqual(self.api.post(f'/api/ordenestrabajo/{oid}/asignar-mecanico/',{'id_mecanico':m.pk},format='json').status_code,200)
            self.assertEqual(self.api.patch(f'/api/ordenestrabajo/{oid}/',{'estado':'En proceso'},format='json').status_code,200)
            self.assertEqual(self.state(c),'En proceso')
            service=Servicios.objects.create(descripcion='ETAPA3 Servicio',costo_base='25.00')
            b=self.api.post('/api/presupuestos/',{'id_orden':oid,'partidas':[{'tipo':'servicio','id_servicio':service.pk,'cantidad':1,'precio_unitario':'25.00'}]},format='json').json()
            b=self.api.post(f"/api/presupuestos/{b['id_presupuesto']}/emitir/",{'revision':b['revision']},format='json').json()
            b=self.api.post(f"/api/presupuestos/{b['id_presupuesto']}/decision/",{'revision':b['revision'],'decision':'Autorizado','persona':'Ficticia','medio':'telefono'},format='json').json()
            self.assertEqual(self.api.post('/api/ejecuciones/',{'id_orden':oid,'id_partida':b['partidas'][0]['id_partida'],'cantidad':1,'clave_operacion':str(uuid.uuid4())},format='json').status_code,201)
            self.assertEqual(finish(self.api,oid).status_code,201);self.assertEqual(self.state(c),'Concluida sin entregar')
            self.assertEqual(self.api.post('/api/pagos/',{'id_orden':oid,'monto':'25.00','metodo':'Efectivo','clave_operacion':str(uuid.uuid4())},format='json').status_code,201)
            self.assertEqual(self.api.post('/api/ciclo-ordenes/',{'id_orden':oid,'tipo':'entregar','recibe_nombre':'Ficticia','clave_operacion':str(uuid.uuid4())},format='json').status_code,201)
            self.assertEqual(self.state(c),'Concluida')
        def test_cancelacion_orden_e_historial_por_cliente_y_vehiculo(self):
            c=self.cita();r=self.post(self.recep(c));self.assertEqual(r.status_code,201)
            oid=r.json()['id_orden']
            self.assertEqual(self.api.post('/api/ciclo-ordenes/',{'id_orden':oid,'tipo':'cancelar','motivo':'Sin reparación ficticia','clave_operacion':str(uuid.uuid4())},format='json').status_code,201)
            self.assertEqual(self.state(c),'Cancelada')
            self.assertIn('orden',self.api.get(f"/api/citas/{c['id_cita']}/").json()['aviso'])
            for _ in range(31):self.cita()
            ctx=self.api.get(f"/api/citas/{c['id_cita']}/contexto/").json()
            self.assertEqual(len(ctx['historial_vehiculo']),32);self.assertEqual(len(ctx['historial_cliente']),32)
            self.assertEqual(len(set(x['folio'] for x in ctx['historial_cliente'])),32)
        def test_folios_concurrentes_sin_bloqueos_de_agenda(self):
            def work(i):
                connections.close_all()
                try:
                    api=client(User.objects.get(pk=self.user.pk))
                    r=api.post('/api/citas/',{'id_vehiculo':self.car.pk,'fecha':'2026-11-19','horario':'09:00','motivo':'Simultánea ficticia'},format='json')
                    self.assertEqual(r.status_code,201,r.data);return r.json()['folio']
                finally:connections.close_all()
            with ThreadPoolExecutor(max_workers=4) as pool:folios=list(pool.map(work,range(8)))
            self.assertEqual(len(set(folios)),8)
        def test_fotos_reintento_y_contenido_distinto(self):
            from io import BytesIO
            from PIL import Image
            from django.core.files.uploadedfile import SimpleUploadedFile
            from taller.models import FotosRecepcion
            c=self.cita();data=self.recep(c)
            def photo(color):
                out=BytesIO();Image.new('RGB',(16,12),color).save(out,format='PNG')
                return SimpleUploadedFile('ETAPA3.png',out.getvalue(),content_type='image/png')
            r=self.post({**data,'fotos':photo('blue')});self.assertEqual(r.status_code,201,r.data)
            retry=self.post({**data,'fotos':photo('blue')});self.assertEqual(retry.status_code,201,retry.data)
            self.assertEqual(retry.json()['id_recepcion'],r.json()['id_recepcion']);self.assertEqual(FotosRecepcion.objects.count(),1)
            self.assertEqual(self.post({**data,'fotos':photo('red')}).status_code,400)
            from django.core.files.storage import storages
            for f in FotosRecepcion.objects.all():storages['recepciones'].delete(f.clave)
        def test_postgresql_rechaza_vinculo_con_otro_vehiculo(self):
            c=self.cita();r=self.post(self.recep(c));self.assertEqual(r.status_code,201)
            other=Vehiculos.objects.create(id_cliente=self.car.id_cliente,placas='SQL-E3',marca='X',modelo='Y',anio=2020)
            wrong=Citas.objects.create(id_vehiculo=other,fecha='2026-11-19',horario='10:00',motivo='SQL ficticio')
            order=Ordenestrabajo.objects.create(id_vehiculo=self.car,id_mecanico=None,fecha='2026-11-19',motivo='SQL ficticio',estado='Pendiente')
            values=Recepciones.objects.filter(pk=r.json()['id_recepcion']).values().get()
            values.pop('id_recepcion');values.update(id_orden_id=order.pk,cita_id=wrong.pk,folio='SQL-E3-PRUEBA',cita_operacion=uuid.uuid4())
            with self.assertRaises(DatabaseError):
                with transaction.atomic():Recepciones.objects.create(**values)
        def test_programada_historica_recibida_no_anuncia_nueva(self):
            cita=Citas.objects.create(id_vehiculo=self.car,fecha='2026-11-19',horario='10:00',motivo='Programada histórica',estado='Programada')
            response=self.post(self.recep({'id_cita':cita.pk}));self.assertEqual(response.status_code,201,response.data)
            data=self.api.get(f'/api/citas/{cita.pk}/').json()
            self.assertEqual(data['estado'],'Atendida');self.assertNotIn('se muestra como Nueva',data['aviso'])
        def test_doble_recepcion_concurrente(self):
            for misma in [True,False]:
                c=self.cita();data=self.recep(c);barrier=Barrier(2)
                def work(i):
                    connections.close_all()
                    try:
                        api=client(User.objects.get(pk=self.user.pk));payload={**data}
                        if not misma:payload['clave_operacion']=str(uuid.uuid4())
                        barrier.wait(timeout=10)
                        return api.post('/api/recepciones/',payload,format='multipart').status_code
                    finally:connections.close_all()
                # Each vehicle must leave before testing a different appointment.
                with ThreadPoolExecutor(max_workers=2) as pool:codes=list(pool.map(work,[0,1]))
                self.assertEqual(sorted(codes),[201,201] if misma else [201,400],codes)
                rec=Recepciones.objects.get(cita_id=c['id_cita'])
                self.assertEqual(self.api.post(f'/api/ordenestrabajo/{rec.id_orden_id}/mover/',{'accion':'salida','observacion':'Prueba concurrente'},format='json').status_code,201)
    result=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    verify_destination(connection);reset_fixture_database()
    print(json.dumps({'tests_run':result.testsRun,'ok':result.wasSuccessful()}))
    if not result.wasSuccessful():raise SystemExit(1)
if __name__=='__main__':main()
