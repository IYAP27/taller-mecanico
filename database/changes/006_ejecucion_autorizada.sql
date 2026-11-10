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
LOCK TABLE public.detalleorden, public.refaccionesorden, public.ordenestrabajo IN ACCESS EXCLUSIVE MODE;
DO $before$
BEGIN
    PERFORM set_config('taller.services_before',(SELECT md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id_detalle)::text,'[]')) FROM public.detalleorden t),true);
    PERFORM set_config('taller.parts_before',(SELECT md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id_refaccion_orden)::text,'[]')) FROM public.refaccionesorden t),true);
    PERFORM set_config('taller.orders_before',(SELECT md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id_orden)::text,'[]')) FROM public.ordenestrabajo t),true);
END;
$before$;
CREATE TABLE public.ejecucionesorden (
    id_ejecucion integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    clave_operacion uuid NOT NULL UNIQUE CHECK (substr(clave_operacion::text,15,1)='4' AND substr(clave_operacion::text,20,1) IN ('8','9','a','b')),
    solicitud jsonb NOT NULL CHECK (jsonb_typeof(solicitud)='object'),
    id_orden integer NOT NULL REFERENCES public.ordenestrabajo(id_orden),
    id_partida integer NOT NULL REFERENCES public.partidaspresupuesto(id_partida),
    usuario integer NOT NULL REFERENCES public.auth_user(id),
    fecha timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    cantidad integer NOT NULL CHECK (cantidad>0),
    tipo varchar(10) NOT NULL CHECK (tipo IN ('servicio','refaccion')),
    codigo varchar(30) NOT NULL DEFAULT '',
    descripcion varchar(1000) NOT NULL CHECK (length(btrim(descripcion))>0),
    precio_unitario numeric(10,2) NOT NULL CHECK (precio_unitario>=0),
    subtotal numeric(24,2) NOT NULL CHECK (subtotal=cantidad::numeric * precio_unitario),
    compatibilidad jsonb,
    CHECK ((tipo='servicio' AND compatibilidad IS NULL)
        OR (tipo='refaccion' AND compatibilidad IS NOT NULL AND jsonb_typeof(compatibilidad)='object')),
    UNIQUE(id_ejecucion,id_orden)
);
CREATE INDEX ejecuciones_orden_idx ON public.ejecucionesorden(id_orden,id_ejecucion);
CREATE INDEX ejecuciones_partida_idx ON public.ejecucionesorden(id_partida);
CREATE INDEX ejecuciones_usuario_idx ON public.ejecucionesorden(usuario);
ALTER TABLE public.detalleorden ADD COLUMN id_ejecucion integer UNIQUE REFERENCES public.ejecucionesorden(id_ejecucion);
ALTER TABLE public.refaccionesorden ADD COLUMN id_ejecucion integer UNIQUE REFERENCES public.ejecucionesorden(id_ejecucion);
ALTER TABLE public.detalleorden ADD CONSTRAINT detalle_ejecucion_orden_fk FOREIGN KEY(id_ejecucion,id_orden) REFERENCES public.ejecucionesorden(id_ejecucion,id_orden);
ALTER TABLE public.refaccionesorden ADD CONSTRAINT refaccion_ejecucion_orden_fk FOREIGN KEY(id_ejecucion,id_orden) REFERENCES public.ejecucionesorden(id_ejecucion,id_orden);
-- Mantener la unicidad de los históricos sin fusionar los cargos de ejecuciones distintas.
ALTER TABLE public.detalleorden DROP CONSTRAINT uq_detalleorden;
ALTER TABLE public.refaccionesorden DROP CONSTRAINT uq_refaccionesorden;
CREATE UNIQUE INDEX uq_detalleorden_historico ON public.detalleorden(id_orden,id_servicio) WHERE id_ejecucion IS NULL;
CREATE UNIQUE INDEX uq_refaccionesorden_historico ON public.refaccionesorden(id_orden,id_refaccion) WHERE id_ejecucion IS NULL;
CREATE FUNCTION public.impedir_cancelar_con_ejecuciones() RETURNS trigger LANGUAGE plpgsql AS $body$
BEGIN
    IF NEW.estado='Cancelada' AND EXISTS(SELECT 1 FROM public.ejecucionesorden WHERE id_orden=NEW.id_orden) THEN
        RAISE EXCEPTION 'Una orden con ejecuciones no puede cancelarse sin tratamiento de anulaciones' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$body$;
CREATE TRIGGER orden_no_cancelar_ejecutada BEFORE UPDATE OF estado ON public.ordenestrabajo
FOR EACH ROW EXECUTE FUNCTION public.impedir_cancelar_con_ejecuciones();
DO $after$
BEGIN
    IF current_setting('taller.services_before') <> (SELECT md5(coalesce(jsonb_agg(to_jsonb(t)-'id_ejecucion' ORDER BY id_detalle)::text,'[]')) FROM public.detalleorden t)
       OR current_setting('taller.parts_before') <> (SELECT md5(coalesce(jsonb_agg(to_jsonb(t)-'id_ejecucion' ORDER BY id_refaccion_orden)::text,'[]')) FROM public.refaccionesorden t)
       OR current_setting('taller.orders_before') <> (SELECT md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id_orden)::text,'[]')) FROM public.ordenestrabajo t) THEN
        RAISE EXCEPTION 'Los registros previos deben conservarse; operación revertida';
    END IF;
END;
$after$;
-- No atribuir partidas autorizadas a cargos anteriores ni insertar ejecuciones ficticias.
COMMIT;
