#!/usr/bin/env python3
"""Suite de reglas vigentes. Ejecutar dentro de pg_virtualenv -t, jamás contra Supabase."""
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

ROOT=Path(__file__).resolve().parents[1]
SCRIPTS=['check_clientes.py','check_compatibilidad.py','check_recepciones.py','check_areas.py',
    'check_presupuestos.py','check_ejecucion.py','check_ajustes.py','check_cobros.py',
    'check_ciclo.py','check_mecanico_orden.py','check_buscador.py','check_inicio.py','check_recepcion_journal_db.py','check_citas.py','check_identificacion.py','check_completar_demo.py']

if __name__=='__main__':
    cluster=Path(os.environ.get('PG_CLUSTER_CONF_ROOT','/no-cluster')).resolve()
    if not str(cluster).startswith('/tmp/pg_virtualenv.') or not cluster.exists():
        raise SystemExit('Ejecutar: pg_virtualenv -t backend/.venv/bin/python -B scripts/run_regressions.py')
    os.environ['TALLER_TEST_ID']=str(uuid.uuid4())
    for name in SCRIPTS:
        r=subprocess.run([sys.executable,'-B',str(ROOT/'scripts'/name)],cwd=ROOT,capture_output=True,text=True)
        if r.returncode:
            print(name+': FALLÓ');print(r.stdout[-3000:]);print(r.stderr[-5000:]);sys.exit(1)
        print(name+': correcto',flush=True)
        for line in r.stdout.splitlines():
            if line.startswith('{'):
                try:
                    data=json.loads(line)
                    if 'tests_run' in data:print('  pruebas:',data['tests_run'],flush=True)
                except ValueError:pass
    print('Regresiones completas en clúster aislado; sin cambios en Supabase.')
