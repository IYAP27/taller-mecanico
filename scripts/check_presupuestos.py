#!/usr/bin/env python3
"""Diagnóstico, presupuestos y decisiones sobre PostgreSQL aislado; fixtures ficticias."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import logging
import os
import sys
from threading import Barrier
import unittest
import uuid
from test_db_guard import test_configuration, verify_destination


def main():
    test_configuration()
    os.environ['DJANGO_SETTINGS_MODULE']='config.settings_test'
    import django
    django.setup()
    from django.contrib.auth.models import User, Group, Permission
    from django.db import connection, connections, transaction, IntegrityError
    from django.test import override_settings
    from django.utils import timezone
    from rest_framework.test import APIClient
    from psycopg import sql
    from taller.models import (Clientes,Vehiculos,Ordenestrabajo,Categoriasrefacciones,Refacciones,
        Servicios,Detalleorden,Refaccionesorden,Detallecompra,Proveedores,Compras,Diagnosticos,
        Presupuestos,PartidasPresupuesto,DecisionesPresupuesto,EventosPresupuesto,AplicacionesRefaccion)
    from taller.presupuesto_service import lock_budgets
    logging.disable(logging.CRITICAL)

    def signature(tables):
        verify_destination(connection)
        result={}
        for table in tables:
            with connection.cursor() as c:
                c.execute(sql.SQL("SELECT count(*),md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text)::text,'[]')) FROM {} t").format(sql.Identifier(table)))
                result[table]=c.fetchone()
        return result

    untouched=['ordenestrabajo','detalleorden','refaccionesorden','detallecompra','pagos','ubicacionesvehiculo','movimientosvehiculo']
    all_tables=untouched+['clientes','vehiculos','refacciones','servicios','categoriasrefacciones','proveedores','compras',
        'diagnosticos','presupuestos','partidaspresupuesto','decisionespresupuesto','eventospresupuesto',
        'aplicacionesrefaccion','auth_user','auth_user_groups','auth_user_user_permissions','django_session','recepciones','fotosrecepcion']

    def fixtures():
        verify_destination(connection)
        nonce=uuid.uuid4().hex[:9]
        actor=User.objects.create_user(username='pres_fict_'+nonce,password=None)
        actor.groups.add(Group.objects.get(name='Recepción'))
        customer=Clientes.objects.create(nombre='Cliente Ficticio Presupuesto',telefono='5550000000')
        car=Vehiculos.objects.create(id_cliente=customer,placas='P'+nonce,marca='Marca Ficticia',modelo='Modelo Demo',anio=2020)
        orders=[Ordenestrabajo.objects.create(id_vehiculo=car,fecha=timezone.localdate(),estado='Pendiente',motivo='Prueba ficticia') for _ in range(2)]
        category=Categoriasrefacciones.objects.create(nombre='Presupuesto Ficticio '+nonce)
        part=Refacciones.objects.create(id_categoria=category,nombre='Refacción Ficticia',codigo='P-'+nonce,precio_venta='10.00',stock_minimo=0,clasificacion='universal')
        service=Servicios.objects.create(descripcion='Servicio Ficticio',costo_base='25.00')
        provider=Proveedores.objects.create(nombre='Proveedor Ficticio',telefono='5550000000',rfc='P'+nonce.upper())
        purchase=Compras.objects.create(id_proveedor=provider,fecha=timezone.localdate(),referencia='Ficticia '+nonce)
        entry=Detallecompra.objects.create(id_compra=purchase,id_refaccion=part,cantidad=2,costo_unitario='1.00')
        Detalleorden.objects.create(id_orden=orders[0],id_servicio=service,cantidad=2,precio_unitario='5.00')
        Refaccionesorden.objects.create(id_orden=orders[0],id_refaccion=part,cantidad=1,precio_unitario='7.00')
        return actor,customer,car,orders,category,part,service,provider,purchase,entry

    class BudgetTests(unittest.TestCase):
        def setUp(self):
            verify_destination(connection)
            self.atomic=transaction.atomic();self.atomic.__enter__();self.addCleanup(self.rollback)
            (self.actor,self.customer,self.car,self.orders,self.category,self.part,self.service,self.provider,self.purchase,self.entry)=fixtures()
            self.client=APIClient(HTTP_HOST='localhost');self.client.force_authenticate(user=self.actor)

        def rollback(self):
            transaction.set_rollback(True);self.atomic.__exit__(None,None,None)

        def req(self,method,url,data=None):
            verify_destination(connection)
            return getattr(self.client,method)(url,data,format='json')

        def lines(self):
            return [{'tipo':'servicio','id_servicio':self.service.pk,'cantidad':3,'precio_unitario':'0.10','descripcion':'Servicio cotizado ficticio'},
                    {'tipo':'refaccion','id_refaccion':self.part.pk,'cantidad':3,'precio_unitario':'0.20','descripcion':'Pieza cotizada ficticia'}]

        def draft(self,lines=None):
            result=self.req('post','/api/presupuestos/',{'id_orden':self.orders[0].pk,'partidas':self.lines() if lines is None else lines,'total':'0.01','estado':'Autorizado','creado_por':0})
            self.assertEqual(result.status_code,201)
            return result.json()

        def issue(self,budget):
            result=self.req('post',f"/api/presupuestos/{budget['id_presupuesto']}/emitir/",{'revision':budget['revision']})
            self.assertEqual(result.status_code,200)
            return result.json()

        def decide(self,budget,choice='Autorizado',**extra):
            return self.req('post',f"/api/presupuestos/{budget['id_presupuesto']}/decision/",{'revision':budget['revision'],'decision':choice,'persona':'Persona Ficticia','medio':'telefono',**extra})

        def clone(self,budget):
            result=self.req('post',f"/api/presupuestos/{budget['id_presupuesto']}/nueva-version/",{})
            self.assertEqual(result.status_code,201);return result.json()

        def test_ordenes_y_diagnosticos_anteriores_sin_autorias_inventadas(self):
            legacy=Diagnosticos.objects.create(id_orden=self.orders[0],fecha='2001-01-01',descripcion='Hallazgo histórico ficticio')
            before=list(Diagnosticos.objects.filter(pk=legacy.pk).values())
            data=self.req('get',f'/api/diagnosticos/?id_orden={self.orders[0].pk}').json()[0]
            self.assertEqual(data['fecha'],'2001-01-01');self.assertIsNone(data['usuario']);self.assertIsNone(data['registrado_en'])
            self.assertEqual(data['trabajo_recomendado'],'')
            self.assertEqual(self.req('get',f'/api/presupuestos/?id_orden={self.orders[0].pk}').json(),[])
            self.assertEqual(list(Diagnosticos.objects.filter(pk=legacy.pk).values()),before)
            self.assertEqual(self.req('delete',f'/api/diagnosticos/{legacy.pk}/').status_code,405)
            self.assertEqual(self.req('patch',f'/api/diagnosticos/{legacy.pk}/',{'descripcion':'Otro'}).status_code,405)

        def test_diagnostico_fecha_usuario_servidor_y_campos(self):
            data={'id_orden':self.orders[0].pk,'descripcion':'Hallazgos ficticios','trabajo_recomendado':'Trabajo ficticio','fecha':'1900-01-01','usuario':0,'registrado_en':'1900-01-01T00:00:00Z'}
            result=self.req('post','/api/diagnosticos/',data)
            self.assertEqual(result.status_code,201);saved=result.json()
            self.assertEqual(saved['usuario'],self.actor.pk);self.assertFalse(saved['fecha'].startswith('1900'))
            self.assertTrue(saved['registrado_en']);self.assertEqual(saved['trabajo_recomendado'],'Trabajo ficticio')
            for description in [' ', 'x'*5001]:
                self.assertEqual(self.req('post','/api/diagnosticos/',{**data,'descripcion':description}).status_code,400)

        def test_totales_decimales_servidor_y_default_catalogo(self):
            b=self.draft();self.assertEqual(b['total'],'0.90')
            self.assertEqual([p['subtotal'] for p in b['partidas']],['0.30','0.60'])
            self.assertEqual(b['estado'],'Borrador');self.assertEqual(b['creado_por'],self.actor.pk)
            self.assertIsNone(b['emitido_en'])
            result=self.req('put',f"/api/presupuestos/{b['id_presupuesto']}/",{'revision':b['revision'],'partidas':[{'tipo':'servicio','id_servicio':self.service.pk,'cantidad':2}]})
            self.assertEqual(result.status_code,200);self.assertEqual(result.json()['total'],'50.00')
            self.assertEqual(result.json()['partidas'][0]['descripcion'],self.service.descripcion)

        def test_cotizar_y_autorizar_no_modifica_ejecucion_stock_estados_ni_saldo(self):
            before=signature(untouched)
            resumen=self.req('get',f'/api/ordenestrabajo/{self.orders[0].pk}/resumen/').json()
            self.assertEqual(resumen['total_orden'],'17.00')
            b=self.draft([{'tipo':'refaccion','id_refaccion':self.part.pk,'cantidad':999,'precio_unitario':'99.99'}])
            self.assertEqual(b['partidas'][0]['disponible_actual'],1)
            self.assertEqual(b['total'],'99890.01')
            emitted=self.issue(b);self.assertEqual(self.decide(emitted).status_code,200)
            self.assertEqual(signature(untouched),before)
            self.assertEqual(self.req('get',f'/api/ordenestrabajo/{self.orders[0].pk}/resumen/').json(),resumen)

        def test_emitido_inmutable_descripciones_y_precios_congelados(self):
            b=self.issue(self.draft());content=b['partidas'];context=b['contexto'];url=f"/api/presupuestos/{b['id_presupuesto']}/"
            self.assertEqual(self.req('patch',url,{'revision':b['revision'],'partidas':[]}).status_code,409)
            self.assertEqual(self.req('delete',url).status_code,405)
            self.assertEqual(self.req('patch',f'/api/refacciones/{self.part.pk}/',{'nombre':'Nombre posterior ficticio','precio_venta':'999.00'}).status_code,200)
            self.assertEqual(self.req('patch',f'/api/servicios/{self.service.pk}/',{'descripcion':'Servicio posterior','costo_base':'900.00'}).status_code,200)
            reread=self.req('get',url).json();self.assertEqual(reread['partidas'],content);self.assertEqual(reread['contexto'],context)
            self.assertEqual(reread['total'],'0.90')

        def test_version_nueva_sustituye_solo_al_emitir_conserva_decision_e_historia(self):
            first=self.issue(self.draft());approved=self.decide(first).json()
            old_content=approved['partidas'];old_decision=approved['decision'];second=self.clone(approved)
            self.assertEqual(second['version'],2);self.assertEqual(second['total'],first['total'])
            old=self.req('get',f"/api/presupuestos/{first['id_presupuesto']}/").json();self.assertEqual(old['estado'],'Autorizado')
            self.issue(second)
            old=self.req('get',f"/api/presupuestos/{first['id_presupuesto']}/").json()
            self.assertEqual(old['estado'],'Sustituido');self.assertEqual(old['decision'],old_decision)
            self.assertEqual(old['partidas'],old_content);self.assertEqual([e['tipo'] for e in old['historial']],['creado','emitido','autorizado','sustituido'])
            self.assertEqual(self.decide(old,'Rechazado').status_code,409)

        def test_rechazo_y_decisiones_repetidas_o_contradictorias(self):
            b=self.issue(self.draft());result=self.decide(b,'Rechazado',medio='whatsapp')
            self.assertEqual(result.status_code,200);b=result.json();self.assertEqual(b['estado'],'Rechazado')
            self.assertEqual(b['decision']['usuario_comunica'],self.actor.pk)
            for choice in ['Autorizado','Rechazado']:
                self.assertEqual(self.decide(b,choice).status_code,409)
            self.assertEqual(DecisionesPresupuesto.objects.filter(presupuesto_id=b['id_presupuesto']).count(),1)

        def test_borrador_vacio_revisiones_y_segundo_borrador(self):
            b=self.draft([]);url=f"/api/presupuestos/{b['id_presupuesto']}/"
            self.assertEqual(b['total'],'0.00')
            self.assertEqual(self.req('post',url+'emitir/',{'revision':b['revision']}).status_code,400)
            self.assertEqual(self.req('post','/api/presupuestos/',{'id_orden':self.orders[0].pk}).status_code,409)
            updated=self.req('patch',url,{'revision':b['revision'],'partidas':self.lines()})
            self.assertEqual(updated.status_code,200)
            self.assertEqual(self.req('patch',url,{'revision':b['revision'],'partidas':[]}).status_code,409)
            self.assertEqual(self.req('post',url+'emitir/',{'revision':b['revision']}).status_code,409)
            self.assertEqual(self.req('patch',url,{'partidas':[]}).status_code,400)
            self.assertEqual(self.req('patch',url,{'revision':updated.json()['revision'],'partidas':[{'tipo':'servicio'}]}).status_code,400)

        def test_campos_invalidos_duplicados_no_dejan_cabeceras(self):
            base=self.lines()[0]
            for lines in [[base,base],[{**base,'cantidad':0}],[{**base,'cantidad':1.5}],
                [{**base,'precio_unitario':'-1.00'}],[{**base,'precio_unitario':'0.001'}],
                [{**base,'descripcion':' '}],[{**base,'id_refaccion':self.part.pk}],[base]*201]:
                response=self.req('post','/api/presupuestos/',{'id_orden':self.orders[0].pk,'partidas':lines})
                self.assertEqual(response.status_code,400)
                self.assertFalse(Presupuestos.objects.filter(id_orden=self.orders[0]).exists())
            self.assertEqual(self.req('get','/api/presupuestos/?id_orden=abc').status_code,400)
            self.assertEqual(self.req('post','/api/presupuestos/',{'id_orden':2147483647}).status_code,404)

        def test_compatibilidad_desconocida_confirmacion_y_revalidacion_emision(self):
            self.part.clasificacion='sin_clasificar';self.part.save(update_fields=['clasificacion'])
            line={'tipo':'refaccion','id_refaccion':self.part.pk,'cantidad':1}
            for extra in [{},{'confirmar_compatibilidad':True},{'observacion_compatibilidad':'Prueba'}]:
                self.assertEqual(self.req('post','/api/presupuestos/',{'id_orden':self.orders[0].pk,'partidas':[{**line,**extra}]}).status_code,400)
            b=self.draft([{**line,'confirmar_compatibilidad':True,'observacion_compatibilidad':'Revisión ficticia'}])
            emitted=self.issue(b);self.assertEqual(emitted['partidas'][0]['compatibilidad']['resultado']['estado'],'por_verificar')
            clone=self.clone(emitted);self.assertFalse(clone['partidas'][0]['compatibilidad']['confirmacion_explicita'])
            self.assertEqual(self.req('post',f"/api/presupuestos/{clone['id_presupuesto']}/emitir/",{'revision':clone['revision']}).status_code,400)
            self.assertEqual(self.req('get',f"/api/presupuestos/{emitted['id_presupuesto']}/").json()['estado'],'Pendiente de autorización')

        def test_incompatibilidad_no_admite_confirmacion_y_emision_fallida_no_sustituye(self):
            old=self.issue(self.draft());draft=self.clone(old)
            self.part.clasificacion='especifica';self.part.save(update_fields=['clasificacion'])
            AplicacionesRefaccion.objects.create(id_refaccion=self.part,marca='Otra',modelo='Otro',anio_inicial=2000,anio_final=2100)
            result=self.req('post',f"/api/presupuestos/{draft['id_presupuesto']}/emitir/",{'revision':draft['revision']})
            self.assertEqual(result.status_code,400)
            self.assertEqual(self.req('get',f"/api/presupuestos/{old['id_presupuesto']}/").json()['estado'],'Pendiente de autorización')
            self.assertEqual(self.req('put',f"/api/presupuestos/{draft['id_presupuesto']}/",{'revision':draft['revision'],'partidas':[{**self.lines()[1],'confirmar_compatibilidad':True,'observacion_compatibilidad':'Intento ficticio'}]}).status_code,400)

        def test_decision_campos_obligatorios_y_servidor_no_acepta_fecha_usuario(self):
            b=self.issue(self.draft())
            for extra in [{'persona':' '},{'medio':'email'},{'decision':'Otro'}]:
                self.assertEqual(self.decide(b,**extra).status_code,400)
            result=self.decide(b,medio='presencial',usuario_comunica=0,fecha='1900-01-01T00:00:00Z')
            self.assertEqual(result.status_code,200)
            self.assertEqual(result.json()['decision']['usuario_comunica'],self.actor.pk)
            self.assertFalse(result.json()['decision']['fecha'].startswith('1900'))

        def test_integracion_lecturas_recepcion_ubicacion_y_vehiculo_preservado(self):
            self.draft()
            self.assertEqual(self.req('get',f'/api/ordenestrabajo/{self.orders[0].pk}/recepcion/').json(),{'recepcion':None})
            location=self.req('get',f'/api/ordenestrabajo/{self.orders[0].pk}/ubicacion/').json()
            self.assertEqual(location['situacion'],'sin_registro')
            other=Vehiculos.objects.create(id_cliente=self.customer,placas='OTR'+str(self.car.pk),marca='Otra',modelo='Otro',anio=2020)
            self.assertEqual(self.req('patch',f'/api/ordenestrabajo/{self.orders[0].pk}/',{'id_vehiculo':other.pk}).status_code,400)
            self.assertEqual(self.req('get',f'/api/refacciones/para-orden/?id_orden={self.orders[0].pk}').status_code,200)
            self.assertFalse(any(m._meta.managed for m in [Presupuestos,PartidasPresupuesto,DecisionesPresupuesto,EventosPresupuesto]))

        def test_permisos_cada_accion_en_api_lector_operador_y_superusuario(self):
            b=self.issue(self.draft());url=f"/api/presupuestos/{b['id_presupuesto']}/"
            denied=User.objects.create_user(username='sin_pres_'+str(self.actor.pk),password=None)
            reader=User.objects.create_user(username='lector_pres_'+str(self.actor.pk),password=None)
            reader.user_permissions.add(Permission.objects.get(content_type__app_label='taller',codename='view_recepciones'))
            for actor in [None,denied,reader]:
                self.client.force_authenticate(user=actor)
                expected=200 if actor==reader else 403
                self.assertEqual(self.req('get','/api/presupuestos/').status_code,expected)
                self.assertEqual(self.req('get',url).status_code,expected)
                self.assertEqual(self.req('get','/api/diagnosticos/').status_code,expected)
                for method,path,data in [('post','/api/presupuestos/',{'id_orden':self.orders[1].pk}),
                    ('put',url,{'revision':b['revision'],'partidas':[]}),('post',url+'emitir/',{'revision':b['revision']}),
                    ('post',url+'nueva-version/',{}),('post',url+'decision/',{'revision':b['revision'],'decision':'Autorizado','persona':'Ficticia','medio':'telefono'}),
                    ('post','/api/diagnosticos/',{'id_orden':self.orders[0].pk,'descripcion':'Ficticia'})]:
                    self.assertEqual(self.req(method,path,data).status_code,403)
            admin=User.objects.create_user(username='admin_pres_'+str(self.actor.pk),password=None,is_superuser=True,is_staff=True)
            self.client.force_authenticate(user=admin);self.assertEqual(self.decide(b).status_code,200)
            strict=APIClient(enforce_csrf_checks=True,HTTP_HOST='localhost');strict.force_login(self.actor)
            self.assertEqual(strict.post('/api/presupuestos/',{'id_orden':self.orders[1].pk},format='json').status_code,403)
            self.client.force_authenticate(user=self.actor)
            with override_settings(RECEPCIONES_ENABLED=False):
                self.assertEqual(self.req('post','/api/presupuestos/',{'id_orden':self.orders[1].pk}).status_code,403)

        def test_restricciones_sql_una_version_y_un_borrador(self):
            b=self.draft()
            for version in [b['version'],b['version']+1]:
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        verify_destination(connection)
                        Presupuestos.objects.create(id_orden=self.orders[0],version=version,creado_por=self.actor)

    @contextmanager
    def committed(new_version=False):
        with transaction.atomic():
            lock_budgets();items=fixtures()
            actor,_,_,orders,_,part,*_=items
            client=APIClient(HTTP_HOST='localhost');client.force_authenticate(user=actor)
            b=client.post('/api/presupuestos/',{'id_orden':orders[0].pk,'partidas':[{'tipo':'refaccion','id_refaccion':part.pk,'cantidad':99}]},format='json').json()
            b=client.post(f"/api/presupuestos/{b['id_presupuesto']}/emitir/",{'revision':b['revision']},format='json').json()
            draft=None
            if new_version:draft=client.post(f"/api/presupuestos/{b['id_presupuesto']}/nueva-version/",{},format='json').json()
        try:yield items,b,draft
        finally:
            with transaction.atomic():
                lock_budgets()
                for budget in Presupuestos.objects.filter(id_orden__in=orders).order_by('-version'):
                    DecisionesPresupuesto.objects.filter(presupuesto=budget).delete()
                    EventosPresupuesto.objects.filter(presupuesto=budget).delete()
                    PartidasPresupuesto.objects.filter(presupuesto=budget).delete();budget.delete()
                actor,customer,car,orders,category,part,service,provider,purchase,entry=items
                Refaccionesorden.objects.filter(id_orden__in=orders).delete();Detalleorden.objects.filter(id_orden__in=orders).delete()
                entry.delete();purchase.delete();provider.delete();part.delete();category.delete();service.delete()
                for order in orders:order.delete()
                car.delete();customer.delete();actor.delete()

    class RaceTests(unittest.TestCase):
        def race(self,actor,operations):
            barrier=Barrier(2)
            def worker(op):
                try:
                    verify_destination(connections['default'])
                    with connections['default'].cursor() as c:
                        c.execute("SET lock_timeout='5s'");c.execute("SET statement_timeout='10s'")
                    client=APIClient(HTTP_HOST='localhost');client.force_authenticate(user=User.objects.get(pk=actor.pk))
                    barrier.wait(timeout=8)
                    return client.post(op[0],op[1],format='json').status_code
                finally:connections['default'].close()
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures=[pool.submit(worker,op) for op in operations]
                return [f.result(timeout=20) for f in futures]

        def test_autorizar_rechazar_simultaneos_una_sola_decision(self):
            with committed() as (items,b,_):
                path=f"/api/presupuestos/{b['id_presupuesto']}/decision/"
                result=self.race(items[0],[(path,{'revision':b['revision'],'decision':choice,'persona':'Persona Ficticia','medio':'telefono'}) for choice in ['Autorizado','Rechazado']])
                self.assertEqual(sorted(result),[200,409]);self.assertEqual(DecisionesPresupuesto.objects.filter(presupuesto_id=b['id_presupuesto']).count(),1)
                self.assertEqual(EventosPresupuesto.objects.filter(presupuesto_id=b['id_presupuesto']).count(),3)

        def test_dos_autorizaciones_simultaneas_no_se_duplican(self):
            with committed() as (items,b,_):
                op=(f"/api/presupuestos/{b['id_presupuesto']}/decision/",{'revision':b['revision'],'decision':'Autorizado','persona':'Ficticia','medio':'whatsapp'})
                self.assertEqual(sorted(self.race(items[0],[op,op])),[200,409])

        def test_emitir_nueva_version_frente_a_decidir_vieja(self):
            with committed(new_version=True) as (items,b,draft):
                ops=[(f"/api/presupuestos/{draft['id_presupuesto']}/emitir/",{'revision':draft['revision']}),
                    (f"/api/presupuestos/{b['id_presupuesto']}/decision/",{'revision':b['revision'],'decision':'Autorizado','persona':'Ficticia','medio':'presencial'})]
                self.assertIn(self.race(items[0],ops),[[200,200],[200,409]])
                self.assertEqual(Presupuestos.objects.get(pk=b['id_presupuesto']).estado,'Sustituido')
                self.assertEqual(Presupuestos.objects.get(pk=draft['id_presupuesto']).estado,'Pendiente de autorización')

        def test_doble_emision_no_duplica_eventos(self):
            with committed(new_version=True) as (items,_,draft):
                op=(f"/api/presupuestos/{draft['id_presupuesto']}/emitir/",{'revision':draft['revision']})
                self.assertEqual(sorted(self.race(items[0],[op,op])),[200,409])
                self.assertEqual(EventosPresupuesto.objects.filter(presupuesto_id=draft['id_presupuesto'],tipo='emitido').count(),1)

    before=signature(all_tables)
    try:
        suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(BudgetTests),unittest.defaultTestLoader.loadTestsFromTestCase(RaceTests)])
        result=unittest.TextTestRunner(verbosity=2).run(suite)
        preserved=signature(all_tables)==before
        print(json.dumps({'test_database_verified':True,'tests_run':result.testsRun,'passed':result.wasSuccessful(),'existing_records_preserved':preserved,'fictitious_records_removed':preserved,'concurrency_separate_connections':True}))
        return 0 if result.wasSuccessful() and preserved else 1
    finally:connections.close_all()


if __name__=='__main__':
    try:sys.exit(main())
    except Exception as exc:
        print(f'Pruebas detenidas: {type(exc).__name__}; detalles sensibles omitidos.',file=sys.stderr)
        sys.exit(1)
