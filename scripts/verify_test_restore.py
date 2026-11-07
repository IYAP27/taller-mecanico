#!/usr/bin/env python3
"""Verificar una restauración ya hecha, sin volver a restaurar ni escribir en BD."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

from prepare_test_database import (
    ROOT, PreparationError, catalog, counts, digest, exclusive_write,
    fingerprint, logical_catalog, query,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    manifest_path = args.manifest.resolve()
    manifest = json.loads(manifest_path.read_text())
    report_path = manifest_path.with_name("verification_after_review.json")
    if report_path.exists():
        raise PreparationError("Ya existe un informe de revisión; se conserva sin sobrescribir.")
    sys.path.insert(0, str(ROOT / "backend"))
    from config.settings import DATABASES
    import psycopg
    from psycopg import sql

    cfg = DATABASES["default"]
    name = manifest["test_database"]
    if not re.fullmatch(r"taller_pruebas_[a-z0-9_]+",name) or name == cfg["NAME"]:
        raise PreparationError("El destino no es una base de pruebas independiente.")
    if digest(manifest["archive"]) != manifest["archive_sha256"]:
        raise PreparationError("El SHA-256 del respaldo no coincide.")
    connections = []
    def connect(database):
        conn = psycopg.connect(dbname=database,user=cfg["USER"],password=cfg["PASSWORD"],host=cfg["HOST"],port=cfg["PORT"],connect_timeout=8,options="-c default_transaction_read_only=on -c lock_timeout=10000 -c statement_timeout=120000")
        conn.read_only = True
        conn.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
        connections.append(conn)
        return conn
    try:
        source, target = connect(cfg["NAME"]), connect(name)
        original, restored = catalog(source), catalog(target)
        unchanged = {key:fingerprint(value)==manifest["catalog_sha256"][key] for key,value in original.items()}
        if not all(unchanged.values()):
            raise PreparationError("El esquema original cambió desde la instantánea; requiere revisión específica.")
        left, right = logical_catalog(original), logical_catalog(restored)
        matches = {key:left[key]==right[key] for key in left}
        restored_counts = counts(target,restored["tables"],sql)
        row_counts_match = restored_counts == manifest["source_counts"]
        sequence_checks = []
        for row in restored["sequences"]:
            schema,sequence,_,_,increment,_,_,_,cycle,table_schema,table,column,_ = row
            if table is None or increment<=0 or cycle:
                raise PreparationError("Hay una secuencia que necesita revisión específica.")
            last,called = query(target,sql.SQL("SELECT last_value,is_called FROM {}.{}").format(sql.Identifier(schema),sql.Identifier(sequence)))[0]
            maximum = query(target,sql.SQL("SELECT max({}) FROM {}.{}").format(sql.Identifier(column),sql.Identifier(table_schema),sql.Identifier(table)))[0][0]
            sequence_checks.append({"sequence":f"{schema}.{sequence}","safe_next_value":maximum is None or (last>=maximum if called else last>maximum)})
        report = {
            "verified_utc":datetime.now(timezone.utc).isoformat(),
            "status":"verified" if all(matches.values()) and row_counts_match and all(row["safe_next_value"] for row in sequence_checks) else "failed",
            "test_database":name,
            "archive":manifest["archive"],
            "archive_sha256":manifest["archive_sha256"],
            "archive_sha256_matches":True,
            "source_catalog_still_matches_snapshot":unchanged,
            "catalog_matches":matches,
            "logical_catalog_sha256":{key:fingerprint(value) for key,value in left.items()},
            "catalog_counts":{key:len(value) for key,value in original.items()},
            "row_counts_match":row_counts_match,
            "source_snapshot_counts":manifest["source_counts"],
            "restored_counts":restored_counts,
            "sequences_checked":sequence_checks,
            "original_configuration_unchanged":manifest["original_configuration_unchanged"],
            "normalization_review":[
                "Columnas: ordinal lógico; se omiten huecos físicos de columnas eliminadas en django_content_type.",
                "CHECK: conversión varchar[] a text[] equivalente a convertir cada literal a text, en citas.estado, ordenestrabajo.estado y pagos.metodo.",
                "Triggers internos: nombres generados por PostgreSQL; se comparan definición, tabla, habilitación y cantidad."
            ],
            "pending":["Pruebas funcionales de la aplicación y concurrencia.","Verificación criptográfica del contenido fila por fila.","Copia cifrada fuera del servidor y política de retención.","Respaldo de roles/globales y configuración del servidor para recuperación en otro servidor."]
        }
        exclusive_write(report_path,json.dumps(report,ensure_ascii=False,indent=2)+"\n")
        if report["status"] != "verified":
            raise PreparationError("Persisten diferencias lógicas; informe guardado sin seleccionar la copia.")
        test_env=ROOT / "backend/.env.pruebas"
        if test_env.exists():
            if f"DB_TEST_NAME={name}" not in test_env.read_text().splitlines():
                raise PreparationError("La configuración de pruebas existente apunta a otro destino; se conserva.")
        else:
            exclusive_write(test_env,f"# Copia restaurada y verificada; sin credenciales.\nDB_TEST_NAME={name}\n")
        print(json.dumps({"status":"verified","report":str(report_path),"test_database":name,"tables_checked":len(restored_counts),"all_row_counts_match":row_counts_match,"catalog_matches":matches,"sequences_checked":len(sequence_checks)},ensure_ascii=False))
    finally:
        for conn in connections:
            conn.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        message=str(exc) if isinstance(exc,PreparationError) else f"{type(exc).__name__}; SQLSTATE={getattr(exc,'sqlstate',None)}; detalles sensibles omitidos"
        print(f"Verificación detenida: {message}",file=sys.stderr)
        sys.exit(1)
