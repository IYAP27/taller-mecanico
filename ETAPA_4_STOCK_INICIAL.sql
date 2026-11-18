-- ETAPA 4 — STOCK INICIAL FICTICIO. Preparado; NO ejecutado.
-- SQL Editor del proyecto demo Supabase, como propietario/postgres.
-- Revisar destino y detener los backends antes de ejecutar esta carga.
-- Alcance: INSERT únicamente en compras (10) y detallecompra (180).
-- No crea/refija IDs, no reinicia secuencias ni altera estructuras, catálogos,
-- órdenes, usuarios, permisos, precios de venta o mínimos existentes.
-- Se requiere: exactamente 5 proveedores y 180 refacciones, 0 compras,
-- 0 detalles y disponible inicial = 0 para todas las refacciones.
-- No suponer proveedores 1–5 ni refacciones 1–180: se leen los IDs existentes.
-- Reejecutar tras una carga exitosa se rechaza, sin duplicar inventario.
-- Una reversión puede dejar huecos normales en secuencias; no usar setval.
--
-- CÁLCULO ACTUAL (backend/taller/inventario.py):
-- disponible = SUM(detallecompra.cantidad) - SUM(refaccionesorden.cantidad)
--              + SUM(movimientosinventarioajuste.cantidad_disponible).
-- Se excluyen consumos/reintegros de cancelaciones históricas sin evento
-- operacionesorden.tipo=cancelar, exactamente como hace Django.
-- Las devoluciones dañadas aportan cantidad_disponible=0, no stock apto.
-- No se suman presupuestos, pagos ni ejecuciones por separado (evita duplicar).
--
-- No hay triggers directos de entradas/salidas en el esquema versionado.
-- Compras + detalles son suficientes: el stock es una consulta calculada.
-- Restricciones de detallecompra: cantidad>0, costo_unitario>=0,
-- UNIQUE(id_compra,id_refaccion), PK/FK e identidades administradas por PostgreSQL.
-- El script rechaza triggers adicionales habilitados en las dos tablas destino
-- para no asumir efectos no revisados del esquema real.
--
-- DATOS FICTICIOS Y DISTRIBUCIÓN:
-- 10 compras recientes; 18 líneas distintas por compra; cada refacción UNA vez.
-- Cada uno de los 5 proveedores participa en 2 compras.
-- Cantidad por pieza = mayor entre [12,18,24,30,36] (ciclo por orden de ID)
-- y (stock_minimo + 6); garantiza disponible > mínimo sin cambiar el catálogo.
-- Costo ficticio = round(precio_venta * 0.65, 2), con mínimo 1.00.
-- Es una convención de esta simulación, NO un costo real inferido ni un margen
-- obligatorio del taller. No calcula impuestos/descuentos ni altera precio_venta.
-- Las unidades totales e importes dependen de los 180 registros existentes.
BEGIN;
SET LOCAL lock_timeout = '10s';
SET LOCAL statement_timeout = '90s';
SET LOCAL TIME ZONE 'America/Mexico_City';

-- Mismo bloqueo que InventarioProtegidoMixin y uso/corrección de piezas.
SELECT pg_advisory_xact_lock(74201,1);
LOCK TABLE public.compras,public.detallecompra IN SHARE ROW EXCLUSIVE MODE;
LOCK TABLE public.proveedores,public.refacciones IN SHARE MODE;
-- Congelar exclusivamente las entradas que intervienen en la fórmula.
LOCK TABLE public.refaccionesorden,public.movimientosinventarioajuste,
    public.ajustesejecucion,public.ordenestrabajo,public.operacionesorden IN SHARE MODE;

DO $etapa4$
DECLARE
    proveedores_ids integer[];
    compras_ids integer[] := ARRAY[]::integer[];
    compra_id integer;
    indice_compra integer;
    i integer;
    pieza record;
    cantidad_inicial bigint;
    costo numeric(10,2);
    unidades_esperadas numeric := 0;
    importe_esperado numeric := 0;
    huella_refacciones text;
    huella_proveedores text;
    huella_actual text;
    incorrectas bigint;
    unidades_insertadas numeric;
    importe_insertado numeric;
