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
LOCK TABLE public.diagnosticos, public.ordenestrabajo IN ACCESS EXCLUSIVE MODE;
DO $before$
BEGIN
    PERFORM set_config('taller.diagnoses_before',(SELECT md5(coalesce(jsonb_agg(to_jsonb(d) ORDER BY id_diagnostico)::text,'[]')) FROM public.diagnosticos d),true);
    PERFORM set_config('taller.orders_before',(SELECT md5(coalesce(jsonb_agg(to_jsonb(o) ORDER BY id_orden)::text,'[]')) FROM public.ordenestrabajo o),true);
END;
$before$;
ALTER TABLE public.diagnosticos ALTER COLUMN descripcion TYPE varchar(5000);
ALTER TABLE public.diagnosticos ADD COLUMN trabajo_recomendado varchar(5000) NOT NULL DEFAULT '',
    ADD COLUMN registrado_en timestamptz,
    ADD COLUMN usuario integer REFERENCES public.auth_user(id);
CREATE INDEX diagnosticos_usuario_idx ON public.diagnosticos(usuario);
CREATE INDEX diagnosticos_orden_idx ON public.diagnosticos(id_orden);

CREATE TABLE public.presupuestos (
    id_presupuesto integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_orden integer NOT NULL REFERENCES public.ordenestrabajo(id_orden),
    version integer NOT NULL CHECK (version > 0),
    revision integer NOT NULL DEFAULT 1 CHECK (revision > 0),
    estado varchar(32) NOT NULL DEFAULT 'Borrador'
        CHECK (estado IN ('Borrador','Pendiente de autorización','Autorizado','Rechazado','Sustituido')),
    creado_en timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    creado_por integer NOT NULL REFERENCES public.auth_user(id),
    emitido_en timestamptz,
    emitido_por integer REFERENCES public.auth_user(id),
    origen integer REFERENCES public.presupuestos(id_presupuesto),
    total numeric(24,2) NOT NULL DEFAULT 0 CHECK (total >= 0),
    contexto jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(contexto) = 'object'),
    UNIQUE (id_orden,version),
    CHECK ((estado = 'Borrador' AND emitido_en IS NULL AND emitido_por IS NULL)
        OR (estado <> 'Borrador' AND emitido_en IS NOT NULL AND emitido_por IS NOT NULL))
);
CREATE UNIQUE INDEX presupuestos_un_borrador ON public.presupuestos(id_orden) WHERE estado='Borrador';
CREATE UNIQUE INDEX presupuestos_un_vigente ON public.presupuestos(id_orden)
    WHERE estado IN ('Pendiente de autorización','Autorizado','Rechazado');
CREATE INDEX presupuestos_creador_idx ON public.presupuestos(creado_por);
CREATE INDEX presupuestos_emisor_idx ON public.presupuestos(emitido_por);
CREATE INDEX presupuestos_origen_idx ON public.presupuestos(origen);
CREATE TABLE public.partidaspresupuesto (
    id_partida integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_presupuesto integer NOT NULL REFERENCES public.presupuestos(id_presupuesto),
    posicion integer NOT NULL CHECK (posicion > 0),
    tipo varchar(10) NOT NULL CHECK (tipo IN ('servicio','refaccion')),
    id_servicio integer REFERENCES public.servicios(id_servicio),
    id_refaccion integer REFERENCES public.refacciones(id_refaccion),
    codigo varchar(30) NOT NULL DEFAULT '',
    descripcion varchar(1000) NOT NULL CHECK (length(btrim(descripcion)) > 0),
    cantidad integer NOT NULL CHECK (cantidad > 0),
    precio_unitario numeric(10,2) NOT NULL CHECK (precio_unitario >= 0),
    subtotal numeric(24,2) NOT NULL CHECK (subtotal = cantidad::numeric * precio_unitario),
    compatibilidad jsonb,
    UNIQUE(id_presupuesto,posicion),
    UNIQUE(id_presupuesto,id_servicio),
    UNIQUE(id_presupuesto,id_refaccion),
    CHECK ((tipo='servicio' AND id_servicio IS NOT NULL AND id_refaccion IS NULL AND compatibilidad IS NULL)
        OR (tipo='refaccion' AND id_refaccion IS NOT NULL AND id_servicio IS NULL AND jsonb_typeof(compatibilidad)='object' AND compatibilidad IS NOT NULL))
);
CREATE INDEX partidas_servicio_idx ON public.partidaspresupuesto(id_servicio);
CREATE INDEX partidas_refaccion_idx ON public.partidaspresupuesto(id_refaccion);
CREATE TABLE public.decisionespresupuesto (
    id_decision integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_presupuesto integer NOT NULL UNIQUE REFERENCES public.presupuestos(id_presupuesto),
    decision varchar(10) NOT NULL CHECK (decision IN ('Autorizado','Rechazado')),
    persona varchar(150) NOT NULL CHECK (length(btrim(persona))>0),
    medio varchar(12) NOT NULL CHECK (medio IN ('telefono','whatsapp','presencial')),
    observacion varchar(1000) NOT NULL DEFAULT '',
    fecha timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    usuario_comunica integer NOT NULL REFERENCES public.auth_user(id)
);
CREATE INDEX decisiones_usuario_idx ON public.decisionespresupuesto(usuario_comunica);
CREATE TABLE public.eventospresupuesto (
    id_evento integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_presupuesto integer NOT NULL REFERENCES public.presupuestos(id_presupuesto),
    tipo varchar(16) NOT NULL CHECK (tipo IN ('creado','actualizado','emitido','autorizado','rechazado','sustituido')),
    estado_anterior varchar(32) NOT NULL DEFAULT '',
    estado_nuevo varchar(32) NOT NULL,
    fecha timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    usuario integer NOT NULL REFERENCES public.auth_user(id),
    detalle jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(detalle)='object')
);
CREATE INDEX eventos_presupuesto_idx ON public.eventospresupuesto(id_presupuesto,id_evento);
CREATE INDEX eventos_usuario_idx ON public.eventospresupuesto(usuario);
DO $after$
BEGIN
    IF current_setting('taller.diagnoses_before') <> (SELECT md5(coalesce(jsonb_agg(to_jsonb(d)-'trabajo_recomendado'-'registrado_en'-'usuario' ORDER BY id_diagnostico)::text,'[]')) FROM public.diagnosticos d)
       OR current_setting('taller.orders_before') <> (SELECT md5(coalesce(jsonb_agg(to_jsonb(o) ORDER BY id_orden)::text,'[]')) FROM public.ordenestrabajo o) THEN
        RAISE EXCEPTION 'Los valores previos deben conservarse; operación revertida';
    END IF;
END;
$after$;
-- Sin presupuestos, partidas, decisiones ni autorías ficticias para registros previos.
COMMIT;
