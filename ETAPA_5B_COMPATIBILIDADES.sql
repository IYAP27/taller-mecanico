-- ETAPA 5B — PREPARACIÓN PARA REVISIÓN. NO ejecutado ni consultado Supabase.
-- Falta el catálogo real y evidencia técnica: no es posible justificar nuevas
-- clasificaciones por nombre, categoría o por la mera existencia de un vehículo.
-- POR DEFECTO NO CAMBIA DATOS: conserva 6 universal / 0 especifica /
-- 174 sin_clasificar, si coinciden las precondiciones informadas.
-- No se incluyen aplicaciones ficticias: el backend NO puede identificarlas como
-- «demo no verificada» y una coincidencia se mostraría como compatible.
-- Una motorización vacía significa «cualquier motor» para el backend, NO «desconocido».
-- No ejecutar los bloques de escritura hasta revisar evidencia y completar las
-- matrices. Usar solo el proyecto demo identificado y detener escrituras concurrentes.

-- 1. CONSULTAS DE SOLO LECTURA para obtener información faltante.
-- Se pueden seleccionar y ejecutar separadamente, sin ejecutar el resto del archivo.
-- No incluyen clientes, placas, usuarios, compras, pagos ni credenciales.
SELECT r.id_refaccion,r.codigo,r.nombre,r.id_categoria,c.nombre AS categoria,
       r.clasificacion
FROM public.refacciones r
JOIN public.categoriasrefacciones c ON c.id_categoria=r.id_categoria
ORDER BY r.id_refaccion;

SELECT id_vehiculo,marca,modelo,anio,motorizacion
FROM public.vehiculos ORDER BY id_vehiculo;

SELECT id_aplicacion,id_refaccion,marca,modelo,anio_inicial,anio_final,motorizacion
FROM public.aplicacionesrefaccion ORDER BY id_refaccion,id_aplicacion;

SELECT clasificacion,count(*) AS cantidad
FROM public.refacciones GROUP BY clasificacion ORDER BY clasificacion;

-- La extracción NO acredita compatibilidad. Hace falta una ficha/catálogo del
-- fabricante o proveedor identificable, número de parte/equivalencia contrastado,
-- rango/motor documentados, o declaración explícita del taller para «universal».
-- Si no se consigue esa evidencia, mantener sin_clasificar.

BEGIN;
SET LOCAL lock_timeout = '10s';
SET LOCAL statement_timeout = '60s';
SELECT pg_advisory_xact_lock(74204,1); -- CompatibilidadProtegidaMixin.
LOCK TABLE public.refacciones,public.aplicacionesrefaccion IN SHARE ROW EXCLUSIVE MODE;
LOCK TABLE public.vehiculos IN SHARE MODE;

DO $etapa5b$
DECLARE
    -- MATRICES DE REVISIÓN: intencionalmente VACÍAS. No inventar filas para llenarlas.
    -- Son entradas del script, NO nuevas columnas del modelo ni auditoría persistida.
    -- Cada decisión debe tener:
    -- id_refaccion (ID real), codigo (valor exacto para evitar confundir IDs),
    -- clasificacion (universal/especifica), fuente (documento o declaración),
    -- justificacion, revisado_por (revisor humano), verificada:true,
    -- solo_demostracion:false. Para universal: declarada_por_taller:true.
    decisiones jsonb := '[]'::jsonb;

    -- Cada aplicación revisada debe tener:
    -- id_refaccion, id_vehiculo_referencia, marca, modelo, anio_inicial, anio_final,
    -- motorizacion, aplica_todas_motorizaciones (booleano explícito), fuente,
    -- justificacion, revisado_por, verificada:true, solo_demostracion:false.
    -- Los años y el motor deben venir de la evidencia: NO se infieren del vehículo.
    -- id_vehiculo_referencia sirve solo para comprobar coherencia con los 10
    -- vehículos existentes. Esa coincidencia NO sustituye a la evidencia técnica.
    aplicaciones jsonb := '[]'::jsonb;

    decision jsonb;
    aplicacion jsonb;
    fila record;
    vehiculo record;
    nuevas_universales integer;
    nuevas_especificas integer;
    filas_actualizadas bigint;
    filas_insertadas bigint;
    universales_originales integer[];
    huella_catalogo text;
    huella_universales text;
    huella_vehiculos text;
    huella_actual text;
