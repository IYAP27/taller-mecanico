-- Demo Supabase existente. Ejecutar con apply_render_free tras verificar identidad.
-- No modifica recepciones, fotos, cargos, stock ni pagos existentes.
BEGIN;
DO $$ BEGIN
    IF to_regclass('public.taller_demo_entorno') IS NULL THEN
        RAISE EXCEPTION 'Se requiere una base demo inicializada';
    END IF;
END $$;
CREATE TABLE public.operacionesarchivosrecepcion (
    operacion uuid PRIMARY KEY,
    entorno uuid NOT NULL,
    bloqueo integer NOT NULL CHECK (bloqueo >= 0),
    claves jsonb NOT NULL CHECK (jsonb_typeof(claves) = 'array' AND jsonb_array_length(claves) BETWEEN 1 AND 10),
    creada timestamp with time zone NOT NULL DEFAULT now()
);
ALTER TABLE public.operacionesarchivosrecepcion ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.operacionesarchivosrecepcion FROM PUBLIC;
DO $$ DECLARE r record; BEGIN
    FOR r IN SELECT rolname FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role') LOOP
        EXECUTE format('REVOKE ALL ON TABLE public.operacionesarchivosrecepcion FROM %I', r.rolname);
    END LOOP;
END $$;
COMMIT;
