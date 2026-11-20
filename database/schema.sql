--
-- PostgreSQL database dump
--

\restrict x3fHBoI13QClizITY2a2cfBqAyDt9dUl7MhbRgPoj4okYN1hG29Vn3clpeij894

-- Dumped from database version 16.15 (Ubuntu 16.15-0ubuntu0.24.04.1)
-- Dumped by pg_dump version 16.15 (Ubuntu 16.15-0ubuntu0.24.04.1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: conservar_vehiculo_historial(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.conservar_vehiculo_historial() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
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
$$;


--
-- Name: impedir_cancelar_con_ejecuciones(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.impedir_cancelar_con_ejecuciones() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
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
$$;


--
-- Name: normalizar_compatibilidad(text); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.normalizar_compatibilidad(text) RETURNS text
    LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
    AS $_$
    SELECT upper(btrim(regexp_replace($1, '[[:space:]]+', ' ', 'g')))
$_$;


--
-- Name: validar_area_ocupada(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.validar_area_ocupada() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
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
$$;


--
-- Name: validar_cupo_ubicacion(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.validar_cupo_ubicacion() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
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
$$;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: ajustescargo; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ajustescargo (
    id_ajuste_cargo integer NOT NULL,
    id_ajuste integer NOT NULL,
    id_orden integer NOT NULL,
    id_cargo_servicio integer,
    id_cargo_refaccion integer,
    importe numeric(24,2) NOT NULL,
    CONSTRAINT ajustescargo_check CHECK ((((id_cargo_servicio IS NOT NULL) AND (id_cargo_refaccion IS NULL)) OR ((id_cargo_servicio IS NULL) AND (id_cargo_refaccion IS NOT NULL)))),
    CONSTRAINT ajustescargo_importe_check CHECK ((importe >= (0)::numeric))
);


--
-- Name: ajustescargo_id_ajuste_cargo_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.ajustescargo ALTER COLUMN id_ajuste_cargo ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.ajustescargo_id_ajuste_cargo_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: ajustesejecucion; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ajustesejecucion (
    id_ajuste integer NOT NULL,
    clave_operacion uuid NOT NULL,
    solicitud jsonb NOT NULL,
    id_orden integer NOT NULL,
    id_ejecucion integer NOT NULL,
    tipo character varying(24) NOT NULL,
    cantidad integer NOT NULL,
    precio_unitario numeric(10,2) NOT NULL,
    importe numeric(24,2) NOT NULL,
    motivo character varying(1000) NOT NULL,
    condicion character varying(20) DEFAULT ''::character varying NOT NULL,
    confirmar_no_utilizada boolean DEFAULT false NOT NULL,
    usuario integer NOT NULL,
    fecha timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ajustesejecucion_cantidad_check CHECK ((cantidad > 0)),
    CONSTRAINT ajustesejecucion_check CHECK ((importe = ((cantidad)::numeric * precio_unitario))),
    CONSTRAINT ajustesejecucion_check1 CHECK (((((tipo)::text = 'correccion_servicio'::text) AND ((condicion)::text = ''::text) AND (NOT confirmar_no_utilizada)) OR (((tipo)::text = 'correccion_pieza'::text) AND ((condicion)::text = ''::text) AND confirmar_no_utilizada) OR (((tipo)::text = 'devolucion_fisica'::text) AND ((condicion)::text = ANY ((ARRAY['apta'::character varying, 'danada'::character varying, 'no_reutilizable'::character varying])::text[])) AND (NOT confirmar_no_utilizada)))),
    CONSTRAINT ajustesejecucion_clave_operacion_check CHECK (((substr((clave_operacion)::text, 15, 1) = '4'::text) AND (substr((clave_operacion)::text, 20, 1) = ANY (ARRAY['8'::text, '9'::text, 'a'::text, 'b'::text])))),
    CONSTRAINT ajustesejecucion_motivo_check CHECK ((length(btrim((motivo)::text)) > 0)),
    CONSTRAINT ajustesejecucion_precio_unitario_check CHECK ((precio_unitario >= (0)::numeric)),
    CONSTRAINT ajustesejecucion_solicitud_check CHECK ((jsonb_typeof(solicitud) = 'object'::text)),
    CONSTRAINT ajustesejecucion_tipo_check CHECK (((tipo)::text = ANY ((ARRAY['correccion_servicio'::character varying, 'correccion_pieza'::character varying, 'devolucion_fisica'::character varying])::text[])))
);


--
-- Name: ajustesejecucion_id_ajuste_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.ajustesejecucion ALTER COLUMN id_ajuste ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.ajustesejecucion_id_ajuste_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: anulacionespago; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.anulacionespago (
    id_anulacion integer NOT NULL,
    clave_operacion uuid NOT NULL,
    id_orden integer NOT NULL,
    id_pago integer NOT NULL,
    monto numeric(10,2) NOT NULL,
    motivo character varying(1000) NOT NULL,
    CONSTRAINT anulacionespago_monto_check CHECK ((monto > (0)::numeric)),
    CONSTRAINT anulacionespago_motivo_check CHECK ((length(btrim((motivo)::text)) > 0))
);


--
-- Name: anulacionespago_id_anulacion_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.anulacionespago ALTER COLUMN id_anulacion ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.anulacionespago_id_anulacion_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: aplicacionesreembolso; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.aplicacionesreembolso (
    id_aplicacion integer NOT NULL,
    id_reembolso integer NOT NULL,
    id_orden integer NOT NULL,
    id_pago integer NOT NULL,
    monto numeric(10,2) NOT NULL,
    CONSTRAINT aplicacionesreembolso_monto_check CHECK ((monto > (0)::numeric))
);


--
-- Name: aplicacionesreembolso_id_aplicacion_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.aplicacionesreembolso ALTER COLUMN id_aplicacion ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.aplicacionesreembolso_id_aplicacion_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: aplicacionesrefaccion; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.aplicacionesrefaccion (
    id_aplicacion integer NOT NULL,
    id_refaccion integer NOT NULL,
    marca character varying(50) NOT NULL,
    modelo character varying(50) NOT NULL,
    anio_inicial integer NOT NULL,
    anio_final integer NOT NULL,
    motorizacion character varying(100) DEFAULT ''::character varying NOT NULL,
    CONSTRAINT aplicacionesrefaccion_anio_inicial_check CHECK (((anio_inicial >= 1900) AND (anio_inicial <= 2100))),
    CONSTRAINT aplicacionesrefaccion_check CHECK ((((anio_final >= 1900) AND (anio_final <= 2100)) AND (anio_final >= anio_inicial))),
    CONSTRAINT aplicacionesrefaccion_marca_check CHECK ((length(public.normalizar_compatibilidad((marca)::text)) > 0)),
    CONSTRAINT aplicacionesrefaccion_modelo_check CHECK ((length(public.normalizar_compatibilidad((modelo)::text)) > 0))
);


--
-- Name: aplicacionesrefaccion_id_aplicacion_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.aplicacionesrefaccion ALTER COLUMN id_aplicacion ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.aplicacionesrefaccion_id_aplicacion_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: areastaller; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.areastaller (
    id_area integer NOT NULL,
    nombre character varying(100) NOT NULL,
    descripcion character varying(1000) DEFAULT ''::character varying NOT NULL,
    capacidad integer NOT NULL,
    activo boolean DEFAULT true NOT NULL,
    CONSTRAINT areastaller_capacidad_check CHECK ((capacidad >= 1)),
    CONSTRAINT areastaller_nombre_check CHECK (((length(btrim((nombre)::text)) > 0) AND ((nombre)::text = btrim((nombre)::text))))
);


--
-- Name: areastaller_id_area_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.areastaller ALTER COLUMN id_area ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.areastaller_id_area_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: auth_group; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.auth_group (
    id integer NOT NULL,
    name character varying(150) NOT NULL
);


--
-- Name: auth_group_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.auth_group ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.auth_group_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: auth_group_permissions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.auth_group_permissions (
    id bigint NOT NULL,
    group_id integer NOT NULL,
    permission_id integer NOT NULL
);


--
-- Name: auth_group_permissions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.auth_group_permissions ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.auth_group_permissions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: auth_permission; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.auth_permission (
    id integer NOT NULL,
    name character varying(255) NOT NULL,
    content_type_id integer NOT NULL,
    codename character varying(100) NOT NULL
);


--
-- Name: auth_permission_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.auth_permission ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.auth_permission_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: auth_user; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.auth_user (
    id integer NOT NULL,
    password character varying(128) NOT NULL,
    last_login timestamp with time zone,
    is_superuser boolean NOT NULL,
    username character varying(150) NOT NULL,
    first_name character varying(150) NOT NULL,
    last_name character varying(150) NOT NULL,
    email character varying(254) NOT NULL,
    is_staff boolean NOT NULL,
    is_active boolean NOT NULL,
    date_joined timestamp with time zone NOT NULL
);


--
-- Name: auth_user_groups; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.auth_user_groups (
    id bigint NOT NULL,
    user_id integer NOT NULL,
    group_id integer NOT NULL
);


--
-- Name: auth_user_groups_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.auth_user_groups ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.auth_user_groups_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: auth_user_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.auth_user ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.auth_user_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: auth_user_user_permissions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.auth_user_user_permissions (
    id bigint NOT NULL,
    user_id integer NOT NULL,
    permission_id integer NOT NULL
);


--
-- Name: auth_user_user_permissions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.auth_user_user_permissions ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.auth_user_user_permissions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: categoriasrefacciones; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.categoriasrefacciones (
    id_categoria integer NOT NULL,
    nombre character varying(80) NOT NULL
);


--
-- Name: categoriasrefacciones_id_categoria_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.categoriasrefacciones ALTER COLUMN id_categoria ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.categoriasrefacciones_id_categoria_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: citas; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.citas (
    id_cita integer NOT NULL,
    id_vehiculo integer NOT NULL,
    fecha date NOT NULL,
    horario character varying(5) NOT NULL,
    motivo character varying(200) NOT NULL,
    estado character varying(20) NOT NULL,
    CONSTRAINT citas_estado_check CHECK (((estado)::text = ANY (ARRAY[('Programada'::character varying)::text, ('Atendida'::character varying)::text, ('Cancelada'::character varying)::text]))),
    CONSTRAINT citas_horario_check CHECK (((horario)::text ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'::text))
);


--
-- Name: citas_id_cita_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.citas ALTER COLUMN id_cita ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.citas_id_cita_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: clientes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.clientes (
    id_cliente integer NOT NULL,
    nombre character varying(100) NOT NULL,
    telefono character varying(20) NOT NULL,
    correo character varying(120),
    apellidos character varying(100),
    telefono_alternativo character varying(20),
    calle_numero character varying(200),
    colonia character varying(100),
    municipio character varying(100),
    estado character varying(100),
    codigo_postal character varying(5),
    CONSTRAINT clientes_codigo_postal_check CHECK (((codigo_postal IS NULL) OR ((codigo_postal)::text = ''::text) OR ((codigo_postal)::text ~ '^[0-9]{5}$'::text)))
);


--
-- Name: clientes_id_cliente_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.clientes ALTER COLUMN id_cliente ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.clientes_id_cliente_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: compras; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.compras (
    id_compra integer NOT NULL,
    id_proveedor integer NOT NULL,
    fecha date NOT NULL,
    referencia character varying(80) NOT NULL
);


--
-- Name: compras_id_compra_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.compras ALTER COLUMN id_compra ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.compras_id_compra_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: decisionespresupuesto; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.decisionespresupuesto (
    id_decision integer NOT NULL,
    id_presupuesto integer NOT NULL,
    decision character varying(10) NOT NULL,
    persona character varying(150) NOT NULL,
    medio character varying(12) NOT NULL,
    observacion character varying(1000) DEFAULT ''::character varying NOT NULL,
    fecha timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    usuario_comunica integer NOT NULL,
    CONSTRAINT decisionespresupuesto_decision_check CHECK (((decision)::text = ANY ((ARRAY['Autorizado'::character varying, 'Rechazado'::character varying])::text[]))),
    CONSTRAINT decisionespresupuesto_medio_check CHECK (((medio)::text = ANY ((ARRAY['telefono'::character varying, 'whatsapp'::character varying, 'presencial'::character varying])::text[]))),
    CONSTRAINT decisionespresupuesto_persona_check CHECK ((length(btrim((persona)::text)) > 0))
);


--
-- Name: decisionespresupuesto_id_decision_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.decisionespresupuesto ALTER COLUMN id_decision ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.decisionespresupuesto_id_decision_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: detallecompra; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.detallecompra (
    id_detalle_compra integer NOT NULL,
    id_compra integer NOT NULL,
    id_refaccion integer NOT NULL,
    cantidad integer NOT NULL,
    costo_unitario numeric(10,2) NOT NULL,
    CONSTRAINT detallecompra_cantidad_check CHECK ((cantidad > 0)),
    CONSTRAINT detallecompra_costo_unitario_check CHECK ((costo_unitario >= (0)::numeric))
);


--
-- Name: detallecompra_id_detalle_compra_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.detallecompra ALTER COLUMN id_detalle_compra ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.detallecompra_id_detalle_compra_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: detalleorden; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.detalleorden (
    id_detalle integer NOT NULL,
    id_orden integer NOT NULL,
    id_servicio integer NOT NULL,
    cantidad integer NOT NULL,
    precio_unitario numeric(10,2) NOT NULL,
    id_ejecucion integer,
    CONSTRAINT detalleorden_cantidad_check CHECK ((cantidad > 0)),
    CONSTRAINT detalleorden_precio_unitario_check CHECK ((precio_unitario >= (0)::numeric))
);


--
-- Name: detalleorden_id_detalle_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.detalleorden ALTER COLUMN id_detalle ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.detalleorden_id_detalle_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: diagnosticos; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.diagnosticos (
    id_diagnostico integer NOT NULL,
    id_orden integer NOT NULL,
    fecha date NOT NULL,
    descripcion character varying(5000) NOT NULL,
    trabajo_recomendado character varying(5000) DEFAULT ''::character varying NOT NULL,
    registrado_en timestamp with time zone,
    usuario integer
);


--
-- Name: diagnosticos_id_diagnostico_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.diagnosticos ALTER COLUMN id_diagnostico ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.diagnosticos_id_diagnostico_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: django_admin_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.django_admin_log (
    id integer NOT NULL,
    action_time timestamp with time zone NOT NULL,
    object_id text,
    object_repr character varying(200) NOT NULL,
    action_flag smallint NOT NULL,
    change_message text NOT NULL,
    content_type_id integer,
    user_id integer NOT NULL,
    CONSTRAINT django_admin_log_action_flag_check CHECK ((action_flag >= 0))
);


--
-- Name: django_admin_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.django_admin_log ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.django_admin_log_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: django_content_type; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.django_content_type (
    id integer NOT NULL,
    app_label character varying(100) NOT NULL,
    model character varying(100) NOT NULL
);


--
-- Name: django_content_type_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.django_content_type ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.django_content_type_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: django_migrations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.django_migrations (
    id bigint NOT NULL,
    app character varying(255) NOT NULL,
    name character varying(255) NOT NULL,
    applied timestamp with time zone NOT NULL
);


--
-- Name: django_migrations_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.django_migrations ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.django_migrations_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: django_session; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.django_session (
    session_key character varying(40) NOT NULL,
    session_data text NOT NULL,
    expire_date timestamp with time zone NOT NULL
);


--
-- Name: ejecucionesorden; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ejecucionesorden (
    id_ejecucion integer NOT NULL,
    clave_operacion uuid NOT NULL,
    solicitud jsonb NOT NULL,
    id_orden integer NOT NULL,
    id_partida integer NOT NULL,
    usuario integer NOT NULL,
    fecha timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    cantidad integer NOT NULL,
    tipo character varying(10) NOT NULL,
    codigo character varying(30) DEFAULT ''::character varying NOT NULL,
    descripcion character varying(1000) NOT NULL,
    precio_unitario numeric(10,2) NOT NULL,
    subtotal numeric(24,2) NOT NULL,
    compatibilidad jsonb,
    CONSTRAINT ejecucionesorden_cantidad_check CHECK ((cantidad > 0)),
    CONSTRAINT ejecucionesorden_check CHECK ((subtotal = ((cantidad)::numeric * precio_unitario))),
    CONSTRAINT ejecucionesorden_check1 CHECK (((((tipo)::text = 'servicio'::text) AND (compatibilidad IS NULL)) OR (((tipo)::text = 'refaccion'::text) AND (compatibilidad IS NOT NULL) AND (jsonb_typeof(compatibilidad) = 'object'::text)))),
    CONSTRAINT ejecucionesorden_clave_operacion_check CHECK (((substr((clave_operacion)::text, 15, 1) = '4'::text) AND (substr((clave_operacion)::text, 20, 1) = ANY (ARRAY['8'::text, '9'::text, 'a'::text, 'b'::text])))),
    CONSTRAINT ejecucionesorden_descripcion_check CHECK ((length(btrim((descripcion)::text)) > 0)),
    CONSTRAINT ejecucionesorden_precio_unitario_check CHECK ((precio_unitario >= (0)::numeric)),
    CONSTRAINT ejecucionesorden_solicitud_check CHECK ((jsonb_typeof(solicitud) = 'object'::text)),
    CONSTRAINT ejecucionesorden_tipo_check CHECK (((tipo)::text = ANY ((ARRAY['servicio'::character varying, 'refaccion'::character varying])::text[])))
);


--
-- Name: ejecucionesorden_id_ejecucion_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.ejecucionesorden ALTER COLUMN id_ejecucion ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.ejecucionesorden_id_ejecucion_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: eventospresupuesto; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.eventospresupuesto (
    id_evento integer NOT NULL,
    id_presupuesto integer NOT NULL,
    tipo character varying(16) NOT NULL,
    estado_anterior character varying(32) DEFAULT ''::character varying NOT NULL,
    estado_nuevo character varying(32) NOT NULL,
    fecha timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    usuario integer NOT NULL,
    detalle jsonb DEFAULT '{}'::jsonb NOT NULL,
    CONSTRAINT eventospresupuesto_detalle_check CHECK ((jsonb_typeof(detalle) = 'object'::text)),
    CONSTRAINT eventospresupuesto_tipo_check CHECK (((tipo)::text = ANY ((ARRAY['creado'::character varying, 'actualizado'::character varying, 'emitido'::character varying, 'autorizado'::character varying, 'rechazado'::character varying, 'sustituido'::character varying])::text[])))
);


--
-- Name: eventospresupuesto_id_evento_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.eventospresupuesto ALTER COLUMN id_evento ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.eventospresupuesto_id_evento_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: fotosrecepcion; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.fotosrecepcion (
    id_foto integer NOT NULL,
    id_recepcion integer NOT NULL,
    clave character varying(255) NOT NULL,
    descripcion character varying(300) DEFAULT ''::character varying NOT NULL,
    tipo character varying(20) NOT NULL,
    bytes integer NOT NULL,
    ancho integer NOT NULL,
    alto integer NOT NULL,
    CONSTRAINT fotosrecepcion_alto_check CHECK (((alto > 0) AND (alto <= 8192))),
    CONSTRAINT fotosrecepcion_ancho_check CHECK (((ancho > 0) AND (ancho <= 8192))),
    CONSTRAINT fotosrecepcion_bytes_check CHECK (((bytes > 0) AND (bytes <= 5242880))),
    CONSTRAINT fotosrecepcion_check CHECK ((((ancho)::bigint * (alto)::bigint) <= 24000000)),
    CONSTRAINT fotosrecepcion_clave_check CHECK (((clave)::text ~ '^recepciones/[1-9][0-9]*/[0-9a-f]{32}[.](jpg|png|webp)$'::text)),
    CONSTRAINT fotosrecepcion_tipo_check CHECK (((tipo)::text = ANY ((ARRAY['image/jpeg'::character varying, 'image/png'::character varying, 'image/webp'::character varying])::text[])))
);


--
-- Name: fotosrecepcion_id_foto_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.fotosrecepcion ALTER COLUMN id_foto ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.fotosrecepcion_id_foto_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: mecanicos; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.mecanicos (
    id_mecanico integer NOT NULL,
    nombre character varying(100) NOT NULL,
    especialidad character varying(80) NOT NULL,
    telefono character varying(20) NOT NULL
);


--
-- Name: mecanicos_id_mecanico_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.mecanicos ALTER COLUMN id_mecanico ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.mecanicos_id_mecanico_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: movimientosinventarioajuste; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.movimientosinventarioajuste (
    id_movimiento integer NOT NULL,
    id_ajuste integer NOT NULL,
    id_refaccion integer NOT NULL,
    tipo character varying(24) NOT NULL,
    cantidad integer NOT NULL,
    cantidad_disponible integer NOT NULL,
    destino character varying(20) NOT NULL,
    CONSTRAINT movimientosinventarioajuste_cantidad_check CHECK ((cantidad > 0)),
    CONSTRAINT movimientosinventarioajuste_check CHECK (((((destino)::text = 'disponible'::text) AND (cantidad_disponible = cantidad)) OR (((destino)::text = 'no_reutilizable'::text) AND (cantidad_disponible = 0)))),
    CONSTRAINT movimientosinventarioajuste_check1 CHECK ((((tipo)::text <> 'correccion_consumo'::text) OR ((destino)::text = 'disponible'::text))),
    CONSTRAINT movimientosinventarioajuste_destino_check CHECK (((destino)::text = ANY ((ARRAY['disponible'::character varying, 'no_reutilizable'::character varying])::text[]))),
    CONSTRAINT movimientosinventarioajuste_tipo_check CHECK (((tipo)::text = ANY ((ARRAY['correccion_consumo'::character varying, 'devolucion_fisica'::character varying])::text[])))
);


--
-- Name: movimientosinventarioajuste_id_movimiento_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.movimientosinventarioajuste ALTER COLUMN id_movimiento ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.movimientosinventarioajuste_id_movimiento_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: movimientosvehiculo; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.movimientosvehiculo (
    id_movimiento integer NOT NULL,
    id_orden integer NOT NULL,
    tipo character varying(16) NOT NULL,
    origen integer,
    destino integer,
    fecha timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    usuario integer NOT NULL,
    observacion character varying(1000) DEFAULT ''::character varying NOT NULL,
    CONSTRAINT movimientosvehiculo_check CHECK (((((tipo)::text <> 'ingreso'::text) OR (origen IS NULL)) AND (((tipo)::text <> 'traslado'::text) OR (destino IS NOT NULL)) AND (((tipo)::text <> ALL ((ARRAY['sin_asignar'::character varying, 'salida'::character varying])::text[])) OR (destino IS NULL)))),
    CONSTRAINT movimientosvehiculo_tipo_check CHECK (((tipo)::text = ANY ((ARRAY['ingreso'::character varying, 'traslado'::character varying, 'sin_asignar'::character varying, 'salida'::character varying])::text[])))
);


--
-- Name: movimientosvehiculo_id_movimiento_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.movimientosvehiculo ALTER COLUMN id_movimiento ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.movimientosvehiculo_id_movimiento_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: operacionescobro; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.operacionescobro (
    clave_operacion uuid NOT NULL,
    id_orden integer NOT NULL,
    tipo character varying(12) NOT NULL,
    solicitud jsonb NOT NULL,
    usuario integer NOT NULL,
    fecha timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT operacionescobro_clave_operacion_check CHECK (((substr((clave_operacion)::text, 15, 1) = '4'::text) AND (substr((clave_operacion)::text, 20, 1) = ANY (ARRAY['8'::text, '9'::text, 'a'::text, 'b'::text])))),
    CONSTRAINT operacionescobro_solicitud_check CHECK ((jsonb_typeof(solicitud) = 'object'::text)),
    CONSTRAINT operacionescobro_tipo_check CHECK (((tipo)::text = ANY ((ARRAY['cobro'::character varying, 'anulacion'::character varying, 'reembolso'::character varying])::text[])))
);


--
-- Name: operacionesorden; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.operacionesorden (
    clave_operacion uuid NOT NULL,
    id_orden integer NOT NULL,
    tipo character varying(12) NOT NULL,
    solicitud jsonb NOT NULL,
    usuario integer NOT NULL,
    fecha timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    estado_anterior character varying(20) NOT NULL,
    estado_resultante character varying(20) NOT NULL,
    observacion character varying(1000) DEFAULT ''::character varying NOT NULL,
    motivo character varying(1000) DEFAULT ''::character varying NOT NULL,
    recibe_nombre character varying(150) DEFAULT ''::character varying NOT NULL,
    id_salida integer,
    contexto jsonb NOT NULL,
    CONSTRAINT operacionesorden_check CHECK (((((tipo)::text = 'terminar'::text) AND ((estado_anterior)::text = ANY ((ARRAY['Pendiente'::character varying, 'En proceso'::character varying])::text[])) AND ((estado_resultante)::text = 'Terminada'::text) AND ((motivo)::text = ''::text) AND ((recibe_nombre)::text = ''::text) AND (id_salida IS NULL)) OR (((tipo)::text = 'cancelar'::text) AND ((estado_anterior)::text = ANY ((ARRAY['Pendiente'::character varying, 'En proceso'::character varying])::text[])) AND ((estado_resultante)::text = 'Cancelada'::text) AND (length(btrim((motivo)::text)) > 0) AND ((recibe_nombre)::text = ''::text) AND (id_salida IS NULL)) OR (((tipo)::text = 'entregar'::text) AND ((estado_anterior)::text = ANY ((ARRAY['Terminada'::character varying, 'Cancelada'::character varying])::text[])) AND ((estado_resultante)::text = (estado_anterior)::text) AND (length(btrim((recibe_nombre)::text)) > 0) AND ((motivo)::text = ''::text)))),
    CONSTRAINT operacionesorden_clave_operacion_check CHECK (((substr((clave_operacion)::text, 15, 1) = '4'::text) AND (substr((clave_operacion)::text, 20, 1) = ANY (ARRAY['8'::text, '9'::text, 'a'::text, 'b'::text])))),
    CONSTRAINT operacionesorden_contexto_check CHECK ((jsonb_typeof(contexto) = 'object'::text)),
    CONSTRAINT operacionesorden_solicitud_check CHECK ((jsonb_typeof(solicitud) = 'object'::text)),
    CONSTRAINT operacionesorden_tipo_check CHECK (((tipo)::text = ANY ((ARRAY['terminar'::character varying, 'cancelar'::character varying, 'entregar'::character varying])::text[])))
);


--
-- Name: ordenestrabajo; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ordenestrabajo (
    id_orden integer NOT NULL,
    id_vehiculo integer NOT NULL,
    id_mecanico integer,
    fecha date NOT NULL,
    motivo character varying(200) NOT NULL,
    estado character varying(20) NOT NULL,
    CONSTRAINT ordenestrabajo_estado_check CHECK (((estado)::text = ANY (ARRAY[('Pendiente'::character varying)::text, ('En proceso'::character varying)::text, ('Terminada'::character varying)::text, ('Cancelada'::character varying)::text])))
);


--
-- Name: ordenestrabajo_id_orden_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.ordenestrabajo ALTER COLUMN id_orden ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.ordenestrabajo_id_orden_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: pagos; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pagos (
    id_pago integer NOT NULL,
    id_orden integer NOT NULL,
    fecha date NOT NULL,
    monto numeric(10,2) NOT NULL,
    metodo character varying(20) NOT NULL,
    CONSTRAINT pagos_metodo_check CHECK (((metodo)::text = ANY (ARRAY[('Efectivo'::character varying)::text, ('Tarjeta'::character varying)::text, ('Transferencia'::character varying)::text]))),
    CONSTRAINT pagos_monto_check CHECK ((monto > (0)::numeric))
);


--
-- Name: pagos_id_pago_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.pagos ALTER COLUMN id_pago ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.pagos_id_pago_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: partidaspresupuesto; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.partidaspresupuesto (
    id_partida integer NOT NULL,
    id_presupuesto integer NOT NULL,
    posicion integer NOT NULL,
    tipo character varying(10) NOT NULL,
    id_servicio integer,
    id_refaccion integer,
    codigo character varying(30) DEFAULT ''::character varying NOT NULL,
    descripcion character varying(1000) NOT NULL,
    cantidad integer NOT NULL,
    precio_unitario numeric(10,2) NOT NULL,
    subtotal numeric(24,2) NOT NULL,
    compatibilidad jsonb,
    CONSTRAINT partidaspresupuesto_cantidad_check CHECK ((cantidad > 0)),
    CONSTRAINT partidaspresupuesto_check CHECK ((subtotal = ((cantidad)::numeric * precio_unitario))),
    CONSTRAINT partidaspresupuesto_check1 CHECK (((((tipo)::text = 'servicio'::text) AND (id_servicio IS NOT NULL) AND (id_refaccion IS NULL) AND (compatibilidad IS NULL)) OR (((tipo)::text = 'refaccion'::text) AND (id_refaccion IS NOT NULL) AND (id_servicio IS NULL) AND (jsonb_typeof(compatibilidad) = 'object'::text) AND (compatibilidad IS NOT NULL)))),
    CONSTRAINT partidaspresupuesto_descripcion_check CHECK ((length(btrim((descripcion)::text)) > 0)),
    CONSTRAINT partidaspresupuesto_posicion_check CHECK ((posicion > 0)),
    CONSTRAINT partidaspresupuesto_precio_unitario_check CHECK ((precio_unitario >= (0)::numeric)),
    CONSTRAINT partidaspresupuesto_tipo_check CHECK (((tipo)::text = ANY ((ARRAY['servicio'::character varying, 'refaccion'::character varying])::text[])))
);


--
-- Name: partidaspresupuesto_id_partida_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.partidaspresupuesto ALTER COLUMN id_partida ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.partidaspresupuesto_id_partida_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: presupuestos; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.presupuestos (
    id_presupuesto integer NOT NULL,
    id_orden integer NOT NULL,
    version integer NOT NULL,
    revision integer DEFAULT 1 NOT NULL,
    estado character varying(32) DEFAULT 'Borrador'::character varying NOT NULL,
    creado_en timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    creado_por integer NOT NULL,
    emitido_en timestamp with time zone,
    emitido_por integer,
    origen integer,
    total numeric(24,2) DEFAULT 0 NOT NULL,
    contexto jsonb DEFAULT '{}'::jsonb NOT NULL,
    CONSTRAINT presupuestos_check CHECK (((((estado)::text = 'Borrador'::text) AND (emitido_en IS NULL) AND (emitido_por IS NULL)) OR (((estado)::text <> 'Borrador'::text) AND (emitido_en IS NOT NULL) AND (emitido_por IS NOT NULL)))),
    CONSTRAINT presupuestos_contexto_check CHECK ((jsonb_typeof(contexto) = 'object'::text)),
    CONSTRAINT presupuestos_estado_check CHECK (((estado)::text = ANY ((ARRAY['Borrador'::character varying, 'Pendiente de autorización'::character varying, 'Autorizado'::character varying, 'Rechazado'::character varying, 'Sustituido'::character varying])::text[]))),
    CONSTRAINT presupuestos_revision_check CHECK ((revision > 0)),
    CONSTRAINT presupuestos_total_check CHECK ((total >= (0)::numeric)),
    CONSTRAINT presupuestos_version_check CHECK ((version > 0))
);


--
-- Name: presupuestos_id_presupuesto_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.presupuestos ALTER COLUMN id_presupuesto ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.presupuestos_id_presupuesto_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: proveedores; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.proveedores (
    id_proveedor integer NOT NULL,
    nombre character varying(100) NOT NULL,
    telefono character varying(20) NOT NULL,
    rfc character varying(13) NOT NULL
);


--
-- Name: proveedores_id_proveedor_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.proveedores ALTER COLUMN id_proveedor ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.proveedores_id_proveedor_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: recepciones; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.recepciones (
    id_recepcion integer NOT NULL,
    id_orden integer NOT NULL,
    folio character varying(32) NOT NULL,
    fecha_ingreso timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    usuario_recibe integer NOT NULL,
    entregado_por character varying(150) NOT NULL,
    kilometraje integer NOT NULL,
    combustible character varying(5) NOT NULL,
    danos_visibles text DEFAULT ''::text NOT NULL,
    observaciones text DEFAULT ''::text NOT NULL,
    pertenencias text DEFAULT ''::text NOT NULL,
    CONSTRAINT recepciones_combustible_check CHECK (((combustible)::text = ANY ((ARRAY['vacio'::character varying, '1/4'::character varying, '1/2'::character varying, '3/4'::character varying, 'lleno'::character varying])::text[]))),
    CONSTRAINT recepciones_danos_visibles_check CHECK ((length(danos_visibles) <= 2000)),
    CONSTRAINT recepciones_entregado_por_check CHECK ((length(btrim((entregado_por)::text)) > 0)),
    CONSTRAINT recepciones_folio_check CHECK (((folio)::text ~ '^REC-[0-9]{8,10}$'::text)),
    CONSTRAINT recepciones_kilometraje_check CHECK ((kilometraje >= 0)),
    CONSTRAINT recepciones_observaciones_check CHECK ((length(observaciones) <= 2000)),
    CONSTRAINT recepciones_pertenencias_check CHECK ((length(pertenencias) <= 2000))
);


--
-- Name: recepciones_id_recepcion_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.recepciones ALTER COLUMN id_recepcion ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.recepciones_id_recepcion_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: reembolsos; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.reembolsos (
    id_reembolso integer NOT NULL,
    clave_operacion uuid NOT NULL,
    id_orden integer NOT NULL,
    monto numeric(24,2) NOT NULL,
    metodo character varying(20) NOT NULL,
    referencia character varying(200) DEFAULT ''::character varying NOT NULL,
    motivo character varying(1000) NOT NULL,
    CONSTRAINT reembolsos_metodo_check CHECK (((metodo)::text = ANY ((ARRAY['Efectivo'::character varying, 'Tarjeta'::character varying, 'Transferencia'::character varying])::text[]))),
    CONSTRAINT reembolsos_monto_check CHECK ((monto > (0)::numeric)),
    CONSTRAINT reembolsos_motivo_check CHECK ((length(btrim((motivo)::text)) > 0))
);


--
-- Name: reembolsos_id_reembolso_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.reembolsos ALTER COLUMN id_reembolso ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.reembolsos_id_reembolso_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: refacciones; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.refacciones (
    id_refaccion integer NOT NULL,
    id_categoria integer NOT NULL,
    nombre character varying(100) NOT NULL,
    codigo character varying(30) NOT NULL,
    precio_venta numeric(10,2) NOT NULL,
    stock_minimo integer NOT NULL,
    clasificacion character varying(16) DEFAULT 'sin_clasificar'::character varying NOT NULL,
    CONSTRAINT refacciones_clasificacion_check CHECK (((clasificacion)::text = ANY ((ARRAY['sin_clasificar'::character varying, 'universal'::character varying, 'especifica'::character varying])::text[]))),
    CONSTRAINT refacciones_precio_venta_check CHECK ((precio_venta >= (0)::numeric)),
    CONSTRAINT refacciones_stock_minimo_check CHECK ((stock_minimo >= 0))
);


--
-- Name: refacciones_id_refaccion_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.refacciones ALTER COLUMN id_refaccion ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.refacciones_id_refaccion_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: refaccionesorden; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.refaccionesorden (
    id_refaccion_orden integer NOT NULL,
    id_orden integer NOT NULL,
    id_refaccion integer NOT NULL,
    cantidad integer NOT NULL,
    precio_unitario numeric(10,2) NOT NULL,
    id_ejecucion integer,
    CONSTRAINT refaccionesorden_cantidad_check CHECK ((cantidad > 0)),
    CONSTRAINT refaccionesorden_precio_unitario_check CHECK ((precio_unitario >= (0)::numeric))
);


--
-- Name: refaccionesorden_id_refaccion_orden_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.refaccionesorden ALTER COLUMN id_refaccion_orden ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.refaccionesorden_id_refaccion_orden_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: registroscobro; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.registroscobro (
    id_registro integer NOT NULL,
    clave_operacion uuid NOT NULL,
    id_orden integer NOT NULL,
    id_pago integer NOT NULL,
    referencia character varying(200) DEFAULT ''::character varying NOT NULL,
    observacion character varying(1000) DEFAULT ''::character varying NOT NULL
);


--
-- Name: registroscobro_id_registro_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.registroscobro ALTER COLUMN id_registro ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.registroscobro_id_registro_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: servicios; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.servicios (
    id_servicio integer NOT NULL,
    descripcion character varying(100) NOT NULL,
    costo_base numeric(10,2) NOT NULL,
    CONSTRAINT servicios_costo_base_check CHECK ((costo_base >= (0)::numeric))
);


--
-- Name: servicios_id_servicio_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.servicios ALTER COLUMN id_servicio ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.servicios_id_servicio_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: ubicacionesvehiculo; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ubicacionesvehiculo (
    id_vehiculo integer NOT NULL,
    id_orden integer NOT NULL,
    id_area integer
);


--
-- Name: validacionescompatibilidad; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.validacionescompatibilidad (
    id_validacion integer NOT NULL,
    id_detalle integer,
    detalle_original integer NOT NULL,
    id_orden integer NOT NULL,
    id_refaccion integer NOT NULL,
    usuario integer NOT NULL,
    fecha timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    estado character varying(16) NOT NULL,
    observacion character varying(1000) DEFAULT ''::character varying NOT NULL,
    evidencia jsonb NOT NULL,
    CONSTRAINT validacionescompatibilidad_check CHECK ((((estado)::text <> 'por_verificar'::text) OR (length(btrim((observacion)::text)) > 0))),
    CONSTRAINT validacionescompatibilidad_estado_check CHECK (((estado)::text = ANY ((ARRAY['compatible'::character varying, 'por_verificar'::character varying])::text[]))),
    CONSTRAINT validacionescompatibilidad_evidencia_check CHECK ((jsonb_typeof(evidencia) = 'object'::text))
);


--
-- Name: validacionescompatibilidad_id_validacion_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.validacionescompatibilidad ALTER COLUMN id_validacion ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.validacionescompatibilidad_id_validacion_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: vehiculos; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.vehiculos (
    id_vehiculo integer NOT NULL,
    id_cliente integer NOT NULL,
    placas character varying(15) NOT NULL,
    marca character varying(50) NOT NULL,
    modelo character varying(50) NOT NULL,
    anio integer NOT NULL,
    motorizacion character varying(100) DEFAULT ''::character varying NOT NULL,
    CONSTRAINT vehiculos_anio_check CHECK (((anio >= 1900) AND (anio <= 2100)))
);


--
-- Name: vehiculos_id_vehiculo_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.vehiculos ALTER COLUMN id_vehiculo ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.vehiculos_id_vehiculo_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: ajustescargo ajustescargo_id_ajuste_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ajustescargo
    ADD CONSTRAINT ajustescargo_id_ajuste_key UNIQUE (id_ajuste);


--
-- Name: ajustescargo ajustescargo_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ajustescargo
    ADD CONSTRAINT ajustescargo_pkey PRIMARY KEY (id_ajuste_cargo);


--
-- Name: ajustesejecucion ajustesejecucion_clave_operacion_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ajustesejecucion
    ADD CONSTRAINT ajustesejecucion_clave_operacion_key UNIQUE (clave_operacion);


--
-- Name: ajustesejecucion ajustesejecucion_id_ajuste_id_orden_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ajustesejecucion
    ADD CONSTRAINT ajustesejecucion_id_ajuste_id_orden_key UNIQUE (id_ajuste, id_orden);


--
-- Name: ajustesejecucion ajustesejecucion_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ajustesejecucion
    ADD CONSTRAINT ajustesejecucion_pkey PRIMARY KEY (id_ajuste);


--
-- Name: anulacionespago anulacionespago_clave_operacion_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anulacionespago
    ADD CONSTRAINT anulacionespago_clave_operacion_key UNIQUE (clave_operacion);


--
-- Name: anulacionespago anulacionespago_id_pago_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anulacionespago
    ADD CONSTRAINT anulacionespago_id_pago_key UNIQUE (id_pago);


--
-- Name: anulacionespago anulacionespago_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anulacionespago
    ADD CONSTRAINT anulacionespago_pkey PRIMARY KEY (id_anulacion);


--
-- Name: aplicacionesreembolso aplicacionesreembolso_id_reembolso_id_pago_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.aplicacionesreembolso
    ADD CONSTRAINT aplicacionesreembolso_id_reembolso_id_pago_key UNIQUE (id_reembolso, id_pago);


--
-- Name: aplicacionesreembolso aplicacionesreembolso_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.aplicacionesreembolso
    ADD CONSTRAINT aplicacionesreembolso_pkey PRIMARY KEY (id_aplicacion);


--
-- Name: aplicacionesrefaccion aplicacionesrefaccion_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.aplicacionesrefaccion
    ADD CONSTRAINT aplicacionesrefaccion_pkey PRIMARY KEY (id_aplicacion);


--
-- Name: areastaller areastaller_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.areastaller
    ADD CONSTRAINT areastaller_pkey PRIMARY KEY (id_area);


--
-- Name: auth_group auth_group_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_group
    ADD CONSTRAINT auth_group_name_key UNIQUE (name);


--
-- Name: auth_group_permissions auth_group_permissions_group_id_permission_id_0cd325b0_uniq; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_group_permissions
    ADD CONSTRAINT auth_group_permissions_group_id_permission_id_0cd325b0_uniq UNIQUE (group_id, permission_id);


--
-- Name: auth_group_permissions auth_group_permissions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_group_permissions
    ADD CONSTRAINT auth_group_permissions_pkey PRIMARY KEY (id);


--
-- Name: auth_group auth_group_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_group
    ADD CONSTRAINT auth_group_pkey PRIMARY KEY (id);


--
-- Name: auth_permission auth_permission_content_type_id_codename_01ab375a_uniq; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_permission
    ADD CONSTRAINT auth_permission_content_type_id_codename_01ab375a_uniq UNIQUE (content_type_id, codename);


--
-- Name: auth_permission auth_permission_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_permission
    ADD CONSTRAINT auth_permission_pkey PRIMARY KEY (id);


--
-- Name: auth_user_groups auth_user_groups_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_user_groups
    ADD CONSTRAINT auth_user_groups_pkey PRIMARY KEY (id);


--
-- Name: auth_user_groups auth_user_groups_user_id_group_id_94350c0c_uniq; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_user_groups
    ADD CONSTRAINT auth_user_groups_user_id_group_id_94350c0c_uniq UNIQUE (user_id, group_id);


--
-- Name: auth_user auth_user_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_user
    ADD CONSTRAINT auth_user_pkey PRIMARY KEY (id);


--
-- Name: auth_user_user_permissions auth_user_user_permissions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_user_user_permissions
    ADD CONSTRAINT auth_user_user_permissions_pkey PRIMARY KEY (id);


--
-- Name: auth_user_user_permissions auth_user_user_permissions_user_id_permission_id_14a6b632_uniq; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_user_user_permissions
    ADD CONSTRAINT auth_user_user_permissions_user_id_permission_id_14a6b632_uniq UNIQUE (user_id, permission_id);


--
-- Name: auth_user auth_user_username_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_user
    ADD CONSTRAINT auth_user_username_key UNIQUE (username);


--
-- Name: categoriasrefacciones categoriasrefacciones_nombre_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.categoriasrefacciones
    ADD CONSTRAINT categoriasrefacciones_nombre_key UNIQUE (nombre);


--
-- Name: categoriasrefacciones categoriasrefacciones_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.categoriasrefacciones
    ADD CONSTRAINT categoriasrefacciones_pkey PRIMARY KEY (id_categoria);


--
-- Name: citas citas_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.citas
    ADD CONSTRAINT citas_pkey PRIMARY KEY (id_cita);


--
-- Name: clientes clientes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.clientes
    ADD CONSTRAINT clientes_pkey PRIMARY KEY (id_cliente);


--
-- Name: compras compras_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.compras
    ADD CONSTRAINT compras_pkey PRIMARY KEY (id_compra);


--
-- Name: decisionespresupuesto decisionespresupuesto_id_presupuesto_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.decisionespresupuesto
    ADD CONSTRAINT decisionespresupuesto_id_presupuesto_key UNIQUE (id_presupuesto);


--
-- Name: decisionespresupuesto decisionespresupuesto_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.decisionespresupuesto
    ADD CONSTRAINT decisionespresupuesto_pkey PRIMARY KEY (id_decision);


--
-- Name: detallecompra detallecompra_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.detallecompra
    ADD CONSTRAINT detallecompra_pkey PRIMARY KEY (id_detalle_compra);


--
-- Name: detalleorden detalleorden_id_ejecucion_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.detalleorden
    ADD CONSTRAINT detalleorden_id_ejecucion_key UNIQUE (id_ejecucion);


--
-- Name: detalleorden detalleorden_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.detalleorden
    ADD CONSTRAINT detalleorden_pkey PRIMARY KEY (id_detalle);


--
-- Name: diagnosticos diagnosticos_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.diagnosticos
    ADD CONSTRAINT diagnosticos_pkey PRIMARY KEY (id_diagnostico);


--
-- Name: django_admin_log django_admin_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.django_admin_log
    ADD CONSTRAINT django_admin_log_pkey PRIMARY KEY (id);


--
-- Name: django_content_type django_content_type_app_label_model_76bd3d3b_uniq; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.django_content_type
    ADD CONSTRAINT django_content_type_app_label_model_76bd3d3b_uniq UNIQUE (app_label, model);


--
-- Name: django_content_type django_content_type_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.django_content_type
    ADD CONSTRAINT django_content_type_pkey PRIMARY KEY (id);


--
-- Name: django_migrations django_migrations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.django_migrations
    ADD CONSTRAINT django_migrations_pkey PRIMARY KEY (id);


--
-- Name: django_session django_session_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.django_session
    ADD CONSTRAINT django_session_pkey PRIMARY KEY (session_key);


--
-- Name: ejecucionesorden ejecucionesorden_clave_operacion_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ejecucionesorden
    ADD CONSTRAINT ejecucionesorden_clave_operacion_key UNIQUE (clave_operacion);


--
-- Name: ejecucionesorden ejecucionesorden_id_ejecucion_id_orden_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ejecucionesorden
    ADD CONSTRAINT ejecucionesorden_id_ejecucion_id_orden_key UNIQUE (id_ejecucion, id_orden);


--
-- Name: ejecucionesorden ejecucionesorden_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ejecucionesorden
    ADD CONSTRAINT ejecucionesorden_pkey PRIMARY KEY (id_ejecucion);


--
-- Name: eventospresupuesto eventospresupuesto_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.eventospresupuesto
    ADD CONSTRAINT eventospresupuesto_pkey PRIMARY KEY (id_evento);


--
-- Name: fotosrecepcion fotosrecepcion_clave_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fotosrecepcion
    ADD CONSTRAINT fotosrecepcion_clave_key UNIQUE (clave);


--
-- Name: fotosrecepcion fotosrecepcion_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fotosrecepcion
    ADD CONSTRAINT fotosrecepcion_pkey PRIMARY KEY (id_foto);


--
-- Name: mecanicos mecanicos_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mecanicos
    ADD CONSTRAINT mecanicos_pkey PRIMARY KEY (id_mecanico);


--
-- Name: movimientosinventarioajuste movimientosinventarioajuste_id_ajuste_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.movimientosinventarioajuste
    ADD CONSTRAINT movimientosinventarioajuste_id_ajuste_key UNIQUE (id_ajuste);


--
-- Name: movimientosinventarioajuste movimientosinventarioajuste_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.movimientosinventarioajuste
    ADD CONSTRAINT movimientosinventarioajuste_pkey PRIMARY KEY (id_movimiento);


--
-- Name: movimientosvehiculo movimientosvehiculo_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.movimientosvehiculo
    ADD CONSTRAINT movimientosvehiculo_pkey PRIMARY KEY (id_movimiento);


--
-- Name: operacionescobro operacionescobro_clave_operacion_id_orden_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operacionescobro
    ADD CONSTRAINT operacionescobro_clave_operacion_id_orden_key UNIQUE (clave_operacion, id_orden);


--
-- Name: operacionescobro operacionescobro_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operacionescobro
    ADD CONSTRAINT operacionescobro_pkey PRIMARY KEY (clave_operacion);


--
-- Name: operacionesorden operacionesorden_id_orden_tipo_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operacionesorden
    ADD CONSTRAINT operacionesorden_id_orden_tipo_key UNIQUE (id_orden, tipo);


--
-- Name: operacionesorden operacionesorden_id_salida_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operacionesorden
    ADD CONSTRAINT operacionesorden_id_salida_key UNIQUE (id_salida);


--
-- Name: operacionesorden operacionesorden_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operacionesorden
    ADD CONSTRAINT operacionesorden_pkey PRIMARY KEY (clave_operacion);


--
-- Name: ordenestrabajo orden_vehiculo_pair; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ordenestrabajo
    ADD CONSTRAINT orden_vehiculo_pair UNIQUE (id_orden, id_vehiculo);


--
-- Name: ordenestrabajo ordenestrabajo_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ordenestrabajo
    ADD CONSTRAINT ordenestrabajo_pkey PRIMARY KEY (id_orden);


--
-- Name: pagos pagos_id_orden_unique; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pagos
    ADD CONSTRAINT pagos_id_orden_unique UNIQUE (id_pago, id_orden);


--
-- Name: pagos pagos_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pagos
    ADD CONSTRAINT pagos_pkey PRIMARY KEY (id_pago);


--
-- Name: partidaspresupuesto partidaspresupuesto_id_presupuesto_id_refaccion_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.partidaspresupuesto
    ADD CONSTRAINT partidaspresupuesto_id_presupuesto_id_refaccion_key UNIQUE (id_presupuesto, id_refaccion);


--
-- Name: partidaspresupuesto partidaspresupuesto_id_presupuesto_id_servicio_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.partidaspresupuesto
    ADD CONSTRAINT partidaspresupuesto_id_presupuesto_id_servicio_key UNIQUE (id_presupuesto, id_servicio);


--
-- Name: partidaspresupuesto partidaspresupuesto_id_presupuesto_posicion_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.partidaspresupuesto
    ADD CONSTRAINT partidaspresupuesto_id_presupuesto_posicion_key UNIQUE (id_presupuesto, posicion);


--
-- Name: partidaspresupuesto partidaspresupuesto_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.partidaspresupuesto
    ADD CONSTRAINT partidaspresupuesto_pkey PRIMARY KEY (id_partida);


--
-- Name: presupuestos presupuestos_id_orden_version_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.presupuestos
    ADD CONSTRAINT presupuestos_id_orden_version_key UNIQUE (id_orden, version);


--
-- Name: presupuestos presupuestos_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.presupuestos
    ADD CONSTRAINT presupuestos_pkey PRIMARY KEY (id_presupuesto);


--
-- Name: proveedores proveedores_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.proveedores
    ADD CONSTRAINT proveedores_pkey PRIMARY KEY (id_proveedor);


--
-- Name: proveedores proveedores_rfc_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.proveedores
    ADD CONSTRAINT proveedores_rfc_key UNIQUE (rfc);


--
-- Name: recepciones recepciones_folio_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recepciones
    ADD CONSTRAINT recepciones_folio_key UNIQUE (folio);


--
-- Name: recepciones recepciones_id_orden_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recepciones
    ADD CONSTRAINT recepciones_id_orden_key UNIQUE (id_orden);


--
-- Name: recepciones recepciones_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recepciones
    ADD CONSTRAINT recepciones_pkey PRIMARY KEY (id_recepcion);


--
-- Name: reembolsos reembolsos_clave_operacion_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reembolsos
    ADD CONSTRAINT reembolsos_clave_operacion_key UNIQUE (clave_operacion);


--
-- Name: reembolsos reembolsos_id_reembolso_id_orden_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reembolsos
    ADD CONSTRAINT reembolsos_id_reembolso_id_orden_key UNIQUE (id_reembolso, id_orden);


--
-- Name: reembolsos reembolsos_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reembolsos
    ADD CONSTRAINT reembolsos_pkey PRIMARY KEY (id_reembolso);


--
-- Name: refacciones refacciones_codigo_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.refacciones
    ADD CONSTRAINT refacciones_codigo_key UNIQUE (codigo);


--
-- Name: refacciones refacciones_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.refacciones
    ADD CONSTRAINT refacciones_pkey PRIMARY KEY (id_refaccion);


--
-- Name: refaccionesorden refaccionesorden_id_ejecucion_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.refaccionesorden
    ADD CONSTRAINT refaccionesorden_id_ejecucion_key UNIQUE (id_ejecucion);


--
-- Name: refaccionesorden refaccionesorden_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.refaccionesorden
    ADD CONSTRAINT refaccionesorden_pkey PRIMARY KEY (id_refaccion_orden);


--
-- Name: registroscobro registroscobro_clave_operacion_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.registroscobro
    ADD CONSTRAINT registroscobro_clave_operacion_key UNIQUE (clave_operacion);


--
-- Name: registroscobro registroscobro_id_pago_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.registroscobro
    ADD CONSTRAINT registroscobro_id_pago_key UNIQUE (id_pago);


--
-- Name: registroscobro registroscobro_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.registroscobro
    ADD CONSTRAINT registroscobro_pkey PRIMARY KEY (id_registro);


--
-- Name: servicios servicios_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.servicios
    ADD CONSTRAINT servicios_pkey PRIMARY KEY (id_servicio);


--
-- Name: ubicacionesvehiculo ubicacionesvehiculo_id_orden_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ubicacionesvehiculo
    ADD CONSTRAINT ubicacionesvehiculo_id_orden_key UNIQUE (id_orden);


--
-- Name: ubicacionesvehiculo ubicacionesvehiculo_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ubicacionesvehiculo
    ADD CONSTRAINT ubicacionesvehiculo_pkey PRIMARY KEY (id_vehiculo);


--
-- Name: detallecompra uq_detallecompra; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.detallecompra
    ADD CONSTRAINT uq_detallecompra UNIQUE (id_compra, id_refaccion);


--
-- Name: validacionescompatibilidad validacionescompatibilidad_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.validacionescompatibilidad
    ADD CONSTRAINT validacionescompatibilidad_pkey PRIMARY KEY (id_validacion);


--
-- Name: vehiculos vehiculos_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vehiculos
    ADD CONSTRAINT vehiculos_pkey PRIMARY KEY (id_vehiculo);


--
-- Name: vehiculos vehiculos_placas_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vehiculos
    ADD CONSTRAINT vehiculos_placas_key UNIQUE (placas);


--
-- Name: ajustes_cargo_orden_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ajustes_cargo_orden_idx ON public.ajustescargo USING btree (id_orden);


--
-- Name: ajustes_cargo_refaccion_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ajustes_cargo_refaccion_idx ON public.ajustescargo USING btree (id_cargo_refaccion);


--
-- Name: ajustes_cargo_servicio_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ajustes_cargo_servicio_idx ON public.ajustescargo USING btree (id_cargo_servicio);


--
-- Name: ajustes_ejecucion_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ajustes_ejecucion_idx ON public.ajustesejecucion USING btree (id_ejecucion, id_ajuste);


--
-- Name: ajustes_orden_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ajustes_orden_idx ON public.ajustesejecucion USING btree (id_orden);


--
-- Name: ajustes_usuario_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ajustes_usuario_idx ON public.ajustesejecucion USING btree (usuario);


--
-- Name: anulaciones_pago_orden_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX anulaciones_pago_orden_idx ON public.anulacionespago USING btree (id_orden);


--
-- Name: aplicaciones_no_duplicadas; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX aplicaciones_no_duplicadas ON public.aplicacionesrefaccion USING btree (id_refaccion, public.normalizar_compatibilidad((marca)::text), public.normalizar_compatibilidad((modelo)::text), anio_inicial, anio_final, public.normalizar_compatibilidad((motorizacion)::text));


--
-- Name: aplicaciones_reembolso_pago_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX aplicaciones_reembolso_pago_idx ON public.aplicacionesreembolso USING btree (id_pago);


--
-- Name: aplicaciones_refaccion_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX aplicaciones_refaccion_idx ON public.aplicacionesrefaccion USING btree (id_refaccion);


--
-- Name: areas_nombre_ci_unique; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX areas_nombre_ci_unique ON public.areastaller USING btree (lower((nombre)::text));


--
-- Name: auth_group_name_a6ea08ec_like; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX auth_group_name_a6ea08ec_like ON public.auth_group USING btree (name varchar_pattern_ops);


--
-- Name: auth_group_permissions_group_id_b120cbf9; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX auth_group_permissions_group_id_b120cbf9 ON public.auth_group_permissions USING btree (group_id);


--
-- Name: auth_group_permissions_permission_id_84c5c92e; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX auth_group_permissions_permission_id_84c5c92e ON public.auth_group_permissions USING btree (permission_id);


--
-- Name: auth_permission_content_type_id_2f476e4b; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX auth_permission_content_type_id_2f476e4b ON public.auth_permission USING btree (content_type_id);


--
-- Name: auth_user_groups_group_id_97559544; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX auth_user_groups_group_id_97559544 ON public.auth_user_groups USING btree (group_id);


--
-- Name: auth_user_groups_user_id_6a12ed8b; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX auth_user_groups_user_id_6a12ed8b ON public.auth_user_groups USING btree (user_id);


--
-- Name: auth_user_user_permissions_permission_id_1fbb5f2c; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX auth_user_user_permissions_permission_id_1fbb5f2c ON public.auth_user_user_permissions USING btree (permission_id);


--
-- Name: auth_user_user_permissions_user_id_a95ead1b; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX auth_user_user_permissions_user_id_a95ead1b ON public.auth_user_user_permissions USING btree (user_id);


--
-- Name: auth_user_username_6821ab7c_like; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX auth_user_username_6821ab7c_like ON public.auth_user USING btree (username varchar_pattern_ops);


--
-- Name: decisiones_usuario_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX decisiones_usuario_idx ON public.decisionespresupuesto USING btree (usuario_comunica);


--
-- Name: diagnosticos_orden_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX diagnosticos_orden_idx ON public.diagnosticos USING btree (id_orden);


--
-- Name: diagnosticos_usuario_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX diagnosticos_usuario_idx ON public.diagnosticos USING btree (usuario);


--
-- Name: django_admin_log_content_type_id_c4bce8eb; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX django_admin_log_content_type_id_c4bce8eb ON public.django_admin_log USING btree (content_type_id);


--
-- Name: django_admin_log_user_id_c564eba6; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX django_admin_log_user_id_c564eba6 ON public.django_admin_log USING btree (user_id);


--
-- Name: django_session_expire_date_a5c62663; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX django_session_expire_date_a5c62663 ON public.django_session USING btree (expire_date);


--
-- Name: django_session_session_key_c0390e0f_like; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX django_session_session_key_c0390e0f_like ON public.django_session USING btree (session_key varchar_pattern_ops);


--
-- Name: ejecuciones_orden_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ejecuciones_orden_idx ON public.ejecucionesorden USING btree (id_orden, id_ejecucion);


--
-- Name: ejecuciones_partida_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ejecuciones_partida_idx ON public.ejecucionesorden USING btree (id_partida);


--
-- Name: ejecuciones_usuario_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ejecuciones_usuario_idx ON public.ejecucionesorden USING btree (usuario);


--
-- Name: eventos_presupuesto_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX eventos_presupuesto_idx ON public.eventospresupuesto USING btree (id_presupuesto, id_evento);


--
-- Name: eventos_usuario_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX eventos_usuario_idx ON public.eventospresupuesto USING btree (usuario);


--
-- Name: fotosrecepcion_recepcion_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX fotosrecepcion_recepcion_idx ON public.fotosrecepcion USING btree (id_recepcion);


--
-- Name: movimientos_ajuste_refaccion_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX movimientos_ajuste_refaccion_idx ON public.movimientosinventarioajuste USING btree (id_refaccion);


--
-- Name: movimientos_destino_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX movimientos_destino_idx ON public.movimientosvehiculo USING btree (destino);


--
-- Name: movimientos_orden_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX movimientos_orden_idx ON public.movimientosvehiculo USING btree (id_orden, fecha DESC, id_movimiento DESC);


--
-- Name: movimientos_origen_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX movimientos_origen_idx ON public.movimientosvehiculo USING btree (origen);


--
-- Name: movimientos_usuario_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX movimientos_usuario_idx ON public.movimientosvehiculo USING btree (usuario);


--
-- Name: operaciones_cobro_orden_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX operaciones_cobro_orden_idx ON public.operacionescobro USING btree (id_orden, fecha);


--
-- Name: operaciones_cobro_usuario_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX operaciones_cobro_usuario_idx ON public.operacionescobro USING btree (usuario);


--
-- Name: operaciones_orden_usuario_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX operaciones_orden_usuario_idx ON public.operacionesorden USING btree (usuario);


--
-- Name: orden_un_cierre_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX orden_un_cierre_idx ON public.operacionesorden USING btree (id_orden) WHERE ((tipo)::text = ANY ((ARRAY['terminar'::character varying, 'cancelar'::character varying])::text[]));


--
-- Name: partidas_refaccion_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX partidas_refaccion_idx ON public.partidaspresupuesto USING btree (id_refaccion);


--
-- Name: partidas_servicio_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX partidas_servicio_idx ON public.partidaspresupuesto USING btree (id_servicio);


--
-- Name: presupuestos_creador_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX presupuestos_creador_idx ON public.presupuestos USING btree (creado_por);


--
-- Name: presupuestos_emisor_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX presupuestos_emisor_idx ON public.presupuestos USING btree (emitido_por);


--
-- Name: presupuestos_origen_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX presupuestos_origen_idx ON public.presupuestos USING btree (origen);


--
-- Name: presupuestos_un_borrador; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX presupuestos_un_borrador ON public.presupuestos USING btree (id_orden) WHERE ((estado)::text = 'Borrador'::text);


--
-- Name: presupuestos_un_vigente; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX presupuestos_un_vigente ON public.presupuestos USING btree (id_orden) WHERE ((estado)::text = ANY ((ARRAY['Pendiente de autorización'::character varying, 'Autorizado'::character varying, 'Rechazado'::character varying])::text[]));


--
-- Name: recepciones_ingreso_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX recepciones_ingreso_idx ON public.recepciones USING btree (fecha_ingreso);


--
-- Name: recepciones_usuario_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX recepciones_usuario_idx ON public.recepciones USING btree (usuario_recibe);


--
-- Name: reembolsos_orden_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX reembolsos_orden_idx ON public.reembolsos USING btree (id_orden);


--
-- Name: registros_cobro_orden_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX registros_cobro_orden_idx ON public.registroscobro USING btree (id_orden);


--
-- Name: ubicaciones_area_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ubicaciones_area_idx ON public.ubicacionesvehiculo USING btree (id_area);


--
-- Name: uq_detalleorden_historico; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_detalleorden_historico ON public.detalleorden USING btree (id_orden, id_servicio) WHERE (id_ejecucion IS NULL);


--
-- Name: uq_refaccionesorden_historico; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_refaccionesorden_historico ON public.refaccionesorden USING btree (id_orden, id_refaccion) WHERE (id_ejecucion IS NULL);


--
-- Name: validaciones_detalle_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX validaciones_detalle_idx ON public.validacionescompatibilidad USING btree (id_detalle, id_validacion DESC);


--
-- Name: validaciones_orden_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX validaciones_orden_idx ON public.validacionescompatibilidad USING btree (id_orden);


--
-- Name: validaciones_refaccion_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX validaciones_refaccion_idx ON public.validacionescompatibilidad USING btree (id_refaccion);


--
-- Name: validaciones_usuario_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX validaciones_usuario_idx ON public.validacionescompatibilidad USING btree (usuario);


--
-- Name: areastaller area_validar_ocupacion; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER area_validar_ocupacion BEFORE DELETE OR UPDATE ON public.areastaller FOR EACH ROW EXECUTE FUNCTION public.validar_area_ocupada();


--
-- Name: ordenestrabajo orden_conservar_vehiculo; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER orden_conservar_vehiculo BEFORE UPDATE OF id_vehiculo ON public.ordenestrabajo FOR EACH ROW EXECUTE FUNCTION public.conservar_vehiculo_historial();


--
-- Name: ordenestrabajo orden_no_cancelar_ejecutada; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER orden_no_cancelar_ejecutada BEFORE UPDATE OF estado ON public.ordenestrabajo FOR EACH ROW EXECUTE FUNCTION public.impedir_cancelar_con_ejecuciones();


--
-- Name: ubicacionesvehiculo ubicacion_validar_cupo; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER ubicacion_validar_cupo BEFORE INSERT OR UPDATE ON public.ubicacionesvehiculo FOR EACH ROW EXECUTE FUNCTION public.validar_cupo_ubicacion();


--
-- Name: ajustescargo ajustescargo_id_ajuste_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ajustescargo
    ADD CONSTRAINT ajustescargo_id_ajuste_fkey FOREIGN KEY (id_ajuste) REFERENCES public.ajustesejecucion(id_ajuste);


--
-- Name: ajustescargo ajustescargo_id_ajuste_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ajustescargo
    ADD CONSTRAINT ajustescargo_id_ajuste_id_orden_fkey FOREIGN KEY (id_ajuste, id_orden) REFERENCES public.ajustesejecucion(id_ajuste, id_orden);


--
-- Name: ajustescargo ajustescargo_id_cargo_refaccion_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ajustescargo
    ADD CONSTRAINT ajustescargo_id_cargo_refaccion_fkey FOREIGN KEY (id_cargo_refaccion) REFERENCES public.refaccionesorden(id_refaccion_orden);


--
-- Name: ajustescargo ajustescargo_id_cargo_servicio_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ajustescargo
    ADD CONSTRAINT ajustescargo_id_cargo_servicio_fkey FOREIGN KEY (id_cargo_servicio) REFERENCES public.detalleorden(id_detalle);


--
-- Name: ajustescargo ajustescargo_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ajustescargo
    ADD CONSTRAINT ajustescargo_id_orden_fkey FOREIGN KEY (id_orden) REFERENCES public.ordenestrabajo(id_orden);


--
-- Name: ajustesejecucion ajustesejecucion_id_ejecucion_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ajustesejecucion
    ADD CONSTRAINT ajustesejecucion_id_ejecucion_fkey FOREIGN KEY (id_ejecucion) REFERENCES public.ejecucionesorden(id_ejecucion);


--
-- Name: ajustesejecucion ajustesejecucion_id_ejecucion_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ajustesejecucion
    ADD CONSTRAINT ajustesejecucion_id_ejecucion_id_orden_fkey FOREIGN KEY (id_ejecucion, id_orden) REFERENCES public.ejecucionesorden(id_ejecucion, id_orden);


--
-- Name: ajustesejecucion ajustesejecucion_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ajustesejecucion
    ADD CONSTRAINT ajustesejecucion_id_orden_fkey FOREIGN KEY (id_orden) REFERENCES public.ordenestrabajo(id_orden);


--
-- Name: ajustesejecucion ajustesejecucion_usuario_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ajustesejecucion
    ADD CONSTRAINT ajustesejecucion_usuario_fkey FOREIGN KEY (usuario) REFERENCES public.auth_user(id);


--
-- Name: anulacionespago anulacionespago_clave_operacion_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anulacionespago
    ADD CONSTRAINT anulacionespago_clave_operacion_fkey FOREIGN KEY (clave_operacion) REFERENCES public.operacionescobro(clave_operacion);


--
-- Name: anulacionespago anulacionespago_clave_operacion_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anulacionespago
    ADD CONSTRAINT anulacionespago_clave_operacion_id_orden_fkey FOREIGN KEY (clave_operacion, id_orden) REFERENCES public.operacionescobro(clave_operacion, id_orden);


--
-- Name: anulacionespago anulacionespago_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anulacionespago
    ADD CONSTRAINT anulacionespago_id_orden_fkey FOREIGN KEY (id_orden) REFERENCES public.ordenestrabajo(id_orden);


--
-- Name: anulacionespago anulacionespago_id_pago_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anulacionespago
    ADD CONSTRAINT anulacionespago_id_pago_fkey FOREIGN KEY (id_pago) REFERENCES public.pagos(id_pago);


--
-- Name: anulacionespago anulacionespago_id_pago_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anulacionespago
    ADD CONSTRAINT anulacionespago_id_pago_id_orden_fkey FOREIGN KEY (id_pago, id_orden) REFERENCES public.pagos(id_pago, id_orden);


--
-- Name: aplicacionesreembolso aplicacionesreembolso_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.aplicacionesreembolso
    ADD CONSTRAINT aplicacionesreembolso_id_orden_fkey FOREIGN KEY (id_orden) REFERENCES public.ordenestrabajo(id_orden);


--
-- Name: aplicacionesreembolso aplicacionesreembolso_id_pago_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.aplicacionesreembolso
    ADD CONSTRAINT aplicacionesreembolso_id_pago_fkey FOREIGN KEY (id_pago) REFERENCES public.pagos(id_pago);


--
-- Name: aplicacionesreembolso aplicacionesreembolso_id_pago_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.aplicacionesreembolso
    ADD CONSTRAINT aplicacionesreembolso_id_pago_id_orden_fkey FOREIGN KEY (id_pago, id_orden) REFERENCES public.pagos(id_pago, id_orden);


--
-- Name: aplicacionesreembolso aplicacionesreembolso_id_reembolso_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.aplicacionesreembolso
    ADD CONSTRAINT aplicacionesreembolso_id_reembolso_fkey FOREIGN KEY (id_reembolso) REFERENCES public.reembolsos(id_reembolso);


--
-- Name: aplicacionesreembolso aplicacionesreembolso_id_reembolso_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.aplicacionesreembolso
    ADD CONSTRAINT aplicacionesreembolso_id_reembolso_id_orden_fkey FOREIGN KEY (id_reembolso, id_orden) REFERENCES public.reembolsos(id_reembolso, id_orden);


--
-- Name: aplicacionesrefaccion aplicacionesrefaccion_id_refaccion_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.aplicacionesrefaccion
    ADD CONSTRAINT aplicacionesrefaccion_id_refaccion_fkey FOREIGN KEY (id_refaccion) REFERENCES public.refacciones(id_refaccion) ON DELETE CASCADE;


--
-- Name: auth_group_permissions auth_group_permissio_permission_id_84c5c92e_fk_auth_perm; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_group_permissions
    ADD CONSTRAINT auth_group_permissio_permission_id_84c5c92e_fk_auth_perm FOREIGN KEY (permission_id) REFERENCES public.auth_permission(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: auth_group_permissions auth_group_permissions_group_id_b120cbf9_fk_auth_group_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_group_permissions
    ADD CONSTRAINT auth_group_permissions_group_id_b120cbf9_fk_auth_group_id FOREIGN KEY (group_id) REFERENCES public.auth_group(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: auth_permission auth_permission_content_type_id_2f476e4b_fk_django_co; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_permission
    ADD CONSTRAINT auth_permission_content_type_id_2f476e4b_fk_django_co FOREIGN KEY (content_type_id) REFERENCES public.django_content_type(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: auth_user_groups auth_user_groups_group_id_97559544_fk_auth_group_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_user_groups
    ADD CONSTRAINT auth_user_groups_group_id_97559544_fk_auth_group_id FOREIGN KEY (group_id) REFERENCES public.auth_group(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: auth_user_groups auth_user_groups_user_id_6a12ed8b_fk_auth_user_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_user_groups
    ADD CONSTRAINT auth_user_groups_user_id_6a12ed8b_fk_auth_user_id FOREIGN KEY (user_id) REFERENCES public.auth_user(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: auth_user_user_permissions auth_user_user_permi_permission_id_1fbb5f2c_fk_auth_perm; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_user_user_permissions
    ADD CONSTRAINT auth_user_user_permi_permission_id_1fbb5f2c_fk_auth_perm FOREIGN KEY (permission_id) REFERENCES public.auth_permission(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: auth_user_user_permissions auth_user_user_permissions_user_id_a95ead1b_fk_auth_user_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_user_user_permissions
    ADD CONSTRAINT auth_user_user_permissions_user_id_a95ead1b_fk_auth_user_id FOREIGN KEY (user_id) REFERENCES public.auth_user(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: citas citas_id_vehiculo_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.citas
    ADD CONSTRAINT citas_id_vehiculo_fkey FOREIGN KEY (id_vehiculo) REFERENCES public.vehiculos(id_vehiculo);


--
-- Name: compras compras_id_proveedor_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.compras
    ADD CONSTRAINT compras_id_proveedor_fkey FOREIGN KEY (id_proveedor) REFERENCES public.proveedores(id_proveedor);


--
-- Name: decisionespresupuesto decisionespresupuesto_id_presupuesto_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.decisionespresupuesto
    ADD CONSTRAINT decisionespresupuesto_id_presupuesto_fkey FOREIGN KEY (id_presupuesto) REFERENCES public.presupuestos(id_presupuesto);


--
-- Name: decisionespresupuesto decisionespresupuesto_usuario_comunica_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.decisionespresupuesto
    ADD CONSTRAINT decisionespresupuesto_usuario_comunica_fkey FOREIGN KEY (usuario_comunica) REFERENCES public.auth_user(id);


--
-- Name: detalleorden detalle_ejecucion_orden_fk; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.detalleorden
    ADD CONSTRAINT detalle_ejecucion_orden_fk FOREIGN KEY (id_ejecucion, id_orden) REFERENCES public.ejecucionesorden(id_ejecucion, id_orden);


--
-- Name: detallecompra detallecompra_id_compra_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.detallecompra
    ADD CONSTRAINT detallecompra_id_compra_fkey FOREIGN KEY (id_compra) REFERENCES public.compras(id_compra);


--
-- Name: detallecompra detallecompra_id_refaccion_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.detallecompra
    ADD CONSTRAINT detallecompra_id_refaccion_fkey FOREIGN KEY (id_refaccion) REFERENCES public.refacciones(id_refaccion);


--
-- Name: detalleorden detalleorden_id_ejecucion_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.detalleorden
    ADD CONSTRAINT detalleorden_id_ejecucion_fkey FOREIGN KEY (id_ejecucion) REFERENCES public.ejecucionesorden(id_ejecucion);


--
-- Name: detalleorden detalleorden_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.detalleorden
    ADD CONSTRAINT detalleorden_id_orden_fkey FOREIGN KEY (id_orden) REFERENCES public.ordenestrabajo(id_orden);


--
-- Name: detalleorden detalleorden_id_servicio_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.detalleorden
    ADD CONSTRAINT detalleorden_id_servicio_fkey FOREIGN KEY (id_servicio) REFERENCES public.servicios(id_servicio);


--
-- Name: diagnosticos diagnosticos_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.diagnosticos
    ADD CONSTRAINT diagnosticos_id_orden_fkey FOREIGN KEY (id_orden) REFERENCES public.ordenestrabajo(id_orden);


--
-- Name: diagnosticos diagnosticos_usuario_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.diagnosticos
    ADD CONSTRAINT diagnosticos_usuario_fkey FOREIGN KEY (usuario) REFERENCES public.auth_user(id);


--
-- Name: django_admin_log django_admin_log_content_type_id_c4bce8eb_fk_django_co; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.django_admin_log
    ADD CONSTRAINT django_admin_log_content_type_id_c4bce8eb_fk_django_co FOREIGN KEY (content_type_id) REFERENCES public.django_content_type(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: django_admin_log django_admin_log_user_id_c564eba6_fk_auth_user_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.django_admin_log
    ADD CONSTRAINT django_admin_log_user_id_c564eba6_fk_auth_user_id FOREIGN KEY (user_id) REFERENCES public.auth_user(id) DEFERRABLE INITIALLY DEFERRED;


--
-- Name: ejecucionesorden ejecucionesorden_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ejecucionesorden
    ADD CONSTRAINT ejecucionesorden_id_orden_fkey FOREIGN KEY (id_orden) REFERENCES public.ordenestrabajo(id_orden);


--
-- Name: ejecucionesorden ejecucionesorden_id_partida_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ejecucionesorden
    ADD CONSTRAINT ejecucionesorden_id_partida_fkey FOREIGN KEY (id_partida) REFERENCES public.partidaspresupuesto(id_partida);


--
-- Name: ejecucionesorden ejecucionesorden_usuario_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ejecucionesorden
    ADD CONSTRAINT ejecucionesorden_usuario_fkey FOREIGN KEY (usuario) REFERENCES public.auth_user(id);


--
-- Name: eventospresupuesto eventospresupuesto_id_presupuesto_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.eventospresupuesto
    ADD CONSTRAINT eventospresupuesto_id_presupuesto_fkey FOREIGN KEY (id_presupuesto) REFERENCES public.presupuestos(id_presupuesto);


--
-- Name: eventospresupuesto eventospresupuesto_usuario_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.eventospresupuesto
    ADD CONSTRAINT eventospresupuesto_usuario_fkey FOREIGN KEY (usuario) REFERENCES public.auth_user(id);


--
-- Name: fotosrecepcion fotosrecepcion_id_recepcion_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fotosrecepcion
    ADD CONSTRAINT fotosrecepcion_id_recepcion_fkey FOREIGN KEY (id_recepcion) REFERENCES public.recepciones(id_recepcion);


--
-- Name: movimientosinventarioajuste movimientosinventarioajuste_id_ajuste_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.movimientosinventarioajuste
    ADD CONSTRAINT movimientosinventarioajuste_id_ajuste_fkey FOREIGN KEY (id_ajuste) REFERENCES public.ajustesejecucion(id_ajuste);


--
-- Name: movimientosinventarioajuste movimientosinventarioajuste_id_refaccion_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.movimientosinventarioajuste
    ADD CONSTRAINT movimientosinventarioajuste_id_refaccion_fkey FOREIGN KEY (id_refaccion) REFERENCES public.refacciones(id_refaccion);


--
-- Name: movimientosvehiculo movimientosvehiculo_destino_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.movimientosvehiculo
    ADD CONSTRAINT movimientosvehiculo_destino_fkey FOREIGN KEY (destino) REFERENCES public.areastaller(id_area);


--
-- Name: movimientosvehiculo movimientosvehiculo_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.movimientosvehiculo
    ADD CONSTRAINT movimientosvehiculo_id_orden_fkey FOREIGN KEY (id_orden) REFERENCES public.ordenestrabajo(id_orden);


--
-- Name: movimientosvehiculo movimientosvehiculo_origen_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.movimientosvehiculo
    ADD CONSTRAINT movimientosvehiculo_origen_fkey FOREIGN KEY (origen) REFERENCES public.areastaller(id_area);


--
-- Name: movimientosvehiculo movimientosvehiculo_usuario_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.movimientosvehiculo
    ADD CONSTRAINT movimientosvehiculo_usuario_fkey FOREIGN KEY (usuario) REFERENCES public.auth_user(id);


--
-- Name: operacionescobro operacionescobro_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operacionescobro
    ADD CONSTRAINT operacionescobro_id_orden_fkey FOREIGN KEY (id_orden) REFERENCES public.ordenestrabajo(id_orden);


--
-- Name: operacionescobro operacionescobro_usuario_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operacionescobro
    ADD CONSTRAINT operacionescobro_usuario_fkey FOREIGN KEY (usuario) REFERENCES public.auth_user(id);


--
-- Name: operacionesorden operacionesorden_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operacionesorden
    ADD CONSTRAINT operacionesorden_id_orden_fkey FOREIGN KEY (id_orden) REFERENCES public.ordenestrabajo(id_orden);


--
-- Name: operacionesorden operacionesorden_id_salida_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operacionesorden
    ADD CONSTRAINT operacionesorden_id_salida_fkey FOREIGN KEY (id_salida) REFERENCES public.movimientosvehiculo(id_movimiento);


--
-- Name: operacionesorden operacionesorden_usuario_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operacionesorden
    ADD CONSTRAINT operacionesorden_usuario_fkey FOREIGN KEY (usuario) REFERENCES public.auth_user(id);


--
-- Name: ordenestrabajo ordenestrabajo_id_mecanico_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ordenestrabajo
    ADD CONSTRAINT ordenestrabajo_id_mecanico_fkey FOREIGN KEY (id_mecanico) REFERENCES public.mecanicos(id_mecanico);


--
-- Name: ordenestrabajo ordenestrabajo_id_vehiculo_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ordenestrabajo
    ADD CONSTRAINT ordenestrabajo_id_vehiculo_fkey FOREIGN KEY (id_vehiculo) REFERENCES public.vehiculos(id_vehiculo);


--
-- Name: pagos pagos_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pagos
    ADD CONSTRAINT pagos_id_orden_fkey FOREIGN KEY (id_orden) REFERENCES public.ordenestrabajo(id_orden);


--
-- Name: partidaspresupuesto partidaspresupuesto_id_presupuesto_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.partidaspresupuesto
    ADD CONSTRAINT partidaspresupuesto_id_presupuesto_fkey FOREIGN KEY (id_presupuesto) REFERENCES public.presupuestos(id_presupuesto);


--
-- Name: partidaspresupuesto partidaspresupuesto_id_refaccion_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.partidaspresupuesto
    ADD CONSTRAINT partidaspresupuesto_id_refaccion_fkey FOREIGN KEY (id_refaccion) REFERENCES public.refacciones(id_refaccion);


--
-- Name: partidaspresupuesto partidaspresupuesto_id_servicio_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.partidaspresupuesto
    ADD CONSTRAINT partidaspresupuesto_id_servicio_fkey FOREIGN KEY (id_servicio) REFERENCES public.servicios(id_servicio);


--
-- Name: presupuestos presupuestos_creado_por_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.presupuestos
    ADD CONSTRAINT presupuestos_creado_por_fkey FOREIGN KEY (creado_por) REFERENCES public.auth_user(id);


--
-- Name: presupuestos presupuestos_emitido_por_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.presupuestos
    ADD CONSTRAINT presupuestos_emitido_por_fkey FOREIGN KEY (emitido_por) REFERENCES public.auth_user(id);


--
-- Name: presupuestos presupuestos_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.presupuestos
    ADD CONSTRAINT presupuestos_id_orden_fkey FOREIGN KEY (id_orden) REFERENCES public.ordenestrabajo(id_orden);


--
-- Name: presupuestos presupuestos_origen_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.presupuestos
    ADD CONSTRAINT presupuestos_origen_fkey FOREIGN KEY (origen) REFERENCES public.presupuestos(id_presupuesto);


--
-- Name: recepciones recepciones_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recepciones
    ADD CONSTRAINT recepciones_id_orden_fkey FOREIGN KEY (id_orden) REFERENCES public.ordenestrabajo(id_orden);


--
-- Name: recepciones recepciones_usuario_recibe_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.recepciones
    ADD CONSTRAINT recepciones_usuario_recibe_fkey FOREIGN KEY (usuario_recibe) REFERENCES public.auth_user(id);


--
-- Name: reembolsos reembolsos_clave_operacion_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reembolsos
    ADD CONSTRAINT reembolsos_clave_operacion_fkey FOREIGN KEY (clave_operacion) REFERENCES public.operacionescobro(clave_operacion);


--
-- Name: reembolsos reembolsos_clave_operacion_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reembolsos
    ADD CONSTRAINT reembolsos_clave_operacion_id_orden_fkey FOREIGN KEY (clave_operacion, id_orden) REFERENCES public.operacionescobro(clave_operacion, id_orden);


--
-- Name: reembolsos reembolsos_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reembolsos
    ADD CONSTRAINT reembolsos_id_orden_fkey FOREIGN KEY (id_orden) REFERENCES public.ordenestrabajo(id_orden);


--
-- Name: refaccionesorden refaccion_ejecucion_orden_fk; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.refaccionesorden
    ADD CONSTRAINT refaccion_ejecucion_orden_fk FOREIGN KEY (id_ejecucion, id_orden) REFERENCES public.ejecucionesorden(id_ejecucion, id_orden);


--
-- Name: refacciones refacciones_id_categoria_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.refacciones
    ADD CONSTRAINT refacciones_id_categoria_fkey FOREIGN KEY (id_categoria) REFERENCES public.categoriasrefacciones(id_categoria);


--
-- Name: refaccionesorden refaccionesorden_id_ejecucion_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.refaccionesorden
    ADD CONSTRAINT refaccionesorden_id_ejecucion_fkey FOREIGN KEY (id_ejecucion) REFERENCES public.ejecucionesorden(id_ejecucion);


--
-- Name: refaccionesorden refaccionesorden_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.refaccionesorden
    ADD CONSTRAINT refaccionesorden_id_orden_fkey FOREIGN KEY (id_orden) REFERENCES public.ordenestrabajo(id_orden);


--
-- Name: refaccionesorden refaccionesorden_id_refaccion_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.refaccionesorden
    ADD CONSTRAINT refaccionesorden_id_refaccion_fkey FOREIGN KEY (id_refaccion) REFERENCES public.refacciones(id_refaccion);


--
-- Name: registroscobro registroscobro_clave_operacion_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.registroscobro
    ADD CONSTRAINT registroscobro_clave_operacion_fkey FOREIGN KEY (clave_operacion) REFERENCES public.operacionescobro(clave_operacion);


--
-- Name: registroscobro registroscobro_clave_operacion_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.registroscobro
    ADD CONSTRAINT registroscobro_clave_operacion_id_orden_fkey FOREIGN KEY (clave_operacion, id_orden) REFERENCES public.operacionescobro(clave_operacion, id_orden);


--
-- Name: registroscobro registroscobro_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.registroscobro
    ADD CONSTRAINT registroscobro_id_orden_fkey FOREIGN KEY (id_orden) REFERENCES public.ordenestrabajo(id_orden);


--
-- Name: registroscobro registroscobro_id_pago_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.registroscobro
    ADD CONSTRAINT registroscobro_id_pago_fkey FOREIGN KEY (id_pago) REFERENCES public.pagos(id_pago);


--
-- Name: registroscobro registroscobro_id_pago_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.registroscobro
    ADD CONSTRAINT registroscobro_id_pago_id_orden_fkey FOREIGN KEY (id_pago, id_orden) REFERENCES public.pagos(id_pago, id_orden);


--
-- Name: ubicacionesvehiculo ubicacionesvehiculo_id_area_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ubicacionesvehiculo
    ADD CONSTRAINT ubicacionesvehiculo_id_area_fkey FOREIGN KEY (id_area) REFERENCES public.areastaller(id_area);


--
-- Name: ubicacionesvehiculo ubicacionesvehiculo_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ubicacionesvehiculo
    ADD CONSTRAINT ubicacionesvehiculo_id_orden_fkey FOREIGN KEY (id_orden) REFERENCES public.ordenestrabajo(id_orden);


--
-- Name: ubicacionesvehiculo ubicacionesvehiculo_id_orden_id_vehiculo_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ubicacionesvehiculo
    ADD CONSTRAINT ubicacionesvehiculo_id_orden_id_vehiculo_fkey FOREIGN KEY (id_orden, id_vehiculo) REFERENCES public.ordenestrabajo(id_orden, id_vehiculo);


--
-- Name: ubicacionesvehiculo ubicacionesvehiculo_id_vehiculo_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ubicacionesvehiculo
    ADD CONSTRAINT ubicacionesvehiculo_id_vehiculo_fkey FOREIGN KEY (id_vehiculo) REFERENCES public.vehiculos(id_vehiculo);


--
-- Name: validacionescompatibilidad validacionescompatibilidad_id_detalle_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.validacionescompatibilidad
    ADD CONSTRAINT validacionescompatibilidad_id_detalle_fkey FOREIGN KEY (id_detalle) REFERENCES public.refaccionesorden(id_refaccion_orden) ON DELETE SET NULL;


--
-- Name: validacionescompatibilidad validacionescompatibilidad_id_orden_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.validacionescompatibilidad
    ADD CONSTRAINT validacionescompatibilidad_id_orden_fkey FOREIGN KEY (id_orden) REFERENCES public.ordenestrabajo(id_orden);


--
-- Name: validacionescompatibilidad validacionescompatibilidad_id_refaccion_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.validacionescompatibilidad
    ADD CONSTRAINT validacionescompatibilidad_id_refaccion_fkey FOREIGN KEY (id_refaccion) REFERENCES public.refacciones(id_refaccion);


--
-- Name: validacionescompatibilidad validacionescompatibilidad_usuario_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.validacionescompatibilidad
    ADD CONSTRAINT validacionescompatibilidad_usuario_fkey FOREIGN KEY (usuario) REFERENCES public.auth_user(id);


--
-- Name: vehiculos vehiculos_id_cliente_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vehiculos
    ADD CONSTRAINT vehiculos_id_cliente_fkey FOREIGN KEY (id_cliente) REFERENCES public.clientes(id_cliente);


--
-- PostgreSQL database dump complete
--

CREATE TABLE public.operacionesarchivosrecepcion (
    operacion uuid PRIMARY KEY,
    entorno uuid NOT NULL,
    bloqueo integer NOT NULL CHECK (bloqueo >= 0),
    claves jsonb NOT NULL CHECK (jsonb_typeof(claves) = 'array' AND jsonb_array_length(claves) BETWEEN 1 AND 10),
    creada timestamp with time zone NOT NULL DEFAULT now()
);

\unrestrict x3fHBoI13QClizITY2a2cfBqAyDt9dUl7MhbRgPoj4okYN1hG29Vn3clpeij894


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

ALTER TABLE public.clientes ADD COLUMN rfc varchar(13);
ALTER TABLE public.clientes ADD CONSTRAINT clientes_rfc_check CHECK (
 rfc IS NULL OR rfc = '' OR (
  rfc = upper(btrim(rfc)) AND rfc !~ '[[:space:]]' AND
  rfc ~ '^[A-ZÑ&]{3,4}[0-9]{2}(0[1-9]|1[0-2])(0[1-9]|[12][0-9]|3[01])[A-Z0-9]{3}$'
 ));
ALTER TABLE public.vehiculos ADD COLUMN numero_serie_motor varchar(100);
