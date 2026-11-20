#!/usr/bin/env python3
"""Reconstruye únicamente la fixture 010 vacía en un clúster temporal y prueba SQL 011."""
from pathlib import Path
from test_db_guard import test_configuration,verify_destination

def main():
    test_configuration()
    from django.db import connection
    verify_destination(connection)
    with connection.cursor() as c:
        c.execute('SELECT count(*) FROM public.citas');assert c.fetchone()[0]==0
        c.execute('SELECT count(*) FROM public.recepciones');assert c.fetchone()[0]==0
        for sql in [
          'DROP TRIGGER recepcion_validar_cita ON public.recepciones',
          'DROP TRIGGER cita_conservar_vehiculo ON public.citas',
          'DROP TRIGGER orden_conservar_cita ON public.ordenestrabajo',
          'DROP FUNCTION public.validar_cita_recepcion()',
          'DROP TABLE public.eventoscita',
          'ALTER TABLE public.recepciones DROP CONSTRAINT recepcion_cita_operacion_check, DROP COLUMN id_cita, DROP COLUMN cita_operacion, DROP COLUMN cita_huella',
          "ALTER TABLE public.citas DROP COLUMN folio, ALTER COLUMN estado DROP DEFAULT, DROP CONSTRAINT citas_estado_check, ADD CONSTRAINT citas_estado_check CHECK(estado IN ('Programada','Atendida','Cancelada'))",
        ]:c.execute(sql)
        c.execute("INSERT INTO public.clientes(nombre,telefono) VALUES('ETAPA3 SQL Ficticio','5550000000') RETURNING id_cliente");customer=c.fetchone()[0]
        c.execute("INSERT INTO public.vehiculos(id_cliente,placas,marca,modelo,anio) VALUES(%s,'SQL-ETAPA3','Ficticia','Pruebas',2024) RETURNING id_vehiculo",[customer]);car=c.fetchone()[0]
        for estado in ['Programada','Atendida','Cancelada']:
            c.execute("INSERT INTO public.citas(id_vehiculo,fecha,horario,motivo,estado) VALUES(%s,current_date,'09:00','Histórico ficticio',%s)",[car,estado])
        c.execute('SELECT id_cita,estado,fecha,horario,motivo FROM public.citas ORDER BY id_cita');before=c.fetchall()
    verify_destination(connection)
    script=(Path(__file__).resolve().parents[1]/'database/changes/011_citas_recepcion.sql').read_text()
    with connection.cursor() as c:
        c.execute(script)
        c.execute('SELECT id_cita,estado,fecha,horario,motivo FROM public.citas ORDER BY id_cita');assert before==c.fetchall()
        c.execute('SELECT count(*),count(DISTINCT folio) FROM public.citas');assert c.fetchone()==(3,3)
        c.execute('SELECT count(*) FROM public.eventoscita');assert c.fetchone()[0]==0
        c.execute("SELECT count(*) FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a WHERE p.oid='public.validar_cita_recepcion()'::regprocedure AND a.grantee=0 AND a.privilege_type='EXECUTE'");assert c.fetchone()[0]==0
        c.execute('SELECT count(*) FROM public.recepciones WHERE id_cita IS NOT NULL');assert c.fetchone()[0]==0
    print('SQL 011 aplicado sobre fixture 010: estados, fechas y motivos intactos; folios únicos; sin eventos ni vínculos ficticios.')
if __name__=='__main__':main()
