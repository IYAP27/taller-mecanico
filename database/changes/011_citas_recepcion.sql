-- Aplicar solo a la identidad demo verificada y con respaldo recuperable comprobado.
-- Sobre una base existente 001-010: ejecutar una sola vez, previa verificación del destino.
BEGIN;
-- ESQUEMA 011
ALTER TABLE public.citas ALTER COLUMN estado SET DEFAULT 'Nueva';
ALTER TABLE public.citas DROP CONSTRAINT IF EXISTS citas_estado_check;
ALTER TABLE public.citas ADD CONSTRAINT citas_estado_check CHECK (estado IN ('Nueva','Programada','Atendida','Cancelada'));
ALTER TABLE public.citas ADD COLUMN folio text GENERATED ALWAYS AS ('CIT-' || lpad(id_cita::text, greatest(8,length(id_cita::text)), '0')) STORED;
ALTER TABLE public.citas ADD CONSTRAINT citas_folio_unique UNIQUE (folio);
ALTER TABLE public.recepciones ADD COLUMN id_cita integer UNIQUE REFERENCES public.citas(id_cita) ON DELETE RESTRICT;
ALTER TABLE public.recepciones ADD COLUMN cita_operacion uuid UNIQUE;
ALTER TABLE public.recepciones ADD COLUMN cita_huella varchar(64);
ALTER TABLE public.recepciones ADD CONSTRAINT recepcion_cita_operacion_check CHECK (
 (id_cita IS NULL AND cita_operacion IS NULL AND cita_huella IS NULL) OR
 (id_cita IS NOT NULL AND cita_operacion IS NOT NULL AND cita_huella IS NOT NULL AND cita_huella ~ '^[0-9a-f]{64}$'));
CREATE TABLE public.eventoscita (
 id_evento bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 id_cita integer NOT NULL REFERENCES public.citas(id_cita) ON DELETE RESTRICT,
 tipo varchar(16) NOT NULL CHECK(tipo IN ('crear','editar','cancelar','recibir')),
 fecha timestamptz NOT NULL DEFAULT now(),
 usuario integer NOT NULL REFERENCES public.auth_user(id) ON DELETE RESTRICT,
 motivo text NOT NULL DEFAULT ''
);
ALTER TABLE public.eventoscita ENABLE ROW LEVEL SECURITY;
CREATE FUNCTION public.validar_cita_recepcion() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_TABLE_NAME='recepciones' THEN
  IF NEW.id_cita IS NOT NULL THEN
    PERFORM 1 FROM public.citas WHERE id_cita=NEW.id_cita FOR UPDATE;
  END IF;
  IF NEW.id_cita IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM public.citas c JOIN public.ordenestrabajo o ON o.id_vehiculo=c.id_vehiculo
    WHERE c.id_cita=NEW.id_cita AND o.id_orden=NEW.id_orden
  ) THEN RAISE EXCEPTION 'Cita y orden deben corresponder al mismo vehículo'; END IF;
 ELSIF TG_TABLE_NAME='citas' THEN
  IF NEW.id_vehiculo<>OLD.id_vehiculo AND EXISTS(SELECT 1 FROM public.recepciones WHERE id_cita=OLD.id_cita)
  THEN RAISE EXCEPTION 'Una cita recibida conserva su vehículo'; END IF;
 ELSE
  IF NEW.id_vehiculo<>OLD.id_vehiculo AND EXISTS(SELECT 1 FROM public.recepciones WHERE id_orden=OLD.id_orden AND id_cita IS NOT NULL)
  THEN RAISE EXCEPTION 'Una orden vinculada a cita conserva su vehículo'; END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER recepcion_validar_cita BEFORE INSERT OR UPDATE ON public.recepciones FOR EACH ROW EXECUTE FUNCTION public.validar_cita_recepcion();
CREATE TRIGGER cita_conservar_vehiculo BEFORE UPDATE ON public.citas FOR EACH ROW EXECUTE FUNCTION public.validar_cita_recepcion();
CREATE TRIGGER orden_conservar_cita BEFORE UPDATE ON public.ordenestrabajo FOR EACH ROW EXECUTE FUNCTION public.validar_cita_recepcion();
-- FIN ESQUEMA 011
REVOKE ALL ON public.eventoscita FROM PUBLIC;
REVOKE ALL ON FUNCTION public.validar_cita_recepcion() FROM PUBLIC;
DO $$ DECLARE rol text; BEGIN
 FOR rol IN SELECT rolname FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role') LOOP
  EXECUTE format('REVOKE ALL ON public.eventoscita FROM %I',rol);
  EXECUTE format('REVOKE ALL ON FUNCTION public.validar_cita_recepcion() FROM %I',rol);
 END LOOP;
END $$;
COMMIT;