BEGIN
    IF to_regclass('public.taller_demo_entorno') IS NULL THEN
        RAISE EXCEPTION 'No se identificó la demo; revisar el proyecto antes de escribir.';
    END IF;
    IF (SELECT count(*) FROM public.taller_demo_entorno WHERE singleton=true)<>1 THEN
        RAISE EXCEPTION 'Identidad de demo ausente o inconsistente.';
    END IF;
    IF (SELECT count(*) FROM public.refacciones)<>180 OR
       (SELECT count(*) FROM public.refacciones WHERE clasificacion='universal')<>6 OR
       (SELECT count(*) FROM public.refacciones WHERE clasificacion='sin_clasificar')<>174 OR
       (SELECT count(*) FROM public.refacciones WHERE clasificacion='especifica')<>0 OR
       (SELECT count(*) FROM public.vehiculos)<>10 THEN
        RAISE EXCEPTION 'El catálogo cambió o esta etapa ya se aplicó. Revisar nuevamente; no repetir ni sobrescribir clasificaciones.';
    END IF;
    IF EXISTS(SELECT 1 FROM public.aplicacionesrefaccion a JOIN public.refacciones r ON r.id_refaccion=a.id_refaccion
              WHERE r.clasificacion<>'especifica') THEN
        RAISE EXCEPTION 'Hay aplicaciones en piezas no específicas; revisar sin borrarlas automáticamente.';
    END IF;
    -- En el esquema revisado no existen triggers de usuario en estas tablas.
    IF EXISTS(SELECT 1 FROM pg_catalog.pg_trigger t
        WHERE t.tgrelid IN ('public.refacciones'::regclass,'public.aplicacionesrefaccion'::regclass)
          AND NOT t.tgisinternal AND t.tgenabled<>'D') THEN
        RAISE EXCEPTION 'Hay triggers adicionales: revisar sus efectos antes de cambiar clasificaciones.';
    END IF;
    IF jsonb_typeof(decisiones)<>'array' OR jsonb_typeof(aplicaciones)<>'array' THEN
        RAISE EXCEPTION 'Las matrices de revisión deben ser arreglos JSON.';
    END IF;
    IF EXISTS(SELECT 1 FROM jsonb_array_elements(decisiones) d
        GROUP BY (d->>'id_refaccion')::integer HAVING count(*)>1) THEN
        RAISE EXCEPTION 'Una refacción tiene decisiones repetidas; no se aplicará la matriz.';
    END IF;

    SELECT array_agg(id_refaccion ORDER BY id_refaccion) INTO universales_originales
    FROM public.refacciones WHERE clasificacion='universal';
    SELECT md5(jsonb_agg(to_jsonb(r)-'clasificacion' ORDER BY r.id_refaccion)::text)
    INTO huella_catalogo FROM public.refacciones r;
    SELECT md5(jsonb_agg(to_jsonb(r) ORDER BY r.id_refaccion)::text)
    INTO huella_universales FROM public.refacciones r WHERE r.id_refaccion=ANY(universales_originales);
    SELECT md5(jsonb_agg(to_jsonb(v) ORDER BY v.id_vehiculo)::text)
    INTO huella_vehiculos FROM public.vehiculos v;

    FOR decision IN SELECT value FROM jsonb_array_elements(decisiones) LOOP
        IF jsonb_typeof(decision)<>'object'
           OR decision->'verificada' IS DISTINCT FROM 'true'::jsonb
           OR decision->'solo_demostracion' IS DISTINCT FROM 'false'::jsonb
           OR btrim(coalesce(decision->>'fuente',''))=''
           OR btrim(coalesce(decision->>'justificacion',''))=''
           OR btrim(coalesce(decision->>'revisado_por',''))='' THEN
            RAISE EXCEPTION 'Decisión sin evidencia y revisión explícitas; no admitir datos de demostración como verificados.';
        END IF;
        SELECT id_refaccion,codigo,clasificacion INTO fila
        FROM public.refacciones WHERE id_refaccion=(decision->>'id_refaccion')::integer;
        IF NOT FOUND OR fila.codigo IS DISTINCT FROM decision->>'codigo' OR fila.clasificacion<>'sin_clasificar' THEN
            RAISE EXCEPTION 'ID/código no corresponde a una pieza pendiente. No se modifica una clasificación previa.';
        END IF;
        IF coalesce(decision->>'clasificacion','') NOT IN ('universal','especifica') THEN
            RAISE EXCEPTION 'Solo las decisiones nuevas justificadas pueden reclasificar; el resto permanece sin_clasificar.';
        END IF;
        IF decision->>'clasificacion'='universal' THEN
            IF decision->'declarada_por_taller' IS DISTINCT FROM 'true'::jsonb OR EXISTS(
                SELECT 1 FROM jsonb_array_elements(aplicaciones) a
                WHERE (a->>'id_refaccion')::integer=fila.id_refaccion) THEN
                RAISE EXCEPTION 'Universal requiere declaración del taller y no admite aplicaciones.';
            END IF;
        ELSIF NOT EXISTS(SELECT 1 FROM jsonb_array_elements(aplicaciones) a
            WHERE (a->>'id_refaccion')::integer=fila.id_refaccion) THEN
            RAISE EXCEPTION 'Esta etapa no crea específicas sin una aplicación revisada; mantener sin_clasificar.';
        END IF;
    END LOOP;

    FOR aplicacion IN SELECT value FROM jsonb_array_elements(aplicaciones) LOOP
        IF jsonb_typeof(aplicacion)<>'object'
           OR aplicacion->'verificada' IS DISTINCT FROM 'true'::jsonb
           OR aplicacion->'solo_demostracion' IS DISTINCT FROM 'false'::jsonb
           OR btrim(coalesce(aplicacion->>'fuente',''))=''
           OR btrim(coalesce(aplicacion->>'justificacion',''))=''
           OR btrim(coalesce(aplicacion->>'revisado_por',''))='' THEN
            RAISE EXCEPTION 'Aplicación sin evidencia real revisada; no insertar ejemplos ficticios en la tabla operativa.';
        END IF;
        IF NOT EXISTS(SELECT 1 FROM jsonb_array_elements(decisiones) d
            WHERE (d->>'id_refaccion')::integer=(aplicacion->>'id_refaccion')::integer
              AND d->>'clasificacion'='especifica') THEN
            RAISE EXCEPTION 'La aplicación no tiene una decisión de clasificación específica en esta matriz.';
        END IF;
        SELECT id_vehiculo,marca,modelo,anio,motorizacion INTO vehiculo
        FROM public.vehiculos WHERE id_vehiculo=(aplicacion->>'id_vehiculo_referencia')::integer;
        IF NOT FOUND THEN RAISE EXCEPTION 'Vehículo de referencia inexistente.'; END IF;
        IF coalesce(length(public.normalizar_compatibilidad(aplicacion->>'marca')),0) NOT BETWEEN 1 AND 50 OR
           coalesce(length(public.normalizar_compatibilidad(aplicacion->>'modelo')),0) NOT BETWEEN 1 AND 50 OR
           NOT (aplicacion ? 'anio_inicial' AND aplicacion ? 'anio_final' AND aplicacion ? 'motorizacion') OR
           coalesce(jsonb_typeof(aplicacion->'anio_inicial'),'')<>'number' OR
           coalesce(jsonb_typeof(aplicacion->'anio_final'),'')<>'number' OR
           coalesce(jsonb_typeof(aplicacion->'motorizacion'),'')<>'string' THEN
            RAISE EXCEPTION 'Marca/modelo/años/motorización incompletos o inválidos.';
        END IF;
        IF (aplicacion->>'anio_inicial')::integer NOT BETWEEN 1900 AND 2100 OR
           (aplicacion->>'anio_final')::integer NOT BETWEEN (aplicacion->>'anio_inicial')::integer AND 2100 OR
           length(public.normalizar_compatibilidad(aplicacion->>'motorizacion'))>100 THEN
            RAISE EXCEPTION 'Rango o longitud fuera de las restricciones del modelo.';
        END IF;
        IF public.normalizar_compatibilidad(aplicacion->>'marca') IS DISTINCT FROM public.normalizar_compatibilidad(vehiculo.marca)
           OR public.normalizar_compatibilidad(aplicacion->>'modelo') IS DISTINCT FROM public.normalizar_compatibilidad(vehiculo.modelo)
           OR vehiculo.anio IS NULL OR vehiculo.anio NOT BETWEEN (aplicacion->>'anio_inicial')::integer AND (aplicacion->>'anio_final')::integer THEN
            RAISE EXCEPTION 'La aplicación documentada no corresponde al vehículo de referencia seleccionado.';
        END IF;
        IF public.normalizar_compatibilidad(aplicacion->>'motorizacion')='' THEN
            IF aplicacion->'aplica_todas_motorizaciones' IS DISTINCT FROM 'true'::jsonb THEN
                RAISE EXCEPTION 'Motor vacío amplía compatibilidad a cualquier motor: requiere evidencia y confirmación expresas.';
            END IF;
        ELSIF aplicacion->'aplica_todas_motorizaciones' IS DISTINCT FROM 'false'::jsonb
           OR btrim(coalesce(vehiculo.motorizacion,''))=''
           OR public.normalizar_compatibilidad(aplicacion->>'motorizacion') IS DISTINCT FROM public.normalizar_compatibilidad(vehiculo.motorizacion) THEN
            RAISE EXCEPTION 'Motor desconocido o no coincidente: mantener compatibilidad por verificar.';
        END IF;
    END LOOP;

    IF EXISTS(SELECT 1 FROM jsonb_array_elements(aplicaciones) a
        GROUP BY (a->>'id_refaccion')::integer,public.normalizar_compatibilidad(a->>'marca'),
                 public.normalizar_compatibilidad(a->>'modelo'),(a->>'anio_inicial')::integer,
                 (a->>'anio_final')::integer,public.normalizar_compatibilidad(a->>'motorizacion')
        HAVING count(*)>1) THEN
        RAISE EXCEPTION 'Aplicaciones duplicadas después de normalizar espacios y mayúsculas.';
    END IF;
    IF EXISTS(SELECT 1 FROM jsonb_array_elements(aplicaciones) a JOIN public.aplicacionesrefaccion p
        ON p.id_refaccion=(a->>'id_refaccion')::integer
        AND public.normalizar_compatibilidad(p.marca)=public.normalizar_compatibilidad(a->>'marca')
        AND public.normalizar_compatibilidad(p.modelo)=public.normalizar_compatibilidad(a->>'modelo')
        AND p.anio_inicial=(a->>'anio_inicial')::integer AND p.anio_final=(a->>'anio_final')::integer
        AND public.normalizar_compatibilidad(p.motorizacion)=public.normalizar_compatibilidad(a->>'motorizacion')) THEN
        RAISE EXCEPTION 'Una aplicación ya existe; revisar la ejecución anterior, sin ignorar el conflicto.';
    END IF;

    -- ÚNICO UPDATE permitido: clasificación de decisiones explícitas revisadas.
    UPDATE public.refacciones r SET clasificacion=d->>'clasificacion'
    FROM jsonb_array_elements(decisiones) d
    WHERE r.id_refaccion=(d->>'id_refaccion')::integer AND r.clasificacion='sin_clasificar';
    GET DIAGNOSTICS filas_actualizadas = ROW_COUNT;
    IF filas_actualizadas<>jsonb_array_length(decisiones) THEN
        RAISE EXCEPTION 'No coincide la cantidad de decisiones aplicadas; rollback.';
    END IF;
    -- Nunca proporcionar id_aplicacion: GENERATED ALWAYS AS IDENTITY.
    INSERT INTO public.aplicacionesrefaccion(id_refaccion,marca,modelo,anio_inicial,anio_final,motorizacion)
    SELECT (a->>'id_refaccion')::integer,public.normalizar_compatibilidad(a->>'marca'),
           public.normalizar_compatibilidad(a->>'modelo'),(a->>'anio_inicial')::integer,
           (a->>'anio_final')::integer,public.normalizar_compatibilidad(a->>'motorizacion')
    FROM jsonb_array_elements(aplicaciones) a;
    GET DIAGNOSTICS filas_insertadas = ROW_COUNT;
    IF filas_insertadas<>jsonb_array_length(aplicaciones) THEN
        RAISE EXCEPTION 'No coincide la cantidad de aplicaciones insertadas; rollback.';
    END IF;
    SELECT count(*) FILTER(WHERE d->>'clasificacion'='universal'),
           count(*) FILTER(WHERE d->>'clasificacion'='especifica')
    INTO nuevas_universales,nuevas_especificas FROM jsonb_array_elements(decisiones) d;
    IF (SELECT count(*) FROM public.refacciones WHERE clasificacion='universal')<>6+nuevas_universales OR
       (SELECT count(*) FROM public.refacciones WHERE clasificacion='especifica')<>nuevas_especificas OR
       (SELECT count(*) FROM public.refacciones WHERE clasificacion='sin_clasificar')<>174-nuevas_universales-nuevas_especificas OR
       EXISTS(SELECT 1 FROM public.aplicacionesrefaccion a JOIN public.refacciones r ON r.id_refaccion=a.id_refaccion WHERE r.clasificacion<>'especifica') THEN
        RAISE EXCEPTION 'Clasificaciones/aplicaciones finales inconsistentes; rollback.';
    END IF;
    SELECT md5(jsonb_agg(to_jsonb(r)-'clasificacion' ORDER BY r.id_refaccion)::text)
    INTO huella_actual FROM public.refacciones r;
    IF huella_actual IS DISTINCT FROM huella_catalogo THEN
        RAISE EXCEPTION 'Cambios inesperados en precios, mínimos o datos del catálogo; rollback.';
    END IF;
    SELECT md5(jsonb_agg(to_jsonb(r) ORDER BY r.id_refaccion)::text)
    INTO huella_actual FROM public.refacciones r WHERE r.id_refaccion=ANY(universales_originales);
    IF huella_actual IS DISTINCT FROM huella_universales THEN
        RAISE EXCEPTION 'Se alteró alguna de las seis universales previas; rollback.';
    END IF;
    SELECT md5(jsonb_agg(to_jsonb(v) ORDER BY v.id_vehiculo)::text)
    INTO huella_actual FROM public.vehiculos v;
    IF huella_actual IS DISTINCT FROM huella_vehiculos THEN
        RAISE EXCEPTION 'Se alteraron vehículos; rollback.';
    END IF;
    IF jsonb_array_length(decisiones)=0 THEN
        RAISE NOTICE 'SIN CAMBIOS: faltan decisiones/evidencia revisadas. No se completó la clasificación: 6 universales, 0 específicas y 174 sin clasificar.';
    ELSE
        RAISE NOTICE 'Aplicadas % clasificaciones y % aplicaciones de la matriz revisada; no se autoriza ninguna instalación ni se ejecutan trabajos.',filas_actualizadas,filas_insertadas;
    END IF;
