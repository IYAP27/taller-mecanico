-- Aplicar una sola vez usando scripts/apply_test_sql.py en .env.pruebas.
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';
DO $guard$
BEGIN
    IF coalesce(current_setting('taller.expected_test_database', true),'') = ''
       OR current_database() <> current_setting('taller.expected_test_database', true)
       OR current_database() !~ '^taller_pruebas_[a-z0-9_]+$'
       OR coalesce(current_setting('taller.original_database', true),'') = ''
       OR current_database() = current_setting('taller.original_database', true) THEN
        RAISE EXCEPTION 'Destino no autorizado: se requiere .env.pruebas';
    END IF;
END;
$guard$;
LOCK TABLE public.refacciones, public.vehiculos, public.refaccionesorden IN ACCESS EXCLUSIVE MODE;
-- Comparar únicamente columnas previas: no se reescriben ni reclasifican detalles.
DO $before$
BEGIN
    PERFORM set_config('taller.parts_before',(SELECT md5(coalesce(jsonb_agg(to_jsonb(r) ORDER BY id_refaccion)::text,'[]')) FROM public.refacciones r),true);
    PERFORM set_config('taller.vehicles_before',(SELECT md5(coalesce(jsonb_agg(to_jsonb(v) ORDER BY id_vehiculo)::text,'[]')) FROM public.vehiculos v),true);
    PERFORM set_config('taller.details_before',(SELECT md5(coalesce(jsonb_agg(to_jsonb(d) ORDER BY id_refaccion_orden)::text,'[]')) FROM public.refaccionesorden d),true);
END;
$before$;
ALTER TABLE public.refacciones ADD COLUMN clasificacion varchar(16) NOT NULL DEFAULT 'sin_clasificar'
    CHECK (clasificacion IN ('sin_clasificar','universal','especifica'));
ALTER TABLE public.vehiculos ADD COLUMN motorizacion varchar(100) NOT NULL DEFAULT '';

CREATE FUNCTION public.normalizar_compatibilidad(text) RETURNS text
    LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS $norm$
    SELECT upper(btrim(regexp_replace($1, '[[:space:]]+', ' ', 'g')))
$norm$;
CREATE TABLE public.aplicacionesrefaccion (
    id_aplicacion integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_refaccion integer NOT NULL REFERENCES public.refacciones(id_refaccion) ON DELETE CASCADE,
    marca varchar(50) NOT NULL CHECK (length(public.normalizar_compatibilidad(marca)) > 0),
    modelo varchar(50) NOT NULL CHECK (length(public.normalizar_compatibilidad(modelo)) > 0),
    anio_inicial integer NOT NULL CHECK (anio_inicial BETWEEN 1900 AND 2100),
    anio_final integer NOT NULL CHECK (anio_final BETWEEN 1900 AND 2100 AND anio_final >= anio_inicial),
    motorizacion varchar(100) NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX aplicaciones_no_duplicadas ON public.aplicacionesrefaccion
    (id_refaccion, public.normalizar_compatibilidad(marca), public.normalizar_compatibilidad(modelo),
     anio_inicial, anio_final, public.normalizar_compatibilidad(motorizacion));
CREATE INDEX aplicaciones_refaccion_idx ON public.aplicacionesrefaccion(id_refaccion);

-- Evidencia de cada escritura explícita; no rellenar a partir del catálogo actual.
CREATE TABLE public.validacionescompatibilidad (
    id_validacion integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_detalle integer REFERENCES public.refaccionesorden(id_refaccion_orden) ON DELETE SET NULL,
    detalle_original integer NOT NULL,
    id_orden integer NOT NULL REFERENCES public.ordenestrabajo(id_orden),
    id_refaccion integer NOT NULL REFERENCES public.refacciones(id_refaccion),
    usuario integer NOT NULL REFERENCES public.auth_user(id),
    fecha timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    estado varchar(16) NOT NULL CHECK (estado IN ('compatible','por_verificar')),
    observacion varchar(1000) NOT NULL DEFAULT '',
    evidencia jsonb NOT NULL CHECK (jsonb_typeof(evidencia) = 'object'),
    CHECK (estado <> 'por_verificar' OR length(btrim(observacion)) > 0)
);
CREATE INDEX validaciones_detalle_idx ON public.validacionescompatibilidad(id_detalle,id_validacion DESC);
CREATE INDEX validaciones_orden_idx ON public.validacionescompatibilidad(id_orden);
CREATE INDEX validaciones_refaccion_idx ON public.validacionescompatibilidad(id_refaccion);
CREATE INDEX validaciones_usuario_idx ON public.validacionescompatibilidad(usuario);
DO $after$
BEGIN
    IF current_setting('taller.parts_before') <> (SELECT md5(coalesce(jsonb_agg(to_jsonb(r)-'clasificacion' ORDER BY id_refaccion)::text,'[]')) FROM public.refacciones r)
       OR current_setting('taller.vehicles_before') <> (SELECT md5(coalesce(jsonb_agg(to_jsonb(v)-'motorizacion' ORDER BY id_vehiculo)::text,'[]')) FROM public.vehiculos v)
       OR current_setting('taller.details_before') <> (SELECT md5(coalesce(jsonb_agg(to_jsonb(d) ORDER BY id_refaccion_orden)::text,'[]')) FROM public.refaccionesorden d) THEN
        RAISE EXCEPTION 'Cambios inesperados en datos previos; operación revertida';
    END IF;
END;
$after$;
COMMIT;
