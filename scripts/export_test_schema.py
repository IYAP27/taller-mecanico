#!/usr/bin/env python3
"""Actualizar la referencia sin datos desde .env.pruebas; conservar la base histórica."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import uuid

from test_db_guard import ROOT, test_configuration, verify_destination
from prepare_test_database import review_schema, exclusive_write


def main():
    cfg, expected, _ = test_configuration()
    from config.settings import SECRET_KEY
    import psycopg
    with psycopg.connect(dbname=expected,user=cfg["USER"],password=cfg["PASSWORD"],host=cfg["HOST"],port=cfg["PORT"],connect_timeout=8,options="-c default_transaction_read_only=on") as connection:
        verify_destination(connection)
    env = os.environ.copy()
    env.update(PGHOST=cfg["HOST"],PGPORT=str(cfg["PORT"]),PGUSER=cfg["USER"],PGPASSWORD=cfg["PASSWORD"],PGDATABASE=expected,PGOPTIONS="-c default_transaction_read_only=on")
    with TemporaryDirectory(prefix="taller-schema-") as temporary:
        path = Path(temporary)/"schema.sql"
        result = subprocess.run(["pg_dump","--schema-only","--no-owner","--no-privileges","--no-comments","--no-security-labels","--no-publications","--no-subscriptions","--no-password",f"--file={path}"],env=env,capture_output=True)
        if result.returncode:
            raise RuntimeError("pg_dump no pudo exportar el esquema; detalles sensibles omitidos.")
        reviewed = review_schema(path.read_bytes(),cfg,SECRET_KEY)
    reference = ROOT/"database/schema.sql"
    baseline = ROOT/"database/schema_baseline.sql"
    if not baseline.exists():
        previous = review_schema(reference.read_bytes(),cfg,SECRET_KEY)
        exclusive_write(baseline,previous,0o644)
    # Sustitución atómica del archivo de referencia, tras revisar su contenido.
    staging = reference.with_name(".schema-"+uuid.uuid4().hex+".partial")
    try:
        exclusive_write(staging,reviewed,0o644)
        staging.replace(reference)
    finally:
        staging.unlink(missing_ok=True)
    print(json.dumps({"database":expected,"schema_reference":"database/schema.sql","historical_baseline":"database/schema_baseline.sql","schema_only_reviewed":True,"sha256":hashlib.sha256(reviewed).hexdigest()},ensure_ascii=False))


if __name__ == "__main__":
    try:main()
    except Exception as exc:
        print(f"Exportación detenida: {type(exc).__name__}; detalles sensibles omitidos.",file=sys.stderr)
        sys.exit(1)
