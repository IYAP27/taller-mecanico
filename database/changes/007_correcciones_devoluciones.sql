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
LOCK TABLE public.ejecucionesorden, public.detalleorden, public.refaccionesorden, public.ordenestrabajo IN SHARE ROW EXCLUSIVE MODE;
DO $before$
BEGIN
    PERFORM set_config('taller.executions_before',(SELECT md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id_ejecucion)::text,'[]')) FROM public.ejecucionesorden t),true);
    PERFORM set_config('taller.services_before',(SELECT md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id_detalle)::text,'[]')) FROM public.detalleorden t),true);
    PERFORM set_config('taller.parts_before',(SELECT md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id_refaccion_orden)::text,'[]')) FROM public.refaccionesorden t),true);
END;
$before$;
CREATE TABLE public.ajustesejecucion (
    id_ajuste integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    clave_operacion uuid NOT NULL UNIQUE CHECK (substr(clave_operacion::text,15,1)='4' AND substr(clave_operacion::text,20,1) IN ('8','9','a','b')),
    solicitud jsonb NOT NULL CHECK (jsonb_typeof(solicitud)='object'),
    id_orden integer NOT NULL REFERENCES public.ordenestrabajo(id_orden),
    id_ejecucion integer NOT NULL REFERENCES public.ejecucionesorden(id_ejecucion),
    tipo varchar(24) NOT NULL CHECK (tipo IN ('correccion_servicio','correccion_pieza','devolucion_fisica')),
    cantidad integer NOT NULL CHECK (cantidad>0),
    precio_unitario numeric(10,2) NOT NULL CHECK (precio_unitario>=0),
    importe numeric(24,2) NOT NULL CHECK (importe=cantidad::numeric*precio_unitario),
    motivo varchar(1000) NOT NULL CHECK (length(btrim(motivo))>0),
    condicion varchar(20) NOT NULL DEFAULT '',
    confirmar_no_utilizada boolean NOT NULL DEFAULT false,
    usuario integer NOT NULL REFERENCES public.auth_user(id),
    fecha timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(id_ejecucion,id_orden) REFERENCES public.ejecucionesorden(id_ejecucion,id_orden),
    UNIQUE(id_ajuste,id_orden),
    CHECK ((tipo='correccion_servicio' AND condicion='' AND NOT confirmar_no_utilizada)
        OR (tipo='correccion_pieza' AND condicion='' AND confirmar_no_utilizada)
        OR (tipo='devolucion_fisica' AND condicion IN ('apta','danada','no_reutilizable') AND NOT confirmar_no_utilizada))
);
CREATE INDEX ajustes_ejecucion_idx ON public.ajustesejecucion(id_ejecucion,id_ajuste);
CREATE INDEX ajustes_orden_idx ON public.ajustesejecucion(id_orden);
CREATE INDEX ajustes_usuario_idx ON public.ajustesejecucion(usuario);
CREATE TABLE public.ajustescargo (
    id_ajuste_cargo integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_ajuste integer NOT NULL UNIQUE REFERENCES public.ajustesejecucion(id_ajuste),
    id_orden integer NOT NULL REFERENCES public.ordenestrabajo(id_orden),
    id_cargo_servicio integer REFERENCES public.detalleorden(id_detalle),
    id_cargo_refaccion integer REFERENCES public.refaccionesorden(id_refaccion_orden),
    importe numeric(24,2) NOT NULL CHECK (importe>=0),
    FOREIGN KEY(id_ajuste,id_orden) REFERENCES public.ajustesejecucion(id_ajuste,id_orden),
    CHECK ((id_cargo_servicio IS NOT NULL AND id_cargo_refaccion IS NULL)
        OR (id_cargo_servicio IS NULL AND id_cargo_refaccion IS NOT NULL))
);
CREATE INDEX ajustes_cargo_orden_idx ON public.ajustescargo(id_orden);
CREATE INDEX ajustes_cargo_servicio_idx ON public.ajustescargo(id_cargo_servicio);
CREATE INDEX ajustes_cargo_refaccion_idx ON public.ajustescargo(id_cargo_refaccion);
CREATE TABLE public.movimientosinventarioajuste (
    id_movimiento integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_ajuste integer NOT NULL UNIQUE REFERENCES public.ajustesejecucion(id_ajuste),
    id_refaccion integer NOT NULL REFERENCES public.refacciones(id_refaccion),
    tipo varchar(24) NOT NULL CHECK (tipo IN ('correccion_consumo','devolucion_fisica')),
    cantidad integer NOT NULL CHECK (cantidad>0),
    cantidad_disponible integer NOT NULL,
    destino varchar(20) NOT NULL CHECK (destino IN ('disponible','no_reutilizable')),
    CHECK ((destino='disponible' AND cantidad_disponible=cantidad)
        OR (destino='no_reutilizable' AND cantidad_disponible=0)),
    CHECK (tipo<>'correccion_consumo' OR destino='disponible')
);
CREATE INDEX movimientos_ajuste_refaccion_idx ON public.movimientosinventarioajuste(id_refaccion);
DO $after$
BEGIN
    IF current_setting('taller.executions_before') <> (SELECT md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id_ejecucion)::text,'[]')) FROM public.ejecucionesorden t)
       OR current_setting('taller.services_before') <> (SELECT md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id_detalle)::text,'[]')) FROM public.detalleorden t)
       OR current_setting('taller.parts_before') <> (SELECT md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id_refaccion_orden)::text,'[]')) FROM public.refaccionesorden t) THEN
        RAISE EXCEPTION 'Las ejecuciones y cargos previos deben conservarse; operación revertida';
    END IF;
END;
$after$;
-- No ajustar históricos ni modificar pagos, ejecuciones, cargos u órdenes.
COMMIT;