BEGIN
    IF to_regclass('public.taller_demo_entorno') IS NULL THEN
        RAISE EXCEPTION 'No se identificó una base demo; revisar el proyecto de destino.';
    END IF;
    IF (SELECT count(*) FROM public.taller_demo_entorno WHERE singleton=true)<>1 THEN
        RAISE EXCEPTION 'Falta la identidad de la demo; no se escribe inventario.';
    END IF;
    IF (SELECT count(*) FROM public.proveedores)<>5 OR
       (SELECT count(*) FROM public.refacciones)<>180 THEN
        RAISE EXCEPTION 'La carga requiere exactamente 5 proveedores y 180 refacciones existentes.';
    END IF;
    IF EXISTS(SELECT 1 FROM public.compras) OR EXISTS(SELECT 1 FROM public.detallecompra) THEN
        RAISE EXCEPTION 'Ya hay compras o detalles: no se duplicará la carga inicial ni se eliminará información.';
    END IF;
    IF EXISTS(
        SELECT 1 FROM pg_catalog.pg_trigger t
        WHERE t.tgrelid IN ('public.compras'::regclass,'public.detallecompra'::regclass)
          AND NOT t.tgisinternal AND t.tgenabled<>'D'
    ) THEN
        RAISE EXCEPTION 'Hay triggers adicionales en compras/detallecompra; revisar sus efectos antes de cargar.';
    END IF;
    IF EXISTS(SELECT 1 FROM public.refacciones r
        WHERE greatest(12::bigint,r.stock_minimo::bigint+6)>2147483647) THEN
        RAISE EXCEPTION 'Un stock mínimo no permite una cantidad inicial dentro del rango de integer.';
    END IF;

    -- Fórmula completa; no asumir que no hubo consumos/correcciones históricos.
WITH canceladas_historicas AS (
    SELECT o.id_orden FROM public.ordenestrabajo o
    WHERE o.estado='Cancelada' AND NOT EXISTS (
        SELECT 1 FROM public.operacionesorden op
        WHERE op.id_orden=o.id_orden AND op.tipo='cancelar'
    )
), entradas AS (
    SELECT d.id_refaccion,sum(d.cantidad::bigint) cantidad
    FROM public.detallecompra d GROUP BY d.id_refaccion
), consumos AS (
    SELECT r.id_refaccion,sum(r.cantidad::bigint) cantidad
    FROM public.refaccionesorden r
    WHERE NOT EXISTS (SELECT 1 FROM canceladas_historicas h WHERE h.id_orden=r.id_orden)
    GROUP BY r.id_refaccion
), reintegros AS (
    SELECT m.id_refaccion,sum(m.cantidad_disponible::bigint) cantidad
    FROM public.movimientosinventarioajuste m
    JOIN public.ajustesejecucion a ON a.id_ajuste=m.id_ajuste
    WHERE NOT EXISTS (SELECT 1 FROM canceladas_historicas h WHERE h.id_orden=a.id_orden)
    GROUP BY m.id_refaccion
), inventario AS (
    SELECT r.id_refaccion,r.codigo,r.stock_minimo,
        coalesce(e.cantidad,0) entradas_compras,
        coalesce(c.cantidad,0) unidades_asignadas,
        coalesce(re.cantidad,0) unidades_reintegradas,
        coalesce(e.cantidad,0)-coalesce(c.cantidad,0)+coalesce(re.cantidad,0) disponible
    FROM public.refacciones r
    LEFT JOIN entradas e ON e.id_refaccion=r.id_refaccion
    LEFT JOIN consumos c ON c.id_refaccion=r.id_refaccion
    LEFT JOIN reintegros re ON re.id_refaccion=r.id_refaccion
)
    SELECT count(*) INTO incorrectas FROM inventario WHERE disponible<>0;
    IF incorrectas<>0 THEN
        RAISE EXCEPTION 'Hay % refacciones cuyo disponible inicial no es cero; revisar antes de abastecer.',incorrectas;
    END IF;
    SELECT array_agg(p.id_proveedor ORDER BY p.id_proveedor) INTO proveedores_ids FROM public.proveedores p;
    SELECT md5(jsonb_agg(to_jsonb(r) ORDER BY r.id_refaccion)::text) INTO huella_refacciones FROM public.refacciones r;
    SELECT md5(jsonb_agg(to_jsonb(p) ORDER BY p.id_proveedor)::text) INTO huella_proveedores FROM public.proveedores p;

    FOR i IN 1..10 LOOP
        INSERT INTO public.compras(id_proveedor,fecha,referencia)
        VALUES(proveedores_ids[((i-1)%5)+1],current_date-(11-i),
               'ETAPA4-STOCK-INICIAL-'||lpad(i::text,2,'0'))
        RETURNING id_compra INTO compra_id;
        compras_ids := array_append(compras_ids,compra_id);
    END LOOP;

    FOR pieza IN
        SELECT r.id_refaccion,r.stock_minimo,r.precio_venta,
               row_number() OVER(ORDER BY r.id_refaccion) AS posicion
        FROM public.refacciones r ORDER BY r.id_refaccion
    LOOP
        indice_compra := ((pieza.posicion-1)/18)::integer+1;
        cantidad_inicial := greatest(12+((pieza.posicion-1)%5)*6,pieza.stock_minimo::bigint+6);
        IF cantidad_inicial NOT BETWEEN 1 AND 2147483647 THEN
            RAISE EXCEPTION 'Cantidad inicial fuera del rango permitido.';
        END IF;
        costo := greatest(1.00::numeric,round(pieza.precio_venta*0.65::numeric,2));
        INSERT INTO public.detallecompra(id_compra,id_refaccion,cantidad,costo_unitario)
        VALUES(compras_ids[indice_compra],pieza.id_refaccion,cantidad_inicial::integer,costo);
        unidades_esperadas := unidades_esperadas+cantidad_inicial;
        importe_esperado := importe_esperado+cantidad_inicial*costo;
    END LOOP;

    IF (SELECT count(*) FROM public.compras)<>10 OR
       (SELECT count(*) FROM public.detallecompra)<>180 OR
       (SELECT count(DISTINCT id_refaccion) FROM public.detallecompra)<>180 THEN
        RAISE EXCEPTION 'Cantidad incorrecta de compras, detalles o refacciones abastecidas.';
    END IF;
    IF EXISTS(SELECT c.id_compra FROM public.compras c
        LEFT JOIN public.detallecompra d ON d.id_compra=c.id_compra
        GROUP BY c.id_compra HAVING count(d.id_detalle_compra)<>18) THEN
        RAISE EXCEPTION 'Cada compra debe contener exactamente 18 refacciones distintas.';
    END IF;
    IF EXISTS(SELECT p.id_proveedor FROM public.proveedores p
        LEFT JOIN public.compras c ON c.id_proveedor=p.id_proveedor
        GROUP BY p.id_proveedor HAVING count(c.id_compra)<>2) THEN
        RAISE EXCEPTION 'Cada proveedor debe tener exactamente 2 compras.';
    END IF;
    IF EXISTS(SELECT id_refaccion FROM public.detallecompra GROUP BY id_refaccion HAVING count(*)<>1) THEN
        RAISE EXCEPTION 'Una refacción fue abastecida más de una vez.';
    END IF;
    SELECT sum(d.cantidad::numeric),sum(d.cantidad::numeric*d.costo_unitario)
    INTO unidades_insertadas,importe_insertado FROM public.detallecompra d;
    IF unidades_insertadas<>unidades_esperadas OR importe_insertado<>importe_esperado THEN
        RAISE EXCEPTION 'No coinciden las unidades o el importe total de la carga.';
    END IF;

