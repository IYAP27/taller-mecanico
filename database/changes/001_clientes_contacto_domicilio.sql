-- Ampliación aditiva de clientes. Ejecutar una sola vez mediante:
-- backend/.venv/bin/python -B scripts/apply_test_sql.py database/changes/001_clientes_contacto_domicilio.sql
-- El ejecutor toma el destino de backend/.env.pruebas y define las dos
-- variables de sesión usadas por la protección. Sin ellas este SQL aborta.

BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';

DO $clientes_change$
DECLARE
    expected_database text := current_setting('taller.expected_test_database', true);
    original_database text := current_setting('taller.original_database', true);
    previous_count bigint;
    current_count bigint;
    previous_values text;
    current_values text;
BEGIN
    IF expected_database IS NULL OR expected_database = ''
       OR expected_database !~ '^taller_pruebas_[a-z0-9_]+$'
       OR current_database() <> expected_database
       OR original_database IS NULL OR original_database = ''
       OR current_database() = original_database THEN
        RAISE EXCEPTION 'Destino no autorizado: se requiere la base configurada en .env.pruebas';
    END IF;

    LOCK TABLE public.clientes IN ACCESS EXCLUSIVE MODE;

    -- Comparar en memoria los campos previos; no emitir registros ni hashes.
    SELECT count(*), md5(coalesce(jsonb_agg(
        jsonb_build_array(id_cliente, nombre, telefono, correo)
        ORDER BY id_cliente
    )::text, '[]'))
    INTO previous_count, previous_values
    FROM public.clientes;

    ALTER TABLE public.clientes
        ADD COLUMN apellidos varchar(100),
        ADD COLUMN telefono_alternativo varchar(20),
        ADD COLUMN calle_numero varchar(200),
        ADD COLUMN colonia varchar(100),
        ADD COLUMN municipio varchar(100),
        ADD COLUMN estado varchar(100),
        ADD COLUMN codigo_postal varchar(5),
        ADD CONSTRAINT clientes_codigo_postal_check CHECK (
            codigo_postal IS NULL
            OR codigo_postal = ''
            OR codigo_postal ~ '^[0-9]{5}$'
        );

    SELECT count(*), md5(coalesce(jsonb_agg(
        jsonb_build_array(id_cliente, nombre, telefono, correo)
        ORDER BY id_cliente
    )::text, '[]'))
    INTO current_count, current_values
    FROM public.clientes;

    IF previous_count <> current_count OR previous_values <> current_values THEN
        RAISE EXCEPTION 'La comprobación de conservación de clientes falló';
    END IF;
END;
$clientes_change$;

COMMIT;
