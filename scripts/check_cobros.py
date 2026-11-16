#!/usr/bin/env python3
"""Cobros/anulaciones/reembolsos ficticios, rollback y carreras con conexiones independientes."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from decimal import Decimal
import json
import logging
import os
import sys
from threading import Barrier
import unittest
import uuid
from unittest.mock import patch
from test_db_guard import test_configuration, verify_destination
from ciclo_test_helpers import finish


def main():
    test_configuration()
    os.environ['DJANGO_SETTINGS_MODULE']='config.settings_test'
    import django
    django.setup()
    from django.contrib.auth.models import User, Group, Permission
    from django.db import connection, connections, transaction
    from django.test import override_settings
    from django.utils import timezone
    from rest_framework.test import APIClient
    from psycopg import sql
    from taller.models import (Clientes,Vehiculos,Ordenestrabajo,Servicios,Detalleorden,Pagos,
        OperacionesCobro,RegistrosCobro,AnulacionesPago,Reembolsos,AplicacionesReembolso,
        Presupuestos,PartidasPresupuesto,DecisionesPresupuesto,EventosPresupuesto,EjecucionesOrden,
        AjustesEjecucion,AjustesCargo,MovimientosInventarioAjuste)
    from taller.cobro_service import lock_order
    from taller.ejecucion_service import lock_execution
    from taller.models import Mecanicos
    logging.disable(logging.CRITICAL)

    def signature():
        verify_destination(connection)
        result={}
        with connection.cursor() as c:
            c.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
            tables=[r[0] for r in c.fetchall()]
            for table in tables:
                c.execute(sql.SQL("SELECT count(*),md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text)::text,'[]')) FROM {} t").format(sql.Identifier(table)))
                result[table]=c.fetchone()
        return result

    finance_codes=['view_pagos','add_pagos','anular_pagos','reembolsar_pagos']
    def fixtures():
        verify_destination(connection)
        nonce=uuid.uuid4().hex[:10]
        actor=User.objects.create_user(username='cobro_fict_'+nonce,password=None)
        actor.groups.add(Group.objects.get(name='Recepción'))
        actor.user_permissions.add(*Permission.objects.filter(content_type__app_label='taller',content_type__model='pagos',codename__in=finance_codes))
        customer=Clientes.objects.create(nombre='Cliente Ficticio Cobros',telefono='5550000000')
        car=Vehiculos.objects.create(id_cliente=customer,placas='C'+nonce,marca='Ficticia',modelo='Demostración',anio=2020)
        mechanic=Mecanicos.objects.create(nombre='Mecánico Ficticio Regresión',telefono='5550000001',especialidad='Pruebas')
        orders=[Ordenestrabajo.objects.create(id_vehiculo=car,id_mecanico=mechanic,fecha=timezone.localdate(),estado='Pendiente',motivo='Prueba ficticia de cobros') for _ in range(2)]
        service=Servicios.objects.create(descripcion='Servicio Ficticio Cobros',costo_base='50.00')
        Detalleorden.objects.create(id_orden=orders[0],id_servicio=service,cantidad=2,precio_unitario='50.00')
        return actor,customer,car,orders,service

    def client_for(actor):
        client=APIClient(HTTP_HOST='localhost');client.force_authenticate(user=actor);return client

    def payment_payload(order,monto='40.00',**extra):
        return {'id_orden':order.pk,'clave_operacion':str(uuid.uuid4()),'monto':monto,'metodo':'Efectivo',**extra}

    def authorize_execute(client,order,service):
        response=client.post('/api/presupuestos/',{'id_orden':order.pk,'partidas':[{'tipo':'servicio','id_servicio':service.pk,'cantidad':2,'precio_unitario':'50.00'}]},format='json')
        assert response.status_code==201
        budget=response.json();response=client.post(f"/api/presupuestos/{budget['id_presupuesto']}/emitir/",{'revision':budget['revision']},format='json');assert response.status_code==200
        budget=response.json();response=client.post(f"/api/presupuestos/{budget['id_presupuesto']}/decision/",{'revision':budget['revision'],'decision':'Autorizado','persona':'Persona Ficticia','medio':'telefono'},format='json');assert response.status_code==200
        line=response.json()['partidas'][0]
        response=client.post('/api/ejecuciones/',{'id_orden':order.pk,'id_partida':line['id_partida'],'cantidad':2,'clave_operacion':str(uuid.uuid4())},format='json');assert response.status_code==201
        return response.json()['ejecucion']

    def annul_payload(order,payment,**extra):
        return {'id_orden':order.pk,'id_pago':payment['id_pago'],'clave_operacion':str(uuid.uuid4()),'motivo':'Registro capturado por error ficticio',**extra}

    def refund_payload(order,payment,monto='10.00',**extra):
        return {'id_orden':order.pk,'clave_operacion':str(uuid.uuid4()),'monto':monto,'metodo':'Transferencia',
                'motivo':'Dinero devuelto ficticio','aplicaciones':[{'id_pago':payment['id_pago'],'monto':monto}],**extra}

    def historical(order,monto='150.00'):
        verify_destination(connection)
        return Pagos.objects.create(id_orden=order,fecha=timezone.localdate(),monto=monto,metodo='Tarjeta')

    class FinanceTests(unittest.TestCase):
        def setUp(self):
            verify_destination(connection)
            self.atomic=transaction.atomic();self.atomic.__enter__();self.addCleanup(self.rollback)
            self.items=fixtures();self.actor,self.customer,self.car,self.orders,self.service=self.items
            self.order=self.orders[0];self.client=client_for(self.actor)
        def rollback(self):
            transaction.set_rollback(True);self.atomic.__exit__(None,None,None)
        def req(self,method,path,data=None):return getattr(self.client,method)(path,data,format='json')
        def pay(self,monto='40.00',order=None,**extra):return self.req('post','/api/pagos/',payment_payload(order or self.order,monto,**extra))
        def summary(self,order=None):
            result=self.req('get',f'/api/ordenestrabajo/{(order or self.order).pk}/resumen/');self.assertEqual(result.status_code,200);return result.json()
        def test_abonos_liquidacion_y_decimales(self):
            self.assertEqual(self.pay('33.33').status_code,201)
            self.assertEqual(self.pay('66.67').status_code,201)
            summary=self.summary();self.assertEqual((summary['cobrado_neto'],summary['saldo_pendiente'],summary['saldo_a_favor']),('100.00','0.00','0.00'))
            self.assertEqual(self.pay('0.01').status_code,409)
        def test_sin_cargos_no_hay_anticipos(self):
            self.assertEqual(self.pay(order=self.orders[1]).status_code,409)
            budget=self.req('post','/api/presupuestos/',{'id_orden':self.orders[1].pk,'partidas':[{'tipo':'servicio','id_servicio':self.service.pk,'cantidad':1}]})
            self.assertEqual(budget.status_code,201)
            self.assertEqual(self.pay(order=self.orders[1]).status_code,409)
        def test_importes_campos_metodos_y_uuid_invalidos(self):
            for amount in ['0','-1','0.001','NaN','Infinity','100000000.00']:
                self.assertEqual(self.pay(amount).status_code,400)
            for extra in [{'metodo':'Otro'},{'fecha':'2000-01-01'},{'usuario':self.actor.pk},{'clave_operacion':str(uuid.uuid1())},{'referencia':'x'*201},{'observacion':'x'*1001}]:
                self.assertEqual(self.pay(**extra).status_code,400)
            self.assertEqual(self.req('post','/api/pagos/',{'id_orden':self.order.pk,'monto':'1','metodo':'Efectivo'}).status_code,400)
        def test_metodos_referencia_observacion_y_fecha_servidor(self):
            for method in ['Efectivo','Tarjeta','Transferencia']:
                result=self.pay('1.23',metodo=method,referencia='Referencia ficticia',observacion='Observación ficticia')
                self.assertEqual(result.status_code,201);p=result.json()['resultado']
                self.assertEqual((p['usuario'],p['metodo'],p['referencia'],p['observacion'],p['origen']),(self.actor.pk,method,'Referencia ficticia','Observación ficticia','registrado'))
                self.assertTrue(p['registrado_en']);self.assertEqual(p['fecha'],str(timezone.now().astimezone(__import__('zoneinfo').ZoneInfo('America/Mexico_City')).date()))
        def test_terminada_cobra_cancelada_rechaza(self):
            self.assertEqual(finish(self.client,self.order.pk).status_code,201)
            payload=payment_payload(self.order);r=self.req('post','/api/pagos/',payload);self.assertEqual(r.status_code,201)
            # Otra orden histórica cancelada: no reabrir/cancelar la recién terminada.
            verify_destination(connection)
            old=Ordenestrabajo.objects.create(id_vehiculo=self.car,fecha=timezone.localdate(),estado='Cancelada',motivo='Histórica ficticia')
            self.assertEqual(self.pay(order=old).status_code,409)
            replay=self.req('post','/api/pagos/',payload);self.assertEqual(replay.status_code,200);self.assertEqual(replay.json()['resultado'],r.json()['resultado'])
        def test_historicos_no_reciben_atribuciones(self):
            p=historical(self.order,'30.45');original=Pagos.objects.filter(pk=p.pk).values().get()
            r=self.req('get',f'/api/pagos/{p.pk}/');self.assertEqual(r.status_code,200);body=r.json()
            self.assertEqual(body['origen'],'anterior')
            for field in ['usuario','registrado_en','referencia','observacion','clave_operacion']:self.assertIsNone(body[field])
            self.assertEqual(self.summary()['cobrado_neto'],'30.45')
            self.assertEqual(Pagos.objects.filter(pk=p.pk).values().get(),original)
        def test_anulacion_total_conserva_original_no_es_reembolso(self):
            p=self.pay('60.00').json()['resultado'];before=Pagos.objects.filter(pk=p['id_pago']).values().get()
            op=annul_payload(self.order,p)
            r=self.req('post','/api/anulaciones-pago/',op);self.assertEqual(r.status_code,201)
            self.assertEqual(r.json()['resultado']['monto'],'60.00')
            s=self.summary();self.assertEqual((s['pagos_recibidos'],s['total_anulado'],s['cobrado_neto'],s['saldo_pendiente'],s['total_reembolsado']),('60.00','60.00','0.00','100.00','0.00'))
            self.assertEqual(Pagos.objects.filter(pk=p['id_pago']).values().get(),before)
            self.assertEqual(self.req('post','/api/anulaciones-pago/',op).status_code,200)
            self.assertEqual(self.req('post','/api/anulaciones-pago/',annul_payload(self.order,p)).status_code,409)
        def test_historico_anulable_con_motivo_obligatorio(self):
            p={'id_pago':historical(self.order,'150.00').pk}
            for reason in ['', '   ', 'x'*1001]:self.assertEqual(self.req('post','/api/anulaciones-pago/',annul_payload(self.order,p,motivo=reason)).status_code,400)
            self.assertEqual(self.req('post','/api/anulaciones-pago/',annul_payload(self.order,p)).status_code,201)
            self.assertEqual(self.summary()['saldo_pendiente'],'100.00')
        def test_reembolso_parcial_historico_y_limite_favor(self):
            p={'id_pago':historical(self.order,'150.00').pk};op=refund_payload(self.order,p,'20.25')
            r=self.req('post','/api/reembolsos/',op);self.assertEqual(r.status_code,201)
            self.assertEqual(self.req('post','/api/reembolsos/',op).json()['resultado'],r.json()['resultado'])
            s=self.summary();self.assertEqual((s['pagos_vigentes'],s['total_reembolsado'],s['cobrado_neto'],s['saldo_a_favor']),('150.00','20.25','129.75','29.75'))
            self.assertEqual(self.req('post','/api/reembolsos/',refund_payload(self.order,p,'29.76')).status_code,409)
            self.assertEqual(self.req('post','/api/reembolsos/',refund_payload(self.order,p,'29.75')).status_code,201)
            self.assertEqual(self.summary()['saldo_a_favor'],'0.00')
        def test_reembolso_multipl_pago_y_disponibilidad_individual(self):
            p1=historical(self.order,'20.00');p2=historical(self.order,'150.00')
            op=refund_payload(self.order,{'id_pago':p1.pk},'50.00',aplicaciones=[{'id_pago':p1.pk,'monto':'20.00'},{'id_pago':p2.pk,'monto':'30.00'}])
            self.assertEqual(self.req('post','/api/reembolsos/',op).status_code,201)
            reverse={**op,'aplicaciones':list(reversed(op['aplicaciones']))};self.assertEqual(self.req('post','/api/reembolsos/',reverse).status_code,200)
            self.assertEqual(self.req('post','/api/reembolsos/',refund_payload(self.order,{'id_pago':p1.pk},'0.01')).status_code,409)
            self.assertEqual(self.req('post','/api/anulaciones-pago/',annul_payload(self.order,{'id_pago':p2.pk})).status_code,409)
        def test_anulado_no_reembolsable_y_sin_favor_no_se_devuelve(self):
            p=self.pay('50.00').json()['resultado']
            self.assertEqual(self.req('post','/api/reembolsos/',refund_payload(self.order,p)).status_code,409)
            self.assertEqual(self.req('post','/api/anulaciones-pago/',annul_payload(self.order,p)).status_code,201)
            historical(self.order,'150.00')
            self.assertEqual(self.req('post','/api/reembolsos/',refund_payload(self.order,p)).status_code,409)
        def test_reembolso_validaciones_suma_duplicados_motivos_y_campos(self):
            p={'id_pago':historical(self.order,'150.00').pk}
            for extra in [{'monto':'0'},{'motivo':' '},{'metodo':'Otro'},{'referencia':'x'*201},{'fecha':'2000-01-01'},
                          {'aplicaciones':[]},{'aplicaciones':[{'id_pago':p['id_pago'],'monto':'5.00'}]},
                          {'aplicaciones':[{'id_pago':p['id_pago'],'monto':'5'},{'id_pago':p['id_pago'],'monto':'5'}]},
                          {'aplicaciones':[{'id_pago':p['id_pago'],'monto':'0'}]},
                          {'aplicaciones':[{'id_pago':p['id_pago'],'monto':'10','usuario':self.actor.pk}]}]:
                self.assertEqual(self.req('post','/api/reembolsos/',refund_payload(self.order,p,**extra)).status_code,400)
        def test_pagos_de_otra_orden_y_no_existentes(self):
            p={'id_pago':historical(self.orders[1],'150.00').pk};historical(self.order,'150.00')
            self.assertEqual(self.req('post','/api/anulaciones-pago/',annul_payload(self.order,p)).status_code,400)
            self.assertEqual(self.req('post','/api/reembolsos/',refund_payload(self.order,p)).status_code,400)
            self.assertEqual(self.req('post','/api/anulaciones-pago/',annul_payload(self.order,{'id_pago':2147483647})).status_code,404)
            self.assertEqual(self.pay(id_orden=2147483647).status_code,404)
        def test_terminada_cancelada_permiten_reembolso_y_anulacion_sin_reabrir(self):
            for state in ['Terminada','Cancelada']:
                verify_destination(connection)
                old=Ordenestrabajo.objects.create(id_vehiculo=self.car,fecha=timezone.localdate(),estado=state,motivo='Histórica ficticia')
                Detalleorden.objects.create(id_orden=old,id_servicio=self.service,cantidad=2,precio_unitario='50')
                p={'id_pago':historical(old,'150.00').pk}
                self.assertEqual(self.req('post','/api/reembolsos/',refund_payload(old,p)).status_code,201)
                p2={'id_pago':historical(old,'2.00').pk}
                self.assertEqual(self.req('post','/api/anulaciones-pago/',annul_payload(old,p2)).status_code,201)
                old.refresh_from_db();self.assertEqual(old.estado,state)
        def test_ajustes_crean_favor_sin_reembolso_automatico(self):
            order=self.orders[1];execution=authorize_execute(self.client,order,self.service)
            p=self.pay('100.00',order=order).json()['resultado'];before=Pagos.objects.filter(pk=p['id_pago']).values().get()
            op={'id_orden':order.pk,'id_ejecucion':execution['id_ejecucion'],'clave_operacion':str(uuid.uuid4()),'tipo':'correccion_servicio','cantidad':1,'motivo':'Corrección ficticia'}
            self.assertEqual(self.req('post','/api/ajustes-ejecucion/',op).status_code,201)
            s=self.summary(order);self.assertEqual((s['total_orden'],s['cobrado_neto'],s['saldo_a_favor'],s['total_reembolsado']),('50.00','100.00','50.00','0.00'))
            self.assertEqual(self.req('post','/api/reembolsos/',refund_payload(order,p,'30.00')).status_code,201)
            self.assertEqual(self.summary(order)['saldo_a_favor'],'20.00')
            self.assertEqual(Pagos.objects.filter(pk=p['id_pago']).values().get(),before)
            self.assertEqual(self.req('patch',f'/api/ordenestrabajo/{order.pk}/',{'estado':'Cancelada'}).status_code,400)
        def test_clave_ligada_a_usuario_cuerpo_y_tipo_de_operacion(self):
            op=payment_payload(self.order);first=self.req('post','/api/pagos/',op)
            self.assertEqual(first.status_code,201)
            self.assertEqual(self.req('post','/api/pagos/',{**op,'monto':'20'}).status_code,409)
            p=first.json()['resultado'];self.assertEqual(self.req('post','/api/anulaciones-pago/',annul_payload(self.order,p,clave_operacion=op['clave_operacion'])).status_code,409)
            other=User.objects.create_user(username='otro_cob_'+str(self.actor.pk),password=None,is_superuser=True)
            self.client=client_for(other);self.assertEqual(self.req('post','/api/pagos/',op).status_code,409)
        def test_replay_reembolso_y_anulacion_inmutable_tras_cambios(self):
            p={'id_pago':historical(self.order,'150.00').pk};op=refund_payload(self.order,p)
            first=self.req('post','/api/reembolsos/',op);self.assertEqual(first.status_code,201)
            self.assertEqual(self.req('post','/api/reembolsos/',refund_payload(self.order,p)).status_code,201)
            self.assertEqual(self.req('post','/api/reembolsos/',op).json()['resultado'],first.json()['resultado'])
            for endpoint,ident in [('pagos',p['id_pago']),('reembolsos',first.json()['resultado']['id_reembolso'])]:
                for method in ['patch','put','delete']:self.assertEqual(self.req(method,f'/api/{endpoint}/{ident}/',{'monto':'1'}).status_code,405)
            p2=self.pay('1').status_code;self.assertEqual(p2,409)
            p3={'id_pago':historical(self.order,'1').pk};an=self.req('post','/api/anulaciones-pago/',annul_payload(self.order,p3)).json()['resultado']
            for method in ['patch','put','delete']:self.assertEqual(self.req(method,f"/api/anulaciones-pago/{an['id_anulacion']}/",{}).status_code,405)
        def test_permisos_independientes_no_se_amplia_recepcion(self):
            receipt=User.objects.create_user(username='recep_cob_'+str(self.actor.pk),password=None);receipt.groups.add(Group.objects.get(name='Recepción'))
            normal=User.objects.create_user(username='normal_cob_'+str(self.actor.pk),password=None)
            p=self.pay('1').json()['resultado']
            for user in [None,normal,receipt]:
                self.client=client_for(user)
                self.assertEqual(self.req('get',f'/api/cobros/?id_orden={self.order.pk}').status_code,403)
                self.assertEqual(self.req('get',f"/api/pagos/{p['id_pago']}/").status_code,403)
                self.assertEqual(self.pay('1').status_code,403)
                self.assertEqual(self.req('post','/api/anulaciones-pago/',annul_payload(self.order,p)).status_code,403)
                self.assertEqual(self.req('post','/api/reembolsos/',refund_payload(self.order,p)).status_code,403)
        def test_permisos_financieros_por_accion_y_superusuario(self):
            user=User.objects.create_user(username='lector_cob_'+str(self.actor.pk),password=None)
            user.user_permissions.add(Permission.objects.get(content_type__app_label='taller',content_type__model='pagos',codename='view_pagos'))
            self.client=client_for(User.objects.get(pk=user.pk));self.assertEqual(self.req('get',f'/api/cobros/?id_orden={self.order.pk}').status_code,200);self.assertEqual(self.pay('1').status_code,403)
            for code,permitted in [('add_pagos','cobrar'),('anular_pagos','anular'),('reembolsar_pagos','reembolsar')]:
                user.user_permissions.add(Permission.objects.get(content_type__app_label='taller',content_type__model='pagos',codename=code))
                self.client=client_for(User.objects.get(pk=user.pk));result=self.req('get',f'/api/cobros/?id_orden={self.order.pk}').json()['permisos'];self.assertTrue(result[permitted])
            admin=User.objects.create_user(username='admin_cob_'+str(self.actor.pk),password=None,is_superuser=True)
            self.client=client_for(admin);self.assertEqual(self.pay('1').status_code,201)
        def test_cada_accion_financiera_exige_su_permiso_en_la_api(self):
            p=historical(self.order,'150.00')
            for code in ['view_pagos','add_pagos','anular_pagos','reembolsar_pagos']:
                user=User.objects.create_user(username=code+'_'+str(self.actor.pk),password=None)
                user.user_permissions.add(*Permission.objects.filter(content_type__app_label='taller',content_type__model='pagos',codename__in=['view_pagos',code]))
                self.client=client_for(user)
                self.assertEqual(self.pay('1',order=self.orders[1]).status_code,409 if code=='add_pagos' else 403)
                self.assertEqual(self.req('post','/api/reembolsos/',refund_payload(self.order,{'id_pago':p.pk},'1')).status_code,201 if code=='reembolsar_pagos' else 403)
                # Otro pago sin reembolsos permite distinguir permiso de regla de negocio.
                other=historical(self.order,'1.00')
                self.assertEqual(self.req('post','/api/anulaciones-pago/',annul_payload(self.order,{'id_pago':other.pk})).status_code,201 if code=='anular_pagos' else 403)

        def test_csrf_guardia_pruebas_y_listas_por_orden(self):
            strict=APIClient(enforce_csrf_checks=True,HTTP_HOST='localhost');strict.force_login(self.actor)
            self.assertEqual(strict.post('/api/pagos/',payment_payload(self.order),format='json').status_code,403)
            with override_settings(RECEPCIONES_ENABLED=False):self.assertEqual(self.pay().status_code,403)
            with override_settings(RECEPCIONES_ORIGINAL_DATABASE=connection.settings_dict['NAME']):
                self.assertEqual(self.pay().status_code,403)
            for path in ['/api/cobros/','/api/pagos/','/api/anulaciones-pago/','/api/reembolsos/']:
                self.assertEqual(self.req('get',path).status_code,400)
                self.assertEqual(self.req('get',path+'?id_orden=abc').status_code,400)
        def test_atomicidad_cobro_y_reembolso_con_fallo(self):
            self.client.raise_request_exception=False
            op=payment_payload(self.order)
            with patch('taller.cobro_service.RegistrosCobro.objects.create',side_effect=RuntimeError('Fallo ficticio')):
                self.assertEqual(self.req('post','/api/pagos/',op).status_code,500)
            self.assertFalse(OperacionesCobro.objects.filter(pk=op['clave_operacion']).exists());self.assertEqual(Pagos.objects.filter(id_orden=self.order).count(),0)
            self.assertEqual(self.req('post','/api/pagos/',op).status_code,201)
            p={'id_pago':historical(self.order,'150').pk};op=refund_payload(self.order,p)
            with patch('taller.cobro_service.AplicacionesReembolso.objects.create',side_effect=RuntimeError('Fallo ficticio')):
                self.assertEqual(self.req('post','/api/reembolsos/',op).status_code,500)
            self.assertFalse(OperacionesCobro.objects.filter(pk=op['clave_operacion']).exists());self.assertEqual(Reembolsos.objects.filter(id_orden=self.order).count(),0)
            self.assertEqual(self.req('post','/api/reembolsos/',op).status_code,201)

    @contextmanager
    def committed(overpaid=False,execution=False):
        with transaction.atomic():
            lock_execution();items=fixtures();actor,_,_,orders,service=items
            p=historical(orders[0],'150.00') if overpaid else None
            e=authorize_execute(client_for(actor),orders[1],service) if execution else None
        try:yield items,p,e
        finally:
            with transaction.atomic():
                lock_execution()
                AplicacionesReembolso.objects.filter(id_orden__in=orders).delete();Reembolsos.objects.filter(id_orden__in=orders).delete()
                AnulacionesPago.objects.filter(id_orden__in=orders).delete();RegistrosCobro.objects.filter(id_orden__in=orders).delete();OperacionesCobro.objects.filter(id_orden__in=orders).delete();Pagos.objects.filter(id_orden__in=orders).delete()
                operations=AjustesEjecucion.objects.filter(id_orden__in=orders)
                MovimientosInventarioAjuste.objects.filter(ajuste__in=operations).delete();AjustesCargo.objects.filter(ajuste__in=operations).delete();operations.delete()
                Detalleorden.objects.filter(id_orden__in=orders).delete();EjecucionesOrden.objects.filter(id_orden__in=orders).delete()
                for b in Presupuestos.objects.filter(id_orden__in=orders).order_by('-version'):
                    DecisionesPresupuesto.objects.filter(presupuesto=b).delete();EventosPresupuesto.objects.filter(presupuesto=b).delete();PartidasPresupuesto.objects.filter(presupuesto=b).delete();b.delete()
                actor,customer,car,orders,service=items
                for order in orders:order.delete()
                Mecanicos.objects.filter(pk=orders[0].id_mecanico_id).delete()
                service.delete();car.delete();customer.delete();actor.delete()

    class RaceTests(unittest.TestCase):
        def race(self,actor,ops):
            barrier=Barrier(len(ops))
            def worker(op):
                try:
                    verify_destination(connections['default'])
                    with connections['default'].cursor() as c:c.execute("SET lock_timeout='5s'");c.execute("SET statement_timeout='10s'")
                    client=client_for(User.objects.get(pk=actor.pk));barrier.wait(timeout=8)
                    return getattr(client,op[0])(op[1],op[2],format='json').status_code
                finally:connections['default'].close()
            with ThreadPoolExecutor(max_workers=len(ops)) as pool:
                futures=[pool.submit(worker,op) for op in ops];return [f.result(timeout=20) for f in futures]
        def test_doble_pago_misma_clave(self):
            with committed() as (items,_,__):
                op=('post','/api/pagos/',payment_payload(items[3][0],'80'))
                self.assertEqual(sorted(self.race(items[0],[op,op])),[200,201]);self.assertEqual(Pagos.objects.filter(id_orden=items[3][0]).count(),1)
        def test_pagos_concurrentes_no_sobrepagan(self):
            with committed() as (items,_,__):
                ops=[('post','/api/pagos/',payment_payload(items[3][0],'60')) for _ in range(2)]
                self.assertEqual(sorted(self.race(items[0],ops)),[201,409])
        def test_doble_anulacion_misma_y_distinta_clave(self):
            for same in [True,False]:
                with committed(overpaid=True) as (items,p,_):
                    a=('post','/api/anulaciones-pago/',annul_payload(items[3][0],{'id_pago':p.pk}));b=a if same else ('post',a[1],annul_payload(items[3][0],{'id_pago':p.pk}))
                    self.assertEqual(sorted(self.race(items[0],[a,b])),[200,201] if same else [201,409]);self.assertEqual(AnulacionesPago.objects.filter(pago=p).count(),1)
        def test_doble_reembolso_misma_clave(self):
            with committed(overpaid=True) as (items,p,_):
                a=('post','/api/reembolsos/',refund_payload(items[3][0],{'id_pago':p.pk},'30'))
                self.assertEqual(sorted(self.race(items[0],[a,a])),[200,201]);self.assertEqual(Reembolsos.objects.filter(id_orden=items[3][0]).count(),1)
        def test_reembolsos_compiten_saldo_favor(self):
            with committed(overpaid=True) as (items,p,_):
                ops=[('post','/api/reembolsos/',refund_payload(items[3][0],{'id_pago':p.pk},'30')) for _ in range(2)]
                self.assertEqual(sorted(self.race(items[0],ops)),[201,409])
        def test_reembolsos_compiten_importe_disponible_del_mismo_pago(self):
            with committed(overpaid=True) as (items,p,_):
                with transaction.atomic():
                    lock_order(items[3][0].pk);historical(items[3][0],'200.00')
                ops=[('post','/api/reembolsos/',refund_payload(items[3][0],{'id_pago':p.pk},'100')) for _ in range(2)]
                self.assertEqual(sorted(self.race(items[0],ops)),[201,409])

        def test_anulacion_frente_reembolso(self):
            with committed(overpaid=True) as (items,p,_):
                a=('post','/api/anulaciones-pago/',annul_payload(items[3][0],{'id_pago':p.pk}));b=('post','/api/reembolsos/',refund_payload(items[3][0],{'id_pago':p.pk}))
                self.assertEqual(sorted(self.race(items[0],[a,b])),[201,409])
        def test_cobro_frente_ajuste_cargo(self):
            with committed(execution=True) as (items,_,e):
                order=items[3][1]
                a=('post','/api/pagos/',payment_payload(order,'80'))
                b=('post','/api/ajustes-ejecucion/',{'id_orden':order.pk,'id_ejecucion':e['id_ejecucion'],'cantidad':1,'tipo':'correccion_servicio','motivo':'Carrera ficticia','clave_operacion':str(uuid.uuid4())})
                self.assertIn(self.race(items[0],[a,b]),[[201,201],[409,201]])
        def test_reembolso_frente_ajuste_cargo(self):
            with committed(execution=True) as (items,_,e):
                order=items[3][1]
                with transaction.atomic():lock_order(order.pk);p=historical(order,'100')
                a=('post','/api/reembolsos/',refund_payload(order,{'id_pago':p.pk},'50'))
                b=('post','/api/ajustes-ejecucion/',{'id_orden':order.pk,'id_ejecucion':e['id_ejecucion'],'cantidad':1,'tipo':'correccion_servicio','motivo':'Carrera ficticia','clave_operacion':str(uuid.uuid4())})
                self.assertIn(self.race(items[0],[a,b]),[[201,201],[409,201]])
        def test_cancelacion_frente_cobro_sin_nuevas_reglas_estado(self):
            with committed() as (items,_,__):
                a=('post','/api/pagos/',payment_payload(items[3][0],'40'))
                b=('patch',f'/api/ordenestrabajo/{items[3][0].pk}/',{'estado':'Cancelada'})
                self.assertEqual(self.race(items[0],[a,b]),[201,400])

    before=signature()
    try:
        suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(FinanceTests),unittest.defaultTestLoader.loadTestsFromTestCase(RaceTests)])
        result=unittest.TextTestRunner(verbosity=2).run(suite)
        preserved=signature()==before
        print(json.dumps({'test_database_verified':True,'tests_run':result.testsRun,'passed':result.wasSuccessful(),'existing_records_preserved':preserved,'fictitious_records_removed':preserved,'concurrency_separate_connections':True}))
        return 0 if result.wasSuccessful() and preserved else 1
    finally:connections.close_all()


if __name__=='__main__':
    try:sys.exit(main())
    except Exception as exc:
        print(f'Pruebas detenidas: {type(exc).__name__}; detalles sensibles omitidos.',file=sys.stderr);sys.exit(1)
