-- Aplicar una vez con scripts/apply_test_sql.py, exclusivamente en .env.pruebas.
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '60s';
DO $guard$
BEGIN
    IF coalesce(current_setting('taller.expected_test_database', true), '') = ''
       OR current_database() <> current_setting('taller.expected_test_database', true)
       OR current_database() !~ '^taller_pruebas_[a-z0-9_]+$'
       OR coalesce(current_setting('taller.original_database', true), '') = ''
       OR current_database() = current_setting('taller.original_database', true) THEN
        RAISE EXCEPTION 'Destino no autorizado: se requiere la copia de .env.pruebas';
    END IF;
END;
$guard$;

LOCK TABLE public.ordenestrabajo IN ACCESS EXCLUSIVE MODE;
DO $snapshot$
BEGIN
    PERFORM set_config('taller.orders_before', (
        SELECT md5(coalesce(jsonb_agg(to_jsonb(o) ORDER BY id_orden)::text, '[]'))
        FROM public.ordenestrabajo o
    ), true);
END;
$snapshot$;
ALTER TABLE public.ordenestrabajo ALTER COLUMN id_mecanico DROP NOT NULL;

CREATE TABLE public.recepciones (
    id_recepcion integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_orden integer NOT NULL UNIQUE REFERENCES public.ordenestrabajo(id_orden),
    folio varchar(32) NOT NULL UNIQUE CHECK (folio ~ '^REC-[0-9]{8,10}$'),
    fecha_ingreso timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    usuario_recibe integer NOT NULL REFERENCES public.auth_user(id),
    entregado_por varchar(150) NOT NULL CHECK (length(btrim(entregado_por)) > 0),
    kilometraje integer NOT NULL CHECK (kilometraje >= 0),
    combustible varchar(5) NOT NULL CHECK (combustible IN ('vacio','1/4','1/2','3/4','lleno')),
    danos_visibles text NOT NULL DEFAULT '' CHECK (length(danos_visibles) <= 2000),
    observaciones text NOT NULL DEFAULT '' CHECK (length(observaciones) <= 2000),
    pertenencias text NOT NULL DEFAULT '' CHECK (length(pertenencias) <= 2000)
);
CREATE INDEX recepciones_usuario_idx ON public.recepciones(usuario_recibe);
CREATE INDEX recepciones_ingreso_idx ON public.recepciones(fecha_ingreso);

CREATE TABLE public.fotosrecepcion (
    id_foto integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_recepcion integer NOT NULL REFERENCES public.recepciones(id_recepcion),
    clave varchar(255) NOT NULL UNIQUE CHECK (clave ~ '^recepciones/[1-9][0-9]*/[0-9a-f]{32}[.](jpg|png|webp)$'),
    descripcion varchar(300) NOT NULL DEFAULT '',
    tipo varchar(20) NOT NULL CHECK (tipo IN ('image/jpeg','image/png','image/webp')),
    bytes integer NOT NULL CHECK (bytes > 0 AND bytes <= 5242880),
    ancho integer NOT NULL CHECK (ancho > 0 AND ancho <= 8192),
    alto integer NOT NULL CHECK (alto > 0 AND alto <= 8192),
    CHECK (ancho::bigint * alto::bigint <= 24000000)
);
CREATE INDEX fotosrecepcion_recepcion_idx ON public.fotosrecepcion(id_recepcion);

-- Permisos explícitos; no concederlos a cuentas registradas sin autorización.
INSERT INTO public.django_content_type (app_label, model) VALUES ('taller','recepciones')
ON CONFLICT (app_label,model) DO NOTHING;
INSERT INTO public.auth_permission (name,content_type_id,codename)
SELECT p.nombre,c.id,p.codigo
FROM public.django_content_type c
CROSS JOIN (VALUES ('Puede registrar recepciones','add_recepciones'),
                   ('Puede consultar recepciones y fotos privadas','view_recepciones')) p(nombre,codigo)
WHERE c.app_label='taller' AND c.model='recepciones'
ON CONFLICT (content_type_id,codename) DO NOTHING;
INSERT INTO public.auth_group (name) VALUES ('Recepción') ON CONFLICT (name) DO NOTHING;
INSERT INTO public.auth_group_permissions (group_id,permission_id)
SELECT g.id,p.id FROM public.auth_group g
JOIN public.auth_permission p ON p.codename IN ('add_recepciones','view_recepciones')
JOIN public.django_content_type c ON c.id=p.content_type_id
WHERE g.name='Recepción' AND c.app_label='taller' AND c.model='recepciones'
ON CONFLICT (group_id,permission_id) DO NOTHING;

-- No insertar recepciones ni modificar las órdenes históricas.
DO $verify$
BEGIN
    IF current_setting('taller.orders_before') <> (
        SELECT md5(coalesce(jsonb_agg(to_jsonb(o) ORDER BY id_orden)::text, '[]'))
        FROM public.ordenestrabajo o
    ) THEN
        RAISE EXCEPTION 'Las órdenes anteriores deben conservarse sin cambios';
    END IF;
END;
$verify$;
COMMIT;
