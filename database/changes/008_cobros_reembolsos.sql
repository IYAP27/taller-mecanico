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
LOCK TABLE public.pagos IN SHARE ROW EXCLUSIVE MODE;
DO $before$
BEGIN
 PERFORM set_config('taller.payments_before',(SELECT md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id_pago)::text,'[]')) FROM public.pagos t),true);
END;
$before$;
-- Los pagos anteriores no se actualizan: la nueva procedencia vive por separado.
ALTER TABLE public.pagos ADD CONSTRAINT pagos_id_orden_unique UNIQUE(id_pago,id_orden);
CREATE TABLE public.operacionescobro (
 clave_operacion uuid PRIMARY KEY CHECK (substr(clave_operacion::text,15,1)='4' AND substr(clave_operacion::text,20,1) IN ('8','9','a','b')),
 id_orden integer NOT NULL REFERENCES public.ordenestrabajo(id_orden),
 tipo varchar(12) NOT NULL CHECK(tipo IN ('cobro','anulacion','reembolso')),
 solicitud jsonb NOT NULL CHECK(jsonb_typeof(solicitud)='object'),
 usuario integer NOT NULL REFERENCES public.auth_user(id),
 fecha timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(clave_operacion,id_orden)
);
CREATE INDEX operaciones_cobro_orden_idx ON public.operacionescobro(id_orden,fecha);
CREATE INDEX operaciones_cobro_usuario_idx ON public.operacionescobro(usuario);
CREATE TABLE public.registroscobro (
 id_registro integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 clave_operacion uuid NOT NULL UNIQUE REFERENCES public.operacionescobro(clave_operacion),
 id_orden integer NOT NULL REFERENCES public.ordenestrabajo(id_orden),
 id_pago integer NOT NULL UNIQUE REFERENCES public.pagos(id_pago),
 referencia varchar(200) NOT NULL DEFAULT '',
 observacion varchar(1000) NOT NULL DEFAULT '',
 FOREIGN KEY(clave_operacion,id_orden) REFERENCES public.operacionescobro(clave_operacion,id_orden),
 FOREIGN KEY(id_pago,id_orden) REFERENCES public.pagos(id_pago,id_orden)
);
CREATE TABLE public.anulacionespago (
 id_anulacion integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 clave_operacion uuid NOT NULL UNIQUE REFERENCES public.operacionescobro(clave_operacion),
 id_orden integer NOT NULL REFERENCES public.ordenestrabajo(id_orden),
 id_pago integer NOT NULL UNIQUE REFERENCES public.pagos(id_pago),
 monto numeric(10,2) NOT NULL CHECK(monto>0),
 motivo varchar(1000) NOT NULL CHECK(length(btrim(motivo))>0),
 FOREIGN KEY(clave_operacion,id_orden) REFERENCES public.operacionescobro(clave_operacion,id_orden),
 FOREIGN KEY(id_pago,id_orden) REFERENCES public.pagos(id_pago,id_orden)
);
CREATE TABLE public.reembolsos (
 id_reembolso integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 clave_operacion uuid NOT NULL UNIQUE REFERENCES public.operacionescobro(clave_operacion),
 id_orden integer NOT NULL REFERENCES public.ordenestrabajo(id_orden),
 monto numeric(24,2) NOT NULL CHECK(monto>0),
 metodo varchar(20) NOT NULL CHECK(metodo IN ('Efectivo','Tarjeta','Transferencia')),
 referencia varchar(200) NOT NULL DEFAULT '',
 motivo varchar(1000) NOT NULL CHECK(length(btrim(motivo))>0),
 FOREIGN KEY(clave_operacion,id_orden) REFERENCES public.operacionescobro(clave_operacion,id_orden),
 UNIQUE(id_reembolso,id_orden)
);
CREATE TABLE public.aplicacionesreembolso (
 id_aplicacion integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 id_reembolso integer NOT NULL REFERENCES public.reembolsos(id_reembolso),
 id_orden integer NOT NULL REFERENCES public.ordenestrabajo(id_orden),
 id_pago integer NOT NULL REFERENCES public.pagos(id_pago),
 monto numeric(10,2) NOT NULL CHECK(monto>0),
 UNIQUE(id_reembolso,id_pago),
 FOREIGN KEY(id_reembolso,id_orden) REFERENCES public.reembolsos(id_reembolso,id_orden),
 FOREIGN KEY(id_pago,id_orden) REFERENCES public.pagos(id_pago,id_orden)
);
CREATE INDEX aplicaciones_reembolso_pago_idx ON public.aplicacionesreembolso(id_pago);
CREATE INDEX registros_cobro_orden_idx ON public.registroscobro(id_orden);
CREATE INDEX anulaciones_pago_orden_idx ON public.anulacionespago(id_orden);
CREATE INDEX reembolsos_orden_idx ON public.reembolsos(id_orden);
-- Permisos explícitos, SIN concederlos a grupos o usuarios existentes.
INSERT INTO public.django_content_type(app_label,model) VALUES('taller','pagos') ON CONFLICT(app_label,model) DO NOTHING;
INSERT INTO public.auth_permission(name,content_type_id,codename)
 SELECT v.name,c.id,v.code FROM public.django_content_type c CROSS JOIN (VALUES
 ('Consultar cobros e historial financiero','view_pagos'),
 ('Registrar pagos recibidos','add_pagos'),
 ('Anular registros de pago','anular_pagos'),
 ('Registrar dinero reembolsado','reembolsar_pagos')) AS v(name,code)
 WHERE c.app_label='taller' AND c.model='pagos'
 ON CONFLICT(content_type_id,codename) DO NOTHING;
DO $after$
BEGIN
 IF current_setting('taller.payments_before') <> (SELECT md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id_pago)::text,'[]')) FROM public.pagos t) THEN
  RAISE EXCEPTION 'Los pagos originales deben conservarse sin modificaciones';
 END IF;
END;
$after$;
COMMIT;
