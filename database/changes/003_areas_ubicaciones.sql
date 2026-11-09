-- Aplicar una sola vez con scripts/apply_test_sql.py, en .env.pruebas.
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
        RAISE EXCEPTION 'Destino no autorizado: se requiere la copia de .env.pruebas';
    END IF;
END;
$guard$;

LOCK TABLE public.ordenestrabajo IN ACCESS EXCLUSIVE MODE;
DO $snapshot$
BEGIN
    PERFORM set_config('taller.orders_before',(
        SELECT md5(coalesce(jsonb_agg(to_jsonb(o) ORDER BY id_orden)::text,'[]'))
        FROM public.ordenestrabajo o
    ),true);
END;
$snapshot$;

CREATE TABLE public.areastaller (
    id_area integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre varchar(100) NOT NULL CHECK (length(btrim(nombre)) > 0 AND nombre = btrim(nombre)),
    descripcion varchar(1000) NOT NULL DEFAULT '',
    capacidad integer NOT NULL CHECK (capacidad >= 1),
    activo boolean NOT NULL DEFAULT true
);
CREATE UNIQUE INDEX areas_nombre_ci_unique ON public.areastaller(lower(nombre));

-- Vincular el vehículo redundante de la presencia a la orden correcta mediante FK compuesta.
ALTER TABLE public.ordenestrabajo ADD CONSTRAINT orden_vehiculo_pair UNIQUE (id_orden,id_vehiculo);
CREATE TABLE public.ubicacionesvehiculo (
    id_vehiculo integer PRIMARY KEY REFERENCES public.vehiculos(id_vehiculo),
    id_orden integer NOT NULL UNIQUE REFERENCES public.ordenestrabajo(id_orden),
    id_area integer REFERENCES public.areastaller(id_area),
    FOREIGN KEY (id_orden,id_vehiculo) REFERENCES public.ordenestrabajo(id_orden,id_vehiculo)
);
CREATE INDEX ubicaciones_area_idx ON public.ubicacionesvehiculo(id_area);
CREATE TABLE public.movimientosvehiculo (
    id_movimiento integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_orden integer NOT NULL REFERENCES public.ordenestrabajo(id_orden),
    tipo varchar(16) NOT NULL CHECK (tipo IN ('ingreso','traslado','sin_asignar','salida')),
    origen integer REFERENCES public.areastaller(id_area),
    destino integer REFERENCES public.areastaller(id_area),
    fecha timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    usuario integer NOT NULL REFERENCES public.auth_user(id),
    observacion varchar(1000) NOT NULL DEFAULT '',
    CHECK ((tipo <> 'ingreso' OR origen IS NULL)
       AND (tipo <> 'traslado' OR destino IS NOT NULL)
       AND (tipo NOT IN ('sin_asignar','salida') OR destino IS NULL))
);
CREATE INDEX movimientos_orden_idx ON public.movimientosvehiculo(id_orden,fecha DESC,id_movimiento DESC);
CREATE INDEX movimientos_origen_idx ON public.movimientosvehiculo(origen);
CREATE INDEX movimientos_destino_idx ON public.movimientosvehiculo(destino);
CREATE INDEX movimientos_usuario_idx ON public.movimientosvehiculo(usuario);

-- La API toma este mismo bloqueo ANTES de leer cupos. Defensa adicional en SQL.
CREATE FUNCTION public.validar_cupo_ubicacion() RETURNS trigger LANGUAGE plpgsql AS $body$
DECLARE area_activa boolean; cupo integer; ocupados bigint;
BEGIN
    PERFORM pg_advisory_xact_lock(74203,1);
    IF NEW.id_area IS NOT NULL THEN
        SELECT activo,capacidad INTO area_activa,cupo FROM public.areastaller WHERE id_area=NEW.id_area;
        IF NOT FOUND OR NOT area_activa THEN
            RAISE EXCEPTION 'El área no está activa' USING ERRCODE='23514';
        END IF;
        SELECT count(*) INTO ocupados FROM public.ubicacionesvehiculo
        WHERE id_area=NEW.id_area AND id_vehiculo<>NEW.id_vehiculo;
        IF ocupados >= cupo THEN
            RAISE EXCEPTION 'El área no tiene cupo disponible' USING ERRCODE='23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$body$;
CREATE TRIGGER ubicacion_validar_cupo BEFORE INSERT OR UPDATE ON public.ubicacionesvehiculo
FOR EACH ROW EXECUTE FUNCTION public.validar_cupo_ubicacion();

CREATE FUNCTION public.validar_area_ocupada() RETURNS trigger LANGUAGE plpgsql AS $body$
DECLARE ocupados bigint;
BEGIN
    PERFORM pg_advisory_xact_lock(74203,1);
    SELECT count(*) INTO ocupados FROM public.ubicacionesvehiculo WHERE id_area=OLD.id_area;
    IF TG_OP='DELETE' THEN
        IF ocupados>0 THEN RAISE EXCEPTION 'No se puede eliminar un área ocupada' USING ERRCODE='23514'; END IF;
        RETURN OLD;
    END IF;
    IF (NOT NEW.activo AND ocupados>0) OR NEW.capacidad<ocupados THEN
        RAISE EXCEPTION 'La capacidad y actividad deben respetar los vehículos presentes' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$body$;
CREATE TRIGGER area_validar_ocupacion BEFORE UPDATE OR DELETE ON public.areastaller
FOR EACH ROW EXECUTE FUNCTION public.validar_area_ocupada();

CREATE FUNCTION public.conservar_vehiculo_historial() RETURNS trigger LANGUAGE plpgsql AS $body$
BEGIN
    IF NEW.id_vehiculo IS DISTINCT FROM OLD.id_vehiculo THEN
        PERFORM pg_advisory_xact_lock(74203,1);
        IF EXISTS (SELECT 1 FROM public.movimientosvehiculo WHERE id_orden=OLD.id_orden)
           OR EXISTS (SELECT 1 FROM public.ubicacionesvehiculo WHERE id_orden=OLD.id_orden) THEN
            RAISE EXCEPTION 'La orden tiene historial físico; conserva su vehículo' USING ERRCODE='23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$body$;
CREATE TRIGGER orden_conservar_vehiculo BEFORE UPDATE OF id_vehiculo ON public.ordenestrabajo
FOR EACH ROW EXECUTE FUNCTION public.conservar_vehiculo_historial();

-- No sembrar áreas, presencias ni movimientos para datos anteriores.
DO $verify$
BEGIN
    IF current_setting('taller.orders_before') <> (
        SELECT md5(coalesce(jsonb_agg(to_jsonb(o) ORDER BY id_orden)::text,'[]'))
        FROM public.ordenestrabajo o
    ) THEN RAISE EXCEPTION 'Las órdenes anteriores deben conservarse sin cambios'; END IF;
END;
$verify$;
COMMIT;
