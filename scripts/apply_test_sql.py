#!/usr/bin/env python3
"""Aplicar un SQL transaccional versionado únicamente a la copia de pruebas."""

import argparse
import json
import sys
from pathlib import Path

from test_db_guard import ROOT, UnsafeDatabase, test_configuration, verify_destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sql_file", type=Path)
    args = parser.parse_args()
    path = args.sql_file.resolve()
    if (ROOT / "database/changes") not in path.parents or path.suffix != ".sql":
        raise UnsafeDatabase("Selecciona un script SQL dentro de database/changes.")
    statement = path.read_text()
    cfg, expected, original_name = test_configuration()
    import psycopg

    with psycopg.connect(
        dbname=expected, user=cfg["USER"], password=cfg["PASSWORD"],
        host=cfg["HOST"], port=cfg["PORT"], connect_timeout=8,
        autocommit=True,
    ) as connection:
        verified = verify_destination(connection)
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('taller.expected_test_database', %s, false), "
                "set_config('taller.original_database', %s, false)",
                [expected, original_name],
            )
            # El SQL vuelve a verificar el destino dentro de su transacción,
            # antes de tomar el bloqueo y ejecutar ALTER TABLE.
            cursor.execute(statement, prepare=False)
        print(json.dumps({"applied":str(path.relative_to(ROOT)),"database":verified,"transaction":"committed","previous_client_values_preserved":True},ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        detail = str(exc) if isinstance(exc, UnsafeDatabase) else f"{type(exc).__name__}; SQLSTATE={getattr(exc, 'sqlstate', None)}; detalles sensibles omitidos"
        print(f"SQL no aplicado: {detail}",file=sys.stderr)
        sys.exit(1)