WITH canceladas_historicas AS (
    SELECT o.id_orden FROM public.ordenestrabajo o
    WHERE o.estado='Cancelada' AND NOT EXISTS (
        SELECT 1 FROM public.operacionesorden op
        WHERE op.id_orden=o.id_orden AND op.tipo='cancelar'
    )
), entradas AS (
    SELECT d.id_refaccion,sum(d.cantidad::bigint) cantidad
    FROM public.detallecompra d GROUP BY d.id_refaccion
), consumos AS (
    SELECT r.id_refaccion,sum(r.cantidad::bigint) cantidad
    FROM public.refaccionesorden r
    WHERE NOT EXISTS (SELECT 1 FROM canceladas_historicas h WHERE h.id_orden=r.id_orden)
    GROUP BY r.id_refaccion
), reintegros AS (
    SELECT m.id_refaccion,sum(m.cantidad_disponible::bigint) cantidad
    FROM public.movimientosinventarioajuste m
    JOIN public.ajustesejecucion a ON a.id_ajuste=m.id_ajuste
    WHERE NOT EXISTS (SELECT 1 FROM canceladas_historicas h WHERE h.id_orden=a.id_orden)
    GROUP BY m.id_refaccion
), inventario AS (
    SELECT r.id_refaccion,r.codigo,r.stock_minimo,
        coalesce(e.cantidad,0) entradas_compras,
        coalesce(c.cantidad,0) unidades_asignadas,
        coalesce(re.cantidad,0) unidades_reintegradas,
        coalesce(e.cantidad,0)-coalesce(c.cantidad,0)+coalesce(re.cantidad,0) disponible
    FROM public.refacciones r
    LEFT JOIN entradas e ON e.id_refaccion=r.id_refaccion
    LEFT JOIN consumos c ON c.id_refaccion=r.id_refaccion
    LEFT JOIN reintegros re ON re.id_refaccion=r.id_refaccion
)
    SELECT count(*) INTO incorrectas
    FROM inventario inv JOIN public.detallecompra d ON d.id_refaccion=inv.id_refaccion
    WHERE inv.disponible<>d.cantidad OR inv.disponible<=inv.stock_minimo OR inv.disponible<0;
    IF incorrectas<>0 THEN
        RAISE EXCEPTION 'El inventario calculado no coincide con las entradas o no supera el mínimo.';
    END IF;
    -- Confirmar que ni una columna del catálogo/proveedores fue modificada.
    SELECT md5(jsonb_agg(to_jsonb(r) ORDER BY r.id_refaccion)::text) INTO huella_actual FROM public.refacciones r;
    IF huella_actual IS DISTINCT FROM huella_refacciones THEN
        RAISE EXCEPTION 'Cambio inesperado en el catálogo de refacciones; rollback.';
    END IF;
    SELECT md5(jsonb_agg(to_jsonb(p) ORDER BY p.id_proveedor)::text) INTO huella_actual FROM public.proveedores p;
    IF huella_actual IS DISTINCT FROM huella_proveedores THEN
        RAISE EXCEPTION 'Cambio inesperado en proveedores; rollback.';
    END IF;
    RAISE NOTICE 'Etapa 4 validada: 10 compras, 180 detalles y 180 refacciones abastecidas. Sin consumo ni modificación de catálogos.';
