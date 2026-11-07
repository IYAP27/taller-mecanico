#!/usr/bin/env python3
"""Respaldo completo, restauración nueva y verificación sin mostrar registros.

Ejecutar con backend/.venv/bin/python -B. No instala paquetes ni ejecuta
migraciones. La conexión a la base original es siempre de solo lectura.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
USER_SCHEMAS = "n.nspname NOT IN ('pg_catalog','information_schema') AND n.nspname NOT LIKE 'pg_toast%%' AND n.nspname NOT LIKE 'pg_temp%%'"


class PreparationError(Exception):
    pass


def exclusive_write(path, data, mode=0o600):
    path = Path(path)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode), "wb") as out:
        out.write(data if isinstance(data, bytes) else data.encode("utf-8"))


def digest(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def run_tool(args, env):
    result = subprocess.run(args, env=env, capture_output=True, check=False)
    if result.returncode:
        # stderr puede incluir nombres de roles, conexión o valores de registros.
        text = result.stderr.decode("utf-8", errors="replace").lower()
        reason = "falló; detalles sensibles omitidos"
        for phrase, description in [
            ("permission denied", "permiso insuficiente"),
            ("connection refused", "conexión rechazada"),
            ("authentication failed", "autenticación rechazada"),
            ("already exists", "el destino ya existe; no se sobrescribió"),
            ("lock timeout", "tiempo de espera de bloqueo agotado"),
            ("no space left", "espacio insuficiente"),
        ]:
            if phrase in text:
                reason = description
                break
        raise PreparationError(f"{args[0]}: {reason} (salida {result.returncode}).")
    return result.stdout


def query(conn, statement, params=None):
    with conn.cursor() as cursor:
        cursor.execute(statement, params)
        return cursor.fetchall() if cursor.description else []


def catalog(conn):
    statements = {
        "tables": f"SELECT n.nspname,c.relname,c.relkind,c.relpersistence,c.relrowsecurity,c.relforcerowsecurity FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace WHERE {USER_SCHEMAS} AND c.relkind IN ('r','p','f') ORDER BY 1,2",
        "columns": f"SELECT n.nspname,c.relname,a.attnum,a.attname,pg_catalog.format_type(a.atttypid,a.atttypmod),a.attnotnull,a.attidentity,a.attgenerated,pg_catalog.pg_get_expr(d.adbin,d.adrelid) FROM pg_catalog.pg_attribute a JOIN pg_catalog.pg_class c ON c.oid=a.attrelid JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace LEFT JOIN pg_catalog.pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum WHERE {USER_SCHEMAS} AND c.relkind IN ('r','p','f') AND a.attnum>0 AND NOT a.attisdropped ORDER BY 1,2,3",
        "constraints": f"SELECT n.nspname,c.relname,k.conname,k.contype,k.convalidated,k.condeferrable,k.condeferred,pg_catalog.pg_get_constraintdef(k.oid,true) FROM pg_catalog.pg_constraint k JOIN pg_catalog.pg_class c ON c.oid=k.conrelid JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace WHERE {USER_SCHEMAS} ORDER BY 1,2,3",
        "indexes": f"SELECT n.nspname,c.relname,ic.relname,i.indisprimary,i.indisunique,i.indisvalid,i.indisready,pg_catalog.pg_get_indexdef(i.indexrelid) FROM pg_catalog.pg_index i JOIN pg_catalog.pg_class c ON c.oid=i.indrelid JOIN pg_catalog.pg_class ic ON ic.oid=i.indexrelid JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace WHERE {USER_SCHEMAS} ORDER BY 1,2,3",
        "sequences": f"SELECT n.nspname,c.relname,pg_catalog.format_type(s.seqtypid,NULL),s.seqstart,s.seqincrement,s.seqmin,s.seqmax,s.seqcache,s.seqcycle,tn.nspname,t.relname,a.attname,d.deptype FROM pg_catalog.pg_sequence s JOIN pg_catalog.pg_class c ON c.oid=s.seqrelid JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace LEFT JOIN pg_catalog.pg_depend d ON d.classid='pg_catalog.pg_class'::pg_catalog.regclass AND d.objid=c.oid AND d.refclassid='pg_catalog.pg_class'::pg_catalog.regclass AND d.deptype IN ('a','i') LEFT JOIN pg_catalog.pg_class t ON t.oid=d.refobjid LEFT JOIN pg_catalog.pg_namespace tn ON tn.oid=t.relnamespace LEFT JOIN pg_catalog.pg_attribute a ON a.attrelid=t.oid AND a.attnum=d.refobjsubid WHERE {USER_SCHEMAS} ORDER BY 1,2",
        "views": f"SELECT n.nspname,c.relname,c.relkind,pg_catalog.pg_get_viewdef(c.oid,true) FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace WHERE {USER_SCHEMAS} AND c.relkind IN ('v','m') ORDER BY 1,2",
        "functions": f"SELECT n.nspname,p.proname,pg_catalog.pg_get_function_identity_arguments(p.oid),pg_catalog.pg_get_functiondef(p.oid) FROM pg_catalog.pg_proc p JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace WHERE {USER_SCHEMAS} AND p.prokind IN ('f','p','w') ORDER BY 1,2,3",
        "triggers": f"SELECT n.nspname,c.relname,t.tgname,t.tgisinternal,t.tgenabled,pg_catalog.pg_get_triggerdef(t.oid,true) FROM pg_catalog.pg_trigger t JOIN pg_catalog.pg_class c ON c.oid=t.tgrelid JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace WHERE {USER_SCHEMAS} ORDER BY 1,2,3",
        "extensions": "SELECT e.extname,e.extversion,n.nspname FROM pg_catalog.pg_extension e JOIN pg_catalog.pg_namespace n ON n.oid=e.extnamespace ORDER BY 1",
    }
    return {key: query(conn, sql) for key, sql in statements.items()}


def logical_catalog(value):
    """Normalizar únicamente diferencias físicas conocidas de pg_dump/restore.

    Se conserva el orden lógico de las columnas. Los CHECK solo se normalizan
    cuando son listas literales de varchar convertidas a text; no se simplifica
    SQL arbitrario. Los nombres de triggers del usuario se comparan literalmente.
    """
    result = {key: list(rows) for key, rows in value.items()}
    ordinals = {}
    columns = []
    for row in value["columns"]:
        key = row[:2]
        ordinals[key] = ordinals.get(key, 0) + 1
        columns.append((*key, ordinals[key], *row[3:]))
    result["columns"] = columns
    constraints = []
    literal = r"'((?:''|[^'])*)'::character varying(?:::text)?"
    for row in value["constraints"]:
        expression = row[-1]
        match = re.fullmatch(r"CHECK \((\w+)::text = ANY \(ARRAY\[(.*?)\](?:::text\[\])?\)\)", expression)
        if row[3] == "c" and match:
            body = match.group(2)
            remainder = re.sub(literal, "", body)
            if re.fullmatch(r"\s*(?:,\s*)*", remainder):
                values = re.findall(literal, body)
                if values:
                    expression = ("literal_text_membership", match.group(1), tuple(values))
        constraints.append((*row[:-1], expression))
    result["constraints"] = constraints
    triggers = []
    for row in value["triggers"]:
        if row[3]:
            triggers.append((*row[:2], "__internal_trigger__", *row[3:5], row[5].replace(row[2], "__internal_trigger__")))
        else:
            triggers.append(row)
    result["triggers"] = sorted(triggers, key=lambda row: json.dumps(row, default=str))
    return result


def counts(conn, tables, sql):
    result = {}
    for schema, table, kind, *_ in tables:
        if kind == "f":
            raise PreparationError("Se detectó una tabla externa; requiere un plan de respaldo específico.")
        statement = sql.SQL("SELECT count(*) FROM {}.{}").format(sql.Identifier(schema), sql.Identifier(table))
        result[f"{schema}.{table}"] = query(conn, statement)[0][0]
    return result


def review_schema(data, cfg, local_secret):
    text = data.decode("utf-8")
    if re.search(r"(?im)^\s*(COPY\s+.+FROM\s+stdin|INSERT\s+INTO|GRANT\s|REVOKE\s|ALTER\s+.+OWNER\s+TO|CREATE\s+(USER|ROLE)\s)", text):
        raise PreparationError("El SQL de esquema requiere revisión adicional: incluye instrucciones no permitidas.")
    if re.search(r"(?i)\b(password|secret_key|access_token|api_key)\s*(=|TO)\s*'[^']+'", text):
        raise PreparationError("El SQL de esquema contiene una posible asignación sensible.")
    for value in (cfg.get("PASSWORD"), local_secret):
        if value and (len(value) >= 8 and value in text or "'" + value.replace("'", "''") + "'" in text):
            raise PreparationError("Se detectó un secreto local en el SQL; no se exportó al proyecto.")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup-root", type=Path, required=True, help="Directorio privado fuera del repositorio")
    parser.add_argument("--test-name", help="Nombre nuevo con prefijo taller_pruebas_; nunca se sobrescribe")
    parser.add_argument("--schema-output", type=Path, default=ROOT / "database" / "schema.sql")
    args = parser.parse_args()
    backup_root = args.backup_root.expanduser().resolve()
    if backup_root == ROOT or ROOT in backup_root.parents:
        raise PreparationError("El respaldo debe quedar fuera del repositorio.")
    schema_output = args.schema_output.resolve()
    if ROOT not in schema_output.parents or schema_output.exists():
        raise PreparationError("El archivo SQL debe ser nuevo y estar dentro del proyecto.")
    test_env = ROOT / "backend" / ".env.pruebas"
    if test_env.exists():
        raise PreparationError("Ya existe backend/.env.pruebas; se conserva sin cambios.")

    sys.path.insert(0, str(ROOT / "backend"))
    from config.settings import DATABASES, SECRET_KEY
    import psycopg
    from psycopg import sql

    cfg = DATABASES["default"].copy()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    test_name = args.test_name or f"taller_pruebas_{stamp.lower()}_{secrets.token_hex(3)}"
    if not re.fullmatch(r"taller_pruebas_[a-z0-9_]+", test_name) or len(test_name) > 63 or test_name == cfg["NAME"]:
        raise PreparationError("El nombre de pruebas debe ser nuevo, distinto del original y tener el prefijo requerido.")
    for tool in ("pg_dump", "pg_restore"):
        version = subprocess.run([tool, "--version"], capture_output=True, check=True).stdout.decode()
        if not re.search(r"PostgreSQL\) 16\.", version):
            raise PreparationError("Este procedimiento fue preparado para clientes PostgreSQL 16.")

    original_files = {p: digest(p) for p in [ROOT / "backend/.env", ROOT / "backend/config/settings.py"] if p.exists()}
    if backup_root.is_symlink():
        raise PreparationError("El directorio de respaldo no debe ser un enlace simbólico.")
    backup_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if backup_root.stat().st_uid != os.getuid() or backup_root.stat().st_mode & 0o077:
        raise PreparationError("El directorio de respaldo debe pertenecer al usuario y tener permisos 0700.")
    folder = backup_root / f"{stamp}_{secrets.token_hex(3)}"
    folder.mkdir(mode=0o700)
    manifest_path = folder / "verification.json"
    manifest = {"created_utc":stamp,"test_database":test_name,"backup_directory":str(folder),"status":"started","source_access":"READ ONLY, REPEATABLE READ; SELECT y exportación de snapshot","application_changes":False}
    connections = []
    def connect(database, readonly=True, autocommit=False):
        conn = psycopg.connect(dbname=database,user=cfg["USER"],password=cfg["PASSWORD"],host=cfg["HOST"],port=cfg["PORT"],connect_timeout=8,autocommit=autocommit,options=("-c default_transaction_read_only=on " if readonly else "") + "-c lock_timeout=10000 -c statement_timeout=120000")
        if not autocommit:
            conn.read_only = readonly
            conn.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
        connections.append(conn)
        return conn
    def tool_env(database, readonly=True):
        env = os.environ.copy()
        env.update(PGHOST=str(cfg["HOST"]),PGPORT=str(cfg["PORT"]),PGUSER=cfg["USER"],PGPASSWORD=cfg["PASSWORD"],PGDATABASE=database,PGAPPNAME="taller_backup_restore",PGOPTIONS="-c lock_timeout=10000" + (" -c default_transaction_read_only=on" if readonly else ""))
        return env
    try:
        source = connect(cfg["NAME"])
        safety = query(source, "SELECT current_setting('server_version'),current_setting('transaction_read_only'),current_setting('transaction_isolation')")[0]
        if safety[1:] != ("on", "repeatable read") or not safety[0].startswith("16."):
            raise PreparationError("La conexión original no cumple las condiciones de seguridad/versiones.")
        manifest["server_version"] = safety[0]
        snapshot = query(source,"SELECT pg_catalog.pg_export_snapshot()")[0][0]
        source_catalog = catalog(source)
        manifest["source_counts"] = counts(source,source_catalog["tables"],sql)
        manifest["catalog_counts"] = {key:len(value) for key,value in source_catalog.items()}
        manifest["catalog_sha256"] = {key:fingerprint(value) for key,value in source_catalog.items()}
        locale = query(source,"SELECT pg_catalog.pg_encoding_to_char(encoding),datcollate,datctype,datlocprovider,daticulocale FROM pg_catalog.pg_database WHERE datname=current_database()")[0]
        archive = folder / "taller.dump"
        partial = folder / "taller.dump.partial"
        exclusive_write(partial,b"")
        print("Creando respaldo completo desde una instantánea de solo lectura…",flush=True)
        run_tool(["pg_dump","--format=custom","--no-password","--lock-wait-timeout=10s",f"--snapshot={snapshot}",f"--file={partial}"],tool_env(cfg["NAME"]))
        partial.rename(archive)
        manifest["archive"] = str(archive)
        manifest["archive_bytes"] = archive.stat().st_size
        manifest["archive_sha256"] = digest(archive)
        exclusive_write(folder / "SHA256SUMS", f"{manifest['archive_sha256']}  taller.dump\n")
        listing = run_tool(["pg_restore","--list",str(archive)],tool_env(cfg["NAME"]))
        manifest["archive_list_readable"] = bool(listing)
        raw_schema = folder / "schema_original.sql"
        exclusive_write(raw_schema,b"")
        run_tool(["pg_dump","--schema-only","--no-owner","--no-privileges","--no-comments","--no-security-labels","--no-publications","--no-subscriptions","--no-password",f"--snapshot={snapshot}",f"--file={raw_schema}"],tool_env(cfg["NAME"]))
        safe_schema = review_schema(raw_schema.read_bytes(),cfg,SECRET_KEY)
        schema_output.parent.mkdir(parents=True,exist_ok=True)
        exclusive_write(schema_output,safe_schema,0o644)
        manifest["schema_export"] = str(schema_output.relative_to(ROOT))
        manifest["schema_export_sha256"] = digest(schema_output)
        source.rollback()
        source.close()
        manifest["status"] = "backup_complete"

        admin = connect("postgres",readonly=False,autocommit=True)
        if query(admin,"SELECT 1 FROM pg_catalog.pg_database WHERE datname=%s",[test_name]):
            raise PreparationError("La base de pruebas ya existe; no se sobrescribió ni se restauró sobre ella.")
        create = sql.SQL("CREATE DATABASE {} WITH TEMPLATE template0 ENCODING {} LC_COLLATE {} LC_CTYPE {}").format(sql.Identifier(test_name),sql.Literal(locale[0]),sql.Literal(locale[1]),sql.Literal(locale[2]))
        if locale[3] == "i":
            create += sql.SQL(" LOCALE_PROVIDER icu ICU_LOCALE {}").format(sql.Literal(locale[4]))
        elif locale[3] != "c":
            raise PreparationError("Proveedor de locale no previsto; respaldo conservado sin crear base.")
        try:
            query(admin,create)
        except psycopg.errors.InsufficientPrivilege:
            raise PreparationError("Falta permiso CREATEDB para el rol configurado; respaldo y esquema conservados.") from None
        except psycopg.errors.DuplicateDatabase:
            raise PreparationError("La base de pruebas ya existe; no se sobrescribió.") from None
        manifest["test_database_created"] = True
        query(admin,sql.SQL("COMMENT ON DATABASE {} IS {}").format(sql.Identifier(test_name),sql.Literal("PRUEBAS: copia del taller para validar cambios; contiene datos restaurados.")))
        query(admin,sql.SQL("REVOKE CONNECT ON DATABASE {} FROM PUBLIC").format(sql.Identifier(test_name)))
        admin.close()
        print("Restaurando en una base nueva de pruebas…",flush=True)
        run_tool(["pg_restore","--exit-on-error","--single-transaction","--no-owner","--no-privileges","--no-password",f"--dbname={test_name}",str(archive)],tool_env(test_name,readonly=False))
        manifest["status"] = "restore_complete"
        target = connect(test_name)
        target_catalog = catalog(target)
        manifest["target_counts"] = counts(target,target_catalog["tables"],sql)
        logical_source, logical_target = logical_catalog(source_catalog), logical_catalog(target_catalog)
        manifest["catalog_matches"] = {key:logical_source[key]==logical_target[key] for key in source_catalog}
        manifest["logical_catalog_sha256"] = {key:fingerprint(value) for key,value in logical_source.items()}
        manifest["row_counts_match"] = manifest["source_counts"] == manifest["target_counts"]
        sequence_results = []
        for seq in target_catalog["sequences"]:
            schema,name,_,_,increment,_,_,_,cycle,table_schema,table,column,_ = seq
            if table is None or increment <= 0 or cycle:
                raise PreparationError("Secuencia no prevista; requiere revisión manual.")
            last,called = query(target,sql.SQL("SELECT last_value,is_called FROM {}.{}").format(sql.Identifier(schema),sql.Identifier(name)))[0]
            maximum = query(target,sql.SQL("SELECT max({}) FROM {}.{}").format(sql.Identifier(column),sql.Identifier(table_schema),sql.Identifier(table)))[0][0]
            ok = maximum is None or (last >= maximum if called else last > maximum)
            sequence_results.append({"sequence":f"{schema}.{name}","safe_next_value":ok})
        manifest["sequences_checked"] = sequence_results
        target.rollback()
        target.close()
        manifest["original_configuration_unchanged"] = all(digest(path)==value for path,value in original_files.items())
        if not all(manifest["catalog_matches"].values()) or not manifest["row_counts_match"] or not all(r["safe_next_value"] for r in sequence_results) or not manifest["original_configuration_unchanged"]:
            raise PreparationError("La restauración requiere revisión: alguna comprobación no coincide. Se conservan respaldo y base nueva.")
        exclusive_write(test_env,f"# Generado por prepare_test_database.py; no contiene credenciales.\nDB_TEST_NAME={test_name}\n")
        manifest["status"] = "verified"
        print(json.dumps({"status":manifest["status"],"backup":str(archive),"test_database":test_name,"tables_checked":len(manifest["source_counts"]),"all_row_counts_match":True,"all_catalog_sections_match":True,"sequences_checked":len(sequence_results),"configuration_unchanged":True},ensure_ascii=False),flush=True)
    except Exception as exc:
        manifest["failure_stage"] = manifest["status"]
        manifest["status"] = "failed"
        if isinstance(exc,PreparationError):
            manifest["error"] = str(exc)
        else:
            manifest["error"] = f"{type(exc).__name__}; SQLSTATE={getattr(exc,'sqlstate',None)}; detalles sensibles omitidos"
        raise PreparationError(manifest["error"]) from None
    finally:
        for connection in connections:
            if not connection.closed:
                connection.close()
        exclusive_write(manifest_path,json.dumps(manifest,ensure_ascii=False,indent=2,default=str)+"\n")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        message = str(exc) if isinstance(exc,PreparationError) else f"{type(exc).__name__}; detalles sensibles omitidos"
        print(f"Preparación detenida: {message}",file=sys.stderr)
        sys.exit(1)
