#!/usr/bin/env python3
"""Reproduce 011→012 únicamente en un PostgreSQL temporal verificado."""
from pathlib import Path
from test_db_guard import test_configuration,verify_destination

def main():
    test_configuration()
    from django.db import connection
    verify_destination(connection)
    with connection.cursor() as c:
        c.execute('SELECT (SELECT count(*) FROM clientes)+(SELECT count(*) FROM vehiculos)');assert c.fetchone()[0]==0
        c.execute('ALTER TABLE public.clientes DROP CONSTRAINT clientes_rfc_check, DROP COLUMN rfc')
        c.execute('ALTER TABLE public.vehiculos DROP COLUMN numero_serie_motor')
        c.execute("INSERT INTO clientes(nombre,telefono) VALUES('ETAPA4 Histórico ficticio','5550000000') RETURNING id_cliente");customer=c.fetchone()[0]
        c.execute("INSERT INTO vehiculos(id_cliente,placas,marca,modelo,anio,motorizacion) VALUES(%s,'E4-SQL','Ficticia','Prueba',2024,'Motor anterior') RETURNING id_vehiculo",[customer]);car=c.fetchone()[0]
        c.execute("INSERT INTO citas(id_vehiculo,fecha,horario,motivo) VALUES(%s,current_date,'09:00','ETAPA4 Cita anterior') RETURNING folio",[car]);folio=c.fetchone()[0]
        c.execute('SELECT id_cliente,nombre,telefono FROM clientes');before=c.fetchall()
    verify_destination(connection)
    source=(Path(__file__).resolve().parents[1]/'database/changes/012_rfc_serie_motor.sql').read_text()
    with connection.cursor() as c:
        c.execute(source)
        c.execute('SELECT id_cliente,nombre,telefono FROM clientes');assert c.fetchall()==before
        c.execute('SELECT rfc FROM clientes');assert c.fetchone()==(None,)
        c.execute('SELECT numero_serie_motor,motorizacion FROM vehiculos');assert c.fetchone()==(None,'Motor anterior')
        c.execute('SELECT folio FROM citas');assert c.fetchone()==(folio,)
    print('SQL 012: datos históricos intactos, RFC y serie nulos; folio de SQL 011 conservado.')
if __name__=='__main__':main()
