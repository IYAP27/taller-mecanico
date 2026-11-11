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
LOCK TABLE public.ordenestrabajo, public.refaccionesorden IN SHARE ROW EXCLUSIVE MODE;
DO $before$
BEGIN
 PERFORM set_config('taller.orders_before',(SELECT md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id_orden)::text,'[]')) FROM public.ordenestrabajo t),true);
END;
$before$;
CREATE TABLE public.operacionesorden (
 clave_operacion uuid PRIMARY KEY CHECK(substr(clave_operacion::text,15,1)='4' AND substr(clave_operacion::text,20,1) IN ('8','9','a','b')),
 id_orden integer NOT NULL REFERENCES public.ordenestrabajo(id_orden),
 tipo varchar(12) NOT NULL CHECK(tipo IN ('terminar','cancelar','entregar')),
 solicitud jsonb NOT NULL CHECK(jsonb_typeof(solicitud)='object'),
 usuario integer NOT NULL REFERENCES public.auth_user(id),
 fecha timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
 estado_anterior varchar(20) NOT NULL,
 estado_resultante varchar(20) NOT NULL,
 observacion varchar(1000) NOT NULL DEFAULT '',
 motivo varchar(1000) NOT NULL DEFAULT '',
 recibe_nombre varchar(150) NOT NULL DEFAULT '',
 id_salida integer UNIQUE REFERENCES public.movimientosvehiculo(id_movimiento),
 contexto jsonb NOT NULL CHECK(jsonb_typeof(contexto)='object'),
 UNIQUE(id_orden,tipo),
 CHECK((tipo='terminar' AND estado_anterior IN ('Pendiente','En proceso') AND estado_resultante='Terminada' AND motivo='' AND recibe_nombre='' AND id_salida IS NULL)
    OR (tipo='cancelar' AND estado_anterior IN ('Pendiente','En proceso') AND estado_resultante='Cancelada' AND length(btrim(motivo))>0 AND recibe_nombre='' AND id_salida IS NULL)
    OR (tipo='entregar' AND estado_anterior IN ('Terminada','Cancelada') AND estado_resultante=estado_anterior AND length(btrim(recibe_nombre))>0 AND motivo=''))
);
CREATE UNIQUE INDEX orden_un_cierre_idx ON public.operacionesorden(id_orden) WHERE tipo IN ('terminar','cancelar');
CREATE INDEX operaciones_orden_usuario_idx ON public.operacionesorden(usuario);
-- Mantiene el nombre/trigger existente, reemplazando su bloqueo temporal de SQL 006.
CREATE OR REPLACE FUNCTION public.impedir_cancelar_con_ejecuciones() RETURNS trigger LANGUAGE plpgsql AS $body$
DECLARE cargos numeric; cobrado numeric;
BEGIN
 IF NEW.estado IS NOT DISTINCT FROM OLD.estado THEN RETURN NEW; END IF;
 IF OLD.estado IN ('Terminada','Cancelada') THEN
  RAISE EXCEPTION 'La orden cerrada no se puede reabrir ni cambiar de estado' USING ERRCODE='23514';
 END IF;
 IF NEW.estado IN ('Terminada','Cancelada') AND NOT EXISTS (
  SELECT 1 FROM public.operacionesorden e WHERE e.id_orden=NEW.id_orden
   AND e.tipo=CASE WHEN NEW.estado='Terminada' THEN 'terminar' ELSE 'cancelar' END
   AND e.estado_anterior=OLD.estado AND e.estado_resultante=NEW.estado) THEN
  RAISE EXCEPTION 'Usa una operación explícita de cierre o cancelación con auditoría' USING ERRCODE='23514';
 END IF;
 IF NEW.estado='Cancelada' THEN
  IF EXISTS(SELECT 1 FROM public.refaccionesorden WHERE id_orden=NEW.id_orden AND id_ejecucion IS NULL) THEN
   RAISE EXCEPTION 'Refacciones históricas sin destino físico verificable: cancelación bloqueada' USING ERRCODE='23514';
  END IF;
  SELECT coalesce((SELECT sum(cantidad::numeric*precio_unitario) FROM public.detalleorden WHERE id_orden=NEW.id_orden),0)
       + coalesce((SELECT sum(cantidad::numeric*precio_unitario) FROM public.refaccionesorden WHERE id_orden=NEW.id_orden),0)
       - coalesce((SELECT sum(importe) FROM public.ajustescargo WHERE id_orden=NEW.id_orden),0) INTO cargos;
  SELECT coalesce((SELECT sum(monto) FROM public.pagos WHERE id_orden=NEW.id_orden),0)
       - coalesce((SELECT sum(monto) FROM public.anulacionespago WHERE id_orden=NEW.id_orden),0)
       - coalesce((SELECT sum(monto) FROM public.reembolsos WHERE id_orden=NEW.id_orden),0) INTO cobrado;
  IF cargos<>0 OR cobrado<>0 THEN
   RAISE EXCEPTION 'Resolver cargos y cobros netos antes de cancelar' USING ERRCODE='23514';
  END IF;
 END IF;
 RETURN NEW;
END;
$body$;
DO $after$
BEGIN
 IF current_setting('taller.orders_before') <> (SELECT md5(coalesce(jsonb_agg(to_jsonb(t) ORDER BY id_orden)::text,'[]')) FROM public.ordenestrabajo t) THEN
  RAISE EXCEPTION 'Las órdenes anteriores deben permanecer intactas';
 END IF;
END;
$after$;
-- No completar cierres, cancelaciones, entregas ni salidas ficticias para históricos.
COMMIT;
