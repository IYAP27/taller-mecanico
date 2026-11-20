-- Ejecutar una sola vez después de 011, sobre identidad demo verificada y con respaldo comprobado.
BEGIN;
ALTER TABLE public.clientes ADD COLUMN rfc varchar(13);
ALTER TABLE public.clientes ADD CONSTRAINT clientes_rfc_check CHECK (
 rfc IS NULL OR rfc = '' OR (
  rfc = upper(btrim(rfc)) AND rfc !~ '[[:space:]]' AND
  rfc ~ '^[A-ZÑ&]{3,4}[0-9]{2}(0[1-9]|1[0-2])(0[1-9]|[12][0-9]|3[01])[A-Z0-9]{3}$'
 ));
ALTER TABLE public.vehiculos ADD COLUMN numero_serie_motor varchar(100);
COMMIT;