END;
$etapa5b$;
SET CONSTRAINTS ALL IMMEDIATE;

-- Verificaciones finales: resumen (incluir clases con cero filas) y aplicaciones.
SELECT clases.clasificacion,count(r.id_refaccion) AS cantidad
FROM (VALUES ('universal'),('especifica'),('sin_clasificar')) clases(clasificacion)
LEFT JOIN public.refacciones r ON r.clasificacion=clases.clasificacion
GROUP BY clases.clasificacion ORDER BY clases.clasificacion;

SELECT r.id_refaccion,r.codigo,r.clasificacion,count(a.id_aplicacion) AS aplicaciones
FROM public.refacciones r LEFT JOIN public.aplicacionesrefaccion a ON a.id_refaccion=r.id_refaccion
GROUP BY r.id_refaccion,r.codigo,r.clasificacion ORDER BY r.id_refaccion;

-- Debe devolver cero filas. No reinterpreta órdenes ni evidencia histórica.
SELECT r.id_refaccion,r.codigo,r.clasificacion
FROM public.refacciones r
WHERE (r.clasificacion='especifica' AND NOT EXISTS(
    SELECT 1 FROM public.aplicacionesrefaccion a WHERE a.id_refaccion=r.id_refaccion))
OR (r.clasificacion<>'especifica' AND EXISTS(
    SELECT 1 FROM public.aplicacionesrefaccion a WHERE a.id_refaccion=r.id_refaccion));
COMMIT;