END;
$etapa4$;
SET CONSTRAINTS ALL IMMEDIATE;

-- Resultado 1: 10 compras, 18 líneas cada una; cada proveedor aparece 2 veces.
SELECT c.id_compra,c.referencia,c.id_proveedor,c.fecha,
       count(d.id_detalle_compra) AS refacciones_distintas,
       sum(d.cantidad::bigint) AS unidades,
       sum(d.cantidad::numeric*d.costo_unitario) AS importe_ficticio
FROM public.compras c JOIN public.detallecompra d ON d.id_compra=c.id_compra
GROUP BY c.id_compra,c.referencia,c.id_proveedor,c.fecha
ORDER BY c.referencia;

-- Resultado 2: fórmula idéntica a Django; 180 filas, todas por encima del mínimo.
WITH canceladas_historicas AS (
    SELECT o.id_orden FROM public.ordenestrabajo o
    WHERE o.estado='Cancelada' AND NOT EXISTS (
        SELECT 1 FROM public.operacionesorden op
        WHERE op.id_orden=o.id_orden AND op.tipo='cancelar'
    )
), entradas AS (
    SELECT d.id_refaccion,sum(d.cantidad::bigint) cantidad
    FROM public.detallecompra d GROUP BY d.id_refaccion
), consumos AS (
    SELECT r.id_refaccion,sum(r.cantidad::bigint) cantidad
    FROM public.refaccionesorden r
    WHERE NOT EXISTS (SELECT 1 FROM canceladas_historicas h WHERE h.id_orden=r.id_orden)
    GROUP BY r.id_refaccion
), reintegros AS (
    SELECT m.id_refaccion,sum(m.cantidad_disponible::bigint) cantidad
    FROM public.movimientosinventarioajuste m
    JOIN public.ajustesejecucion a ON a.id_ajuste=m.id_ajuste
    WHERE NOT EXISTS (SELECT 1 FROM canceladas_historicas h WHERE h.id_orden=a.id_orden)
    GROUP BY m.id_refaccion
), inventario AS (
    SELECT r.id_refaccion,r.codigo,r.stock_minimo,
        coalesce(e.cantidad,0) entradas_compras,
        coalesce(c.cantidad,0) unidades_asignadas,
        coalesce(re.cantidad,0) unidades_reintegradas,
        coalesce(e.cantidad,0)-coalesce(c.cantidad,0)+coalesce(re.cantidad,0) disponible
    FROM public.refacciones r
    LEFT JOIN entradas e ON e.id_refaccion=r.id_refaccion
    LEFT JOIN consumos c ON c.id_refaccion=r.id_refaccion
    LEFT JOIN reintegros re ON re.id_refaccion=r.id_refaccion
)
SELECT id_refaccion,codigo,entradas_compras,unidades_asignadas,unidades_reintegradas,
       disponible,stock_minimo,(disponible<=stock_minimo) AS stock_bajo
FROM inventario ORDER BY id_refaccion;

-- Resultado 3: 10 / 180 / 180 y totales dinámicos según catálogo.
SELECT (SELECT count(*) FROM public.compras) AS compras_esperadas_10,
       count(*) AS detalles_esperados_180,
       count(DISTINCT id_refaccion) AS refacciones_abastecidas_180,
       sum(cantidad::bigint) AS unidades_totales,
       sum(cantidad::numeric*costo_unitario) AS importe_total_ficticio
FROM public.detallecompra;
COMMIT;
