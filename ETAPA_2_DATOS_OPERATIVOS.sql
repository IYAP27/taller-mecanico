-- ETAPA 2 — SIMULACIÓN FICTICIA. Archivo preparado; NO ejecutado.
-- SQL Editor como propietario/postgres de la demo Supabase, esquema 001–010.
-- Detener TODAS las instancias
-- del backend antes de ejecutarlo y revisar el proyecto seleccionado.
-- No crea usuarios, permisos, catálogos, piezas, inventario, fotos ni tablas.
-- No es un comprobante de trabajos/autorizaciones/cobros reales.
-- Para un flujo real con sesión, fechas y permisos gestionados por Django, usar
-- /api/recepciones/, /api/diagnosticos/, /api/presupuestos/ (emitir/decision),
-- /api/ejecuciones/, /api/ciclo-ordenes/ y /api/pagos/. No simular esos hechos
-- con SQL fuera de esta base ficticia. Las fotografías requieren la API/Storage.
-- SQL no invoca Django: esta fixture reproduce explícitamente los libros y las
-- validaciones revisadas; para operaciones reales se deben usar las APIs.
-- Los 4 estados de orden admitidos son Pendiente/En proceso/Terminada/Cancelada.
-- Diagnóstico y autorización son fases; Entregada = Terminada + evento entregar.
-- Los IDs nuevos se generan por DEFAULT/IDENTITY y se capturan con RETURNING.
-- No se presuponen IDs 1–10 para las órdenes ni se manipulan secuencias.
-- Un rollback puede dejar huecos normales en secuencias, sin registros parciales.
-- Se realizan 144 INSERT de filas; 2 presencias recién creadas se retiran al
-- entregar, dejando 142 filas nuevas finales. No se borra información anterior.
-- Cantidades finales esperadas (16 tablas; 142 registros permanentes):
-- citas 10; ordenestrabajo 10; recepciones 10; diagnosticos 8;
-- presupuestos 8; partidaspresupuesto 16; eventospresupuesto 22;
-- decisionespresupuesto 6; ejecucionesorden 9; detalleorden 9;
-- ubicacionesvehiculo 8; movimientosvehiculo 12; operacionesorden 5;
-- pagos 3; operacionescobro 3; registroscobro 3.
-- Áreas: se usan solo las activas con cupo real. Si no alcanzan los lugares,
-- las presencias restantes quedan sin área (NULL), como permite recepción.
-- El caso 8 termina con saldo pendiente. Casos 9/10 se pagan y entregan.
-- No ejecutar una segunda vez: las precondiciones lo rechazan.
BEGIN;
SET LOCAL lock_timeout = '10s';
SET LOCAL statement_timeout = '90s';
SET LOCAL TIME ZONE 'America/Mexico_City';

-- Misma precedencia de los servicios Django (no deshabilitar triggers ni RLS).
SELECT pg_advisory_xact_lock(74201, 1);
SELECT pg_advisory_xact_lock(74204, 1);
SELECT pg_advisory_xact_lock(74205, 1);
SELECT pg_advisory_xact_lock(74203, 1);

DO $etapa2$
<<etapa2>>
DECLARE
    -- Opcional: poner aquí IDs EXISTENTES y permitidos para elegir actores.
    -- NULL selecciona un usuario activo con los permisos existentes necesarios,
    -- prefiriendo una cuenta ordinaria. No asigna ni modifica ningún permiso.
    usuario_recepcion integer := NULL;
    usuario_cobros integer := NULL;
    protegidas text[] := ARRAY[
        'clientes','vehiculos','mecanicos','areastaller','servicios',
        'proveedores','categoriasrefacciones','auth_user','auth_group',
        'auth_permission','auth_user_groups','auth_group_permissions',
        'auth_user_user_permissions','django_content_type','django_migrations',
        'django_session','django_admin_log','taller_demo_entorno'];
    operativas text[] := ARRAY[
        'ajustescargo','ajustesejecucion','anulacionespago','aplicacionesreembolso',
        'aplicacionesrefaccion','citas','compras','decisionespresupuesto',
        'detallecompra','detalleorden','diagnosticos','ejecucionesorden',
        'eventospresupuesto','fotosrecepcion','movimientosinventarioajuste',
        'movimientosvehiculo','operacionesarchivosrecepcion','operacionescobro',
        'operacionesorden','ordenestrabajo','pagos','partidaspresupuesto',
        'presupuestos','recepciones','reembolsos','refacciones','refaccionesorden',
        'registroscobro','ubicacionesvehiculo','validacionescompatibilidad'];
    huellas jsonb := '{}'::jsonb;
    huella text;
    tabla text;
    n bigint;
    i integer;
    posicion integer;
    pago_numero integer;
    orden_id integer;
    presupuesto_id integer;
    partida_id integer;
    ejecucion_id integer;
    pago_id integer;
    area_id integer;
    area_nombre text;
    salida_id integer;
    mecanico_id integer;
    partidas integer[];
    cantidad_ejecuciones integer;
    ingreso timestamptz;
    momento timestamptz;
    total numeric(24,2);
    cargo numeric(24,2);
    monto numeric(10,2);
    pagado numeric(24,2);
    clave uuid;
    contexto jsonb;
    saldos jsonb;
    solicitud jsonb;
    observacion text := 'ETAPA2: simulación ficticia; no acredita una operación real.';
    caso text;
    vehiculo record;
    servicio record;
    partida record;
    actor record;
BEGIN
    IF to_regclass('public.taller_demo_entorno') IS NULL THEN
        RAISE EXCEPTION 'Se requiere la demo identificada; no ejecutar sobre otra base.';
    END IF;
    IF (SELECT count(*) FROM public.taller_demo_entorno WHERE singleton=true) <> 1 THEN
        RAISE EXCEPTION 'Identidad de demo ausente o inconsistente.';
    END IF;

    -- Bloquear escrituras concurrentes sin alterar ninguna tabla protegida.
    FOREACH tabla IN ARRAY protegidas LOOP
        EXECUTE format('LOCK TABLE public.%I IN SHARE MODE', tabla);
        EXECUTE format('SELECT md5(coalesce(jsonb_agg(to_jsonb(x) ORDER BY to_jsonb(x)::text)::text, ''[]'')) FROM public.%I x',tabla) INTO huella;
        huellas := huellas || jsonb_build_object(tabla,huella);
    END LOOP;
    FOREACH tabla IN ARRAY operativas LOOP
        EXECUTE format('LOCK TABLE public.%I IN SHARE ROW EXCLUSIVE MODE',tabla);
        EXECUTE format('SELECT count(*) FROM public.%I',tabla) INTO n;
        IF n <> 0 THEN
            RAISE EXCEPTION 'Etapa 2 cancelada: la tabla % ya contiene registros; no se borra ni se mezcla información.',tabla;
        END IF;
    END LOOP;

    IF (SELECT count(*) FROM public.clientes)<>10 OR
       (SELECT count(*) FROM public.clientes WHERE id_cliente BETWEEN 1 AND 10)<>10 OR
       (SELECT count(*) FROM public.vehiculos)<>10 OR
       (SELECT count(*) FROM public.vehiculos WHERE id_vehiculo BETWEEN 1 AND 10 AND id_cliente BETWEEN 1 AND 10)<>10 OR
       (SELECT count(*) FROM public.mecanicos)<>5 OR
       (SELECT count(*) FROM public.mecanicos WHERE id_mecanico BETWEEN 1 AND 5)<>5 OR
       (SELECT count(*) FROM public.areastaller)<>4 OR
       (SELECT count(*) FROM public.areastaller WHERE id_area BETWEEN 1 AND 4)<>4 OR
       (SELECT count(*) FROM public.servicios)<>10 OR
       (SELECT count(*) FROM public.servicios WHERE id_servicio BETWEEN 1 AND 10)<>10 OR
       (SELECT count(*) FROM public.proveedores)<>5 OR
       (SELECT count(*) FROM public.categoriasrefacciones)<>10 THEN
        RAISE EXCEPTION 'La etapa 1 no coincide con las cantidades/IDs indicados. No se modifican catálogos.';
    END IF;
    IF EXISTS (SELECT 1 FROM public.servicios WHERE costo_base<=0 OR btrim(descripcion)='') THEN
        RAISE EXCEPTION 'Esta simulación de cobros requiere servicios existentes con descripción y precio positivo.';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.areastaller WHERE activo AND capacidad>0) THEN
        RAISE EXCEPTION 'No hay ninguna de las cuatro áreas activa con capacidad positiva.';
    END IF;

    -- Equivalente a permisos efectivos directos o de grupo de Django.
    -- Usuarios inactivos nunca califican; ser solo staff no concede permisos.
    FOR actor IN
        SELECT u.id
        FROM public.auth_user u
        WHERE u.is_active AND (usuario_recepcion IS NULL OR u.id=usuario_recepcion)
        AND (u.is_superuser OR NOT EXISTS (
            SELECT 1 FROM (VALUES ('view_recepciones'),('add_recepciones')) requeridos(codigo)
            WHERE NOT EXISTS (
                SELECT 1 FROM public.auth_permission p
                JOIN public.django_content_type ct ON ct.id=p.content_type_id
                WHERE ct.app_label='taller' AND ct.model='recepciones'
                AND p.codename=requeridos.codigo AND (
                    EXISTS (SELECT 1 FROM public.auth_user_user_permissions up WHERE up.user_id=u.id AND up.permission_id=p.id)
                    OR EXISTS (SELECT 1 FROM public.auth_user_groups ug JOIN public.auth_group_permissions gp ON gp.group_id=ug.group_id WHERE ug.user_id=u.id AND gp.permission_id=p.id)
                )
            )
        )) ORDER BY u.is_superuser,u.id LIMIT 1
    LOOP usuario_recepcion := actor.id; END LOOP;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Falta un usuario activo existente con view_recepciones y add_recepciones (o superusuario). No se crean ni se asignan permisos.';
    END IF;
    FOR actor IN
        SELECT u.id
        FROM public.auth_user u
        WHERE u.is_active AND (usuario_cobros IS NULL OR u.id=usuario_cobros)
        AND (u.is_superuser OR NOT EXISTS (
            SELECT 1 FROM (VALUES ('view_pagos'),('add_pagos')) requeridos(codigo)
            WHERE NOT EXISTS (
                SELECT 1 FROM public.auth_permission p
                JOIN public.django_content_type ct ON ct.id=p.content_type_id
                WHERE ct.app_label='taller' AND ct.model='pagos'
                AND p.codename=requeridos.codigo AND (
                    EXISTS (SELECT 1 FROM public.auth_user_user_permissions up WHERE up.user_id=u.id AND up.permission_id=p.id)
                    OR EXISTS (SELECT 1 FROM public.auth_user_groups ug JOIN public.auth_group_permissions gp ON gp.group_id=ug.group_id WHERE ug.user_id=u.id AND gp.permission_id=p.id)
                )
            )
        )) ORDER BY u.is_superuser,u.id LIMIT 1
    LOOP usuario_cobros := actor.id; END LOOP;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Falta un usuario activo existente con view_pagos y add_pagos (o superusuario). No se crean ni se asignan permisos.';
    END IF;

    -- Los casos 9/10 visitan y abandonan el taller primero, liberando su cupo.
    -- No se inventa la distribución física ni se cambia la capacidad de áreas.
    FOR i IN SELECT k FROM generate_series(1,10) k ORDER BY CASE WHEN k>=9 THEN 0 ELSE 1 END,k LOOP
        caso := 'ETAPA2 | CASO '||lpad(i::text,2,'0');
        ingreso := ((current_date-i)+time '10:00') AT TIME ZONE 'America/Mexico_City';
        SELECT v.*,c.nombre AS cliente_nombre INTO STRICT vehiculo
        FROM public.vehiculos v JOIN public.clientes c ON c.id_cliente=v.id_cliente
        WHERE v.id_vehiculo=i;
        mecanico_id := CASE WHEN i<=2 THEN NULL ELSE ((i-3)%5)+1 END;
        INSERT INTO public.citas(id_vehiculo,fecha,horario,motivo,estado)
        VALUES(i,(ingreso AT TIME ZONE 'America/Mexico_City')::date,'10:00',caso||' | revisión ficticia','Programada');
        INSERT INTO public.ordenestrabajo(id_vehiculo,id_mecanico,fecha,motivo,estado)
        VALUES(i,mecanico_id,(ingreso AT TIME ZONE 'America/Mexico_City')::date,caso||' | falla reportada ficticia','Pendiente')
        RETURNING id_orden INTO orden_id;
        INSERT INTO public.recepciones(id_orden,folio,fecha_ingreso,usuario_recibe,entregado_por,kilometraje,combustible,danos_visibles,observaciones,pertenencias)
        VALUES(orden_id,'REC-'||lpad(orden_id::text,greatest(8,length(orden_id::text)),'0'),ingreso,usuario_recepcion,
               'Persona Ficticia Caso '||i,40000+i*1100,'1/2','Inspección ficticia: marcas superficiales.',observacion,'Llave y accesorios ficticios.');
        UPDATE public.citas SET estado='Atendida' WHERE id_vehiculo=i AND motivo=caso||' | revisión ficticia';

        SELECT a.id_area,a.nombre INTO area_id,area_nombre
        FROM public.areastaller a
        WHERE a.activo AND (SELECT count(*) FROM public.ubicacionesvehiculo u WHERE u.id_area=a.id_area)<a.capacidad
        ORDER BY (SELECT count(*) FROM public.ubicacionesvehiculo u WHERE u.id_area=a.id_area),a.id_area LIMIT 1;
        -- SELECT sin filas deja NULL: presencia dentro del taller, sin área asignada.
        INSERT INTO public.ubicacionesvehiculo(id_vehiculo,id_orden,id_area) VALUES(i,orden_id,area_id);
        INSERT INTO public.movimientosvehiculo(id_orden,tipo,origen,destino,fecha,usuario,observacion)
        VALUES(orden_id,'ingreso',NULL,area_id,ingreso,usuario_recepcion,observacion);

        IF i<=2 THEN CONTINUE; END IF;
        INSERT INTO public.diagnosticos(id_orden,fecha,descripcion,trabajo_recomendado,registrado_en,usuario)
        VALUES(orden_id,(ingreso AT TIME ZONE 'America/Mexico_City')::date,
               caso||': hallazgos ficticios de inspección, sin uso de piezas.',
               'Realizar los dos servicios cotizados; no se incluyen refacciones.',ingreso+interval '15 minutes',usuario_recepcion);
        contexto := jsonb_build_object('id_orden',orden_id,'id_vehiculo',i,'placas',vehiculo.placas,
            'marca',vehiculo.marca,'modelo',vehiculo.modelo,'anio',vehiculo.anio,'motorizacion',vehiculo.motorizacion,
            'id_cliente',vehiculo.id_cliente,'cliente_nombre',vehiculo.cliente_nombre,
            'ultima_ejecucion_considerada',0,'ultimo_ajuste_considerado',0,'alcance_adicional_confirmado',false,
            'simulacion_etapa_2',true);
        INSERT INTO public.presupuestos(id_orden,version,revision,estado,creado_en,creado_por,total,contexto)
        VALUES(orden_id,1,1,'Borrador',ingreso+interval '30 minutes',usuario_recepcion,0,contexto)
        RETURNING id_presupuesto INTO presupuesto_id;
        total := 0; partidas := ARRAY[]::integer[];
        FOR posicion IN 1..2 LOOP
            SELECT * INTO STRICT servicio FROM public.servicios WHERE id_servicio=CASE WHEN posicion=1 THEN i-2 ELSE i END;
            INSERT INTO public.partidaspresupuesto(id_presupuesto,posicion,tipo,id_servicio,id_refaccion,codigo,descripcion,cantidad,precio_unitario,subtotal,compatibilidad)
            VALUES(presupuesto_id,posicion,'servicio',servicio.id_servicio,NULL,'',servicio.descripcion,1,servicio.costo_base,servicio.costo_base,NULL)
            RETURNING id_partida INTO partida_id;
            partidas := array_append(partidas,partida_id); total := total+servicio.costo_base;
        END LOOP;
        IF total>99999999.99 THEN RAISE EXCEPTION 'Importe fuera del rango permitido para un pago.'; END IF;
        UPDATE public.presupuestos SET total=etapa2.total WHERE id_presupuesto=presupuesto_id;
        INSERT INTO public.eventospresupuesto(id_presupuesto,tipo,estado_anterior,estado_nuevo,fecha,usuario,detalle)
        VALUES(presupuesto_id,'creado','','Borrador',ingreso+interval '30 minutes',usuario_recepcion,
               jsonb_build_object('origen',NULL,'partidas_copiadas',false,'simulacion_etapa_2',true));
        UPDATE public.presupuestos SET estado='Pendiente de autorización',revision=2,
            emitido_en=ingreso+interval '40 minutes',emitido_por=usuario_recepcion WHERE id_presupuesto=presupuesto_id;
        INSERT INTO public.eventospresupuesto(id_presupuesto,tipo,estado_anterior,estado_nuevo,fecha,usuario,detalle)
        VALUES(presupuesto_id,'emitido','Borrador','Pendiente de autorización',ingreso+interval '40 minutes',usuario_recepcion,
               jsonb_build_object('version',1,'total',to_char(total,'FM9999999999999999999990.00'),'simulacion_etapa_2',true));
        IF i<=4 THEN CONTINUE; END IF;

        INSERT INTO public.decisionespresupuesto(id_presupuesto,decision,persona,medio,observacion,fecha,usuario_comunica)
        VALUES(presupuesto_id,'Autorizado','Persona Ficticia Caso '||i,'presencial',observacion,ingreso+interval '50 minutes',usuario_recepcion);
        UPDATE public.presupuestos SET estado='Autorizado',revision=3 WHERE id_presupuesto=presupuesto_id;
        INSERT INTO public.eventospresupuesto(id_presupuesto,tipo,estado_anterior,estado_nuevo,fecha,usuario,detalle)
        VALUES(presupuesto_id,'autorizado','Pendiente de autorización','Autorizado',ingreso+interval '50 minutes',usuario_recepcion,
            jsonb_build_object('persona','Persona Ficticia Caso '||i,'medio','presencial','observacion',observacion,'simulacion_etapa_2',true));
        UPDATE public.ordenestrabajo SET estado='En proceso' WHERE id_orden=orden_id;
        cantidad_ejecuciones := CASE WHEN i<=7 THEN 1 ELSE 2 END;
        cargo := 0;
        FOR posicion IN 1..cantidad_ejecuciones LOOP
            SELECT * INTO STRICT partida FROM public.partidaspresupuesto WHERE id_partida=partidas[posicion];
            clave := gen_random_uuid();
            solicitud := jsonb_build_object('id_orden',orden_id,'id_partida',partida.id_partida,'cantidad',1,
                           'confirmar_compatibilidad',false,'observacion_compatibilidad','');
            INSERT INTO public.ejecucionesorden(clave_operacion,solicitud,id_orden,id_partida,usuario,fecha,cantidad,tipo,codigo,descripcion,precio_unitario,subtotal,compatibilidad)
            VALUES(clave,solicitud,orden_id,partida.id_partida,usuario_recepcion,
                   ingreso+interval '1 hour'+posicion*interval '5 minutes',1,'servicio','',partida.descripcion,partida.precio_unitario,partida.precio_unitario,NULL)
            RETURNING id_ejecucion INTO ejecucion_id;
            INSERT INTO public.detalleorden(id_orden,id_servicio,cantidad,precio_unitario,id_ejecucion)
            VALUES(orden_id,partida.id_servicio,1,partida.precio_unitario,ejecucion_id);
            cargo := cargo+partida.precio_unitario;
        END LOOP;
        IF i<=7 THEN CONTINUE; END IF;

        -- Cierre explícito: todas las partidas autorizadas ya se ejecutaron.
        -- Este contexto refleja cargos y saldo EN ESE INSTANTE, antes de cobrar.
        saldos := jsonb_build_object(
            'total_servicios',to_char(cargo,'FM9999999999999999999990.00'),'total_refacciones','0.00',
            'total_orden',to_char(cargo,'FM9999999999999999999990.00'),'total_bruto',to_char(cargo,'FM9999999999999999999990.00'),
            'total_servicios_bruto',to_char(cargo,'FM9999999999999999999990.00'),'total_refacciones_bruto','0.00',
            'ajustes_servicios','0.00','ajustes_refacciones','0.00','total_ajustes','0.00','pagos_recibidos','0.00',
            'total_anulado','0.00','pagos_vigentes','0.00','total_reembolsado','0.00','cobrado_neto','0.00',
            'saldo_pendiente',to_char(cargo,'FM9999999999999999999990.00'),'saldo_a_favor','0.00');
        contexto := jsonb_build_object('saldos',saldos,'ubicacion_previa',jsonb_build_object('situacion','en_taller','area',area_nombre,'id_salida',NULL),
            'pendientes_sin_ejecutar','[]'::jsonb,'partidas_revisadas','[]'::jsonb,'salida_generada',false,'simulacion_etapa_2',true);
        solicitud := jsonb_build_object('id_orden',orden_id,'tipo','terminar','observacion',observacion,'motivo','','recibe_nombre','',
            'confirmar_pendientes',false,'pendientes_sin_ejecutar','[]'::jsonb);
        INSERT INTO public.operacionesorden(clave_operacion,id_orden,tipo,solicitud,usuario,fecha,estado_anterior,estado_resultante,observacion,motivo,recibe_nombre,id_salida,contexto)
        VALUES(gen_random_uuid(),orden_id,'terminar',solicitud,usuario_recepcion,ingreso+interval '2 hours','En proceso','Terminada',observacion,'','',NULL,contexto);
        -- El trigger exige precisamente el evento anterior: no se evita ni desactiva.
        UPDATE public.ordenestrabajo SET estado='Terminada' WHERE id_orden=orden_id;
        IF i=8 THEN CONTINUE; END IF;

        -- Caso 9: dos abonos; caso 10: liquidación en un solo pago.
        pagado := 0;
        FOR pago_numero IN 1..(CASE WHEN i=9 THEN 2 ELSE 1 END) LOOP
            monto := CASE WHEN i=9 AND pago_numero=1 THEN round(cargo/2,2) ELSE cargo-pagado END;
            IF monto<=0 OR monto>cargo-pagado THEN RAISE EXCEPTION 'Cobro no positivo o sobrepago.'; END IF;
            clave := gen_random_uuid(); momento := ingreso+interval '2 hours'+pago_numero*interval '5 minutes';
            solicitud := jsonb_build_object('tipo','cobro','id_orden',orden_id,'monto',to_char(monto,'FM999999990.00'),
                'metodo',CASE WHEN i=9 THEN 'Efectivo' ELSE 'Tarjeta' END,'referencia',caso||' | abono '||pago_numero,'observacion',observacion);
            INSERT INTO public.operacionescobro(clave_operacion,id_orden,tipo,solicitud,usuario,fecha)
            VALUES(clave,orden_id,'cobro',solicitud,usuario_cobros,momento);
            INSERT INTO public.pagos(id_orden,fecha,monto,metodo)
            VALUES(orden_id,(momento AT TIME ZONE 'America/Mexico_City')::date,monto,CASE WHEN i=9 THEN 'Efectivo' ELSE 'Tarjeta' END)
            RETURNING id_pago INTO pago_id;
            INSERT INTO public.registroscobro(clave_operacion,id_orden,id_pago,referencia,observacion)
            VALUES(clave,orden_id,pago_id,caso||' | abono '||pago_numero,observacion);
            pagado := pagado+monto;
        END LOOP;
        IF pagado<>cargo THEN RAISE EXCEPTION 'La entrega requiere saldo pendiente y saldo a favor en cero.'; END IF;
        -- Salida única vinculada a la entrega. No se repone stock ni cambia reparación.
        INSERT INTO public.movimientosvehiculo(id_orden,tipo,origen,destino,fecha,usuario,observacion)
        VALUES(orden_id,'salida',area_id,NULL,ingreso+interval '2 hours 30 minutes',usuario_recepcion,observacion)
        RETURNING id_movimiento INTO salida_id;
        DELETE FROM public.ubicacionesvehiculo WHERE id_vehiculo=i AND id_orden=orden_id;
        saldos := saldos || jsonb_build_object('pagos_recibidos',to_char(pagado,'FM9999999999999999999990.00'),
            'pagos_vigentes',to_char(pagado,'FM9999999999999999999990.00'),'cobrado_neto',to_char(pagado,'FM9999999999999999999990.00'),'saldo_pendiente','0.00');
        contexto := contexto || jsonb_build_object('saldos',saldos,'salida_generada',true);
        solicitud := jsonb_build_object('id_orden',orden_id,'tipo','entregar','observacion',observacion,'motivo','',
            'recibe_nombre','Persona Ficticia Caso '||i,'confirmar_pendientes',false,'pendientes_sin_ejecutar','[]'::jsonb);
        INSERT INTO public.operacionesorden(clave_operacion,id_orden,tipo,solicitud,usuario,fecha,estado_anterior,estado_resultante,observacion,motivo,recibe_nombre,id_salida,contexto)
        VALUES(gen_random_uuid(),orden_id,'entregar',solicitud,usuario_recepcion,ingreso+interval '2 hours 30 minutes',
               'Terminada','Terminada',observacion,'','Persona Ficticia Caso '||i,salida_id,contexto);
    END LOOP;

    -- Verificación de cantidades: toda tabla operativa no enumerada debe seguir vacía.
    contexto := '{"citas":10,"ordenestrabajo":10,"recepciones":10,"diagnosticos":8,"presupuestos":8,"partidaspresupuesto":16,"eventospresupuesto":22,"decisionespresupuesto":6,"ejecucionesorden":9,"detalleorden":9,"ubicacionesvehiculo":8,"movimientosvehiculo":12,"operacionesorden":5,"pagos":3,"operacionescobro":3,"registroscobro":3}'::jsonb;
    FOREACH tabla IN ARRAY operativas LOOP
        EXECUTE format('SELECT count(*) FROM public.%I',tabla) INTO n;
        IF n<>coalesce((contexto->>tabla)::integer,0) THEN
            RAISE EXCEPTION 'Cantidad incorrecta en %: esperado %, obtenido %.',tabla,coalesce((contexto->>tabla)::integer,0),n;
        END IF;
    END LOOP;
    IF (SELECT count(*) FROM public.ordenestrabajo WHERE estado='Pendiente')<>4 OR
       (SELECT count(*) FROM public.ordenestrabajo WHERE estado='En proceso')<>3 OR
       (SELECT count(*) FROM public.ordenestrabajo WHERE estado='Terminada')<>3 THEN
        RAISE EXCEPTION 'Distribución incorrecta de estados de reparación.';
    END IF;
    IF (SELECT count(*) FROM public.ordenestrabajo o WHERE o.id_vehiculo IN(1,2) AND o.estado='Pendiente'
        AND NOT EXISTS(SELECT 1 FROM public.diagnosticos d WHERE d.id_orden=o.id_orden)
        AND NOT EXISTS(SELECT 1 FROM public.presupuestos p WHERE p.id_orden=o.id_orden))<>2 THEN
        RAISE EXCEPTION 'Los dos primeros casos deben estar pendientes de diagnóstico, sin presupuesto.';
    END IF;
    IF (SELECT count(*) FROM public.presupuestos p JOIN public.ordenestrabajo o ON o.id_orden=p.id_orden
        WHERE o.id_vehiculo IN(3,4) AND p.estado='Pendiente de autorización' AND p.revision=2
        AND NOT EXISTS(SELECT 1 FROM public.decisionespresupuesto d WHERE d.id_presupuesto=p.id_presupuesto)
        AND NOT EXISTS(SELECT 1 FROM public.ejecucionesorden e WHERE e.id_orden=o.id_orden))<>2 THEN
        RAISE EXCEPTION 'Los casos 3/4 deben esperar decisión sin ejecutar ni generar cargos.';
    END IF;
    IF EXISTS(SELECT 1 FROM public.presupuestos p
        WHERE p.total<>(SELECT sum(l.subtotal) FROM public.partidaspresupuesto l WHERE l.id_presupuesto=p.id_presupuesto)
        OR (p.estado='Autorizado' AND (p.revision<>3 OR NOT EXISTS(
            SELECT 1 FROM public.decisionespresupuesto d WHERE d.id_presupuesto=p.id_presupuesto AND d.decision='Autorizado')))) THEN
        RAISE EXCEPTION 'Total, revisión o autorización inconsistente.';
    END IF;
    IF EXISTS(SELECT 1 FROM public.ejecucionesorden e
        JOIN public.partidaspresupuesto l ON l.id_partida=e.id_partida
        JOIN public.presupuestos p ON p.id_presupuesto=l.id_presupuesto
        JOIN public.ordenestrabajo o ON o.id_orden=e.id_orden
        WHERE e.id_orden<>p.id_orden OR p.estado<>'Autorizado' OR o.id_mecanico IS NULL
        OR e.tipo<>'servicio' OR e.precio_unitario<>l.precio_unitario OR e.descripcion<>l.descripcion
        OR e.subtotal<>e.cantidad::numeric*e.precio_unitario
        OR (SELECT sum(x.cantidad) FROM public.ejecucionesorden x WHERE x.id_partida=l.id_partida)>l.cantidad
        OR e.solicitud<>jsonb_build_object('id_orden',e.id_orden,'id_partida',e.id_partida,'cantidad',e.cantidad,
              'confirmar_compatibilidad',false,'observacion_compatibilidad','')) THEN
        RAISE EXCEPTION 'Ejecución incompatible con la autorización o petición canónica.';
    END IF;
    IF EXISTS(SELECT 1 FROM public.detalleorden d
        JOIN public.ejecucionesorden e ON e.id_ejecucion=d.id_ejecucion
        JOIN public.partidaspresupuesto l ON l.id_partida=e.id_partida
        WHERE d.id_orden<>e.id_orden OR d.id_servicio<>l.id_servicio OR d.cantidad<>e.cantidad OR d.precio_unitario<>e.precio_unitario)
       OR EXISTS(SELECT 1 FROM public.detalleorden WHERE id_ejecucion IS NULL) THEN
        RAISE EXCEPTION 'Cargo sin origen verificable o importes distintos de la ejecución.';
    END IF;
    FOR i IN 1..10 LOOP
        SELECT id_orden INTO STRICT orden_id FROM public.ordenestrabajo WHERE id_vehiculo=i;
        SELECT coalesce(sum(d.cantidad::numeric*d.precio_unitario),0) INTO cargo FROM public.detalleorden d WHERE d.id_orden=orden_id;
        SELECT coalesce(sum(p.monto),0) INTO pagado FROM public.pagos p WHERE p.id_orden=orden_id;
        SELECT coalesce(sum(e.subtotal),0) INTO total FROM public.ejecucionesorden e WHERE e.id_orden=orden_id;
        IF cargo<>total OR pagado>cargo OR (i<=4 AND cargo<>0) OR (i<=8 AND pagado<>0) THEN
            RAISE EXCEPTION 'Cargos duplicados, anticipos o sobrepago en el caso %.',i;
        END IF;
        IF i BETWEEN 5 AND 7 THEN
            SELECT sum(l.cantidad)-coalesce(sum((SELECT coalesce(sum(e.cantidad),0) FROM public.ejecucionesorden e WHERE e.id_partida=l.id_partida)),0)
            INTO n FROM public.partidaspresupuesto l JOIN public.presupuestos p ON p.id_presupuesto=l.id_presupuesto WHERE p.id_orden=orden_id;
            IF n<>1 THEN RAISE EXCEPTION 'Caso %: debe quedar exactamente un servicio autorizado por ejecutar.',i; END IF;
        END IF;
        IF i>=8 AND EXISTS(SELECT 1 FROM public.partidaspresupuesto l JOIN public.presupuestos p ON p.id_presupuesto=l.id_presupuesto
            WHERE p.id_orden=orden_id AND l.cantidad<>(SELECT coalesce(sum(e.cantidad),0) FROM public.ejecucionesorden e WHERE e.id_partida=l.id_partida)) THEN
            RAISE EXCEPTION 'No se puede cerrar con partidas pendientes sin confirmación.';
        END IF;
        IF i<=8 THEN
            IF NOT EXISTS(SELECT 1 FROM public.ubicacionesvehiculo u WHERE u.id_orden=orden_id AND u.id_vehiculo=i)
                OR EXISTS(SELECT 1 FROM public.operacionesorden op WHERE op.id_orden=orden_id AND op.tipo='entregar')
                OR EXISTS(SELECT 1 FROM public.movimientosvehiculo m WHERE m.id_orden=orden_id AND m.tipo='salida') THEN
                RAISE EXCEPTION 'Caso %: el vehículo debe seguir dentro y sin entrega.',i;
            END IF;
        ELSE
            IF cargo<=0 OR cargo<>pagado OR EXISTS(SELECT 1 FROM public.ubicacionesvehiculo u WHERE u.id_orden=orden_id)
               OR (SELECT count(*) FROM public.movimientosvehiculo m WHERE m.id_orden=orden_id AND m.tipo='salida')<>1
               OR NOT EXISTS(SELECT 1 FROM public.operacionesorden op JOIN public.movimientosvehiculo m ON m.id_movimiento=op.id_salida
                   WHERE op.id_orden=orden_id AND op.tipo='entregar' AND m.id_orden=orden_id AND m.tipo='salida') THEN
                RAISE EXCEPTION 'Caso %: entrega sin liquidación, presencia restante o salida duplicada.',i;
            END IF;
        END IF;
    END LOOP;
    IF NOT EXISTS(SELECT 1 FROM public.ordenestrabajo o JOIN public.operacionesorden op ON op.id_orden=o.id_orden
        WHERE o.id_vehiculo=8 AND o.estado='Terminada' AND op.tipo='terminar') THEN
        RAISE EXCEPTION 'Falta el cierre con auditoría del caso 8.';
    END IF;
    IF EXISTS(SELECT 1 FROM public.ubicacionesvehiculo u JOIN public.areastaller a ON a.id_area=u.id_area
        WHERE NOT a.activo OR (SELECT count(*) FROM public.ubicacionesvehiculo x WHERE x.id_area=a.id_area)>a.capacidad) THEN
        RAISE EXCEPTION 'Área inactiva o capacidad excedida.';
    END IF;
    IF EXISTS(SELECT 1 FROM public.movimientosvehiculo m JOIN public.recepciones r ON r.id_orden=m.id_orden WHERE m.fecha<r.fecha_ingreso)
       OR EXISTS(SELECT 1 FROM public.ejecucionesorden e JOIN public.partidaspresupuesto l ON l.id_partida=e.id_partida
           JOIN public.decisionespresupuesto d ON d.id_presupuesto=l.id_presupuesto WHERE e.fecha<d.fecha)
       OR EXISTS(SELECT 1 FROM public.operacionesorden op WHERE op.tipo='terminar' AND op.fecha<(
           SELECT max(e.fecha) FROM public.ejecucionesorden e WHERE e.id_orden=op.id_orden))
       OR EXISTS(SELECT 1 FROM public.operacionesorden op WHERE op.tipo='entregar' AND op.fecha<(
           SELECT max(c.fecha) FROM public.operacionescobro c WHERE c.id_orden=op.id_orden)) THEN
        RAISE EXCEPTION 'Cronología inconsistente.';
    END IF;
    IF EXISTS(SELECT 1 FROM public.pagos p LEFT JOIN public.registroscobro r ON r.id_pago=p.id_pago
        LEFT JOIN public.operacionescobro c ON c.clave_operacion=r.clave_operacion
        WHERE r.id_registro IS NULL OR c.tipo<>'cobro' OR c.id_orden<>p.id_orden OR r.id_orden<>p.id_orden
        OR (c.solicitud->>'monto')::numeric<>p.monto OR c.solicitud->>'metodo'<>p.metodo) THEN
        RAISE EXCEPTION 'Pago sin libro financiero o con importe distinto.';
    END IF;
    -- Comparación completa de filas protegidas, incluyendo hashes de contraseñas
    -- y asignaciones de permisos. Solo se compara un digest; no se muestra contenido.
    FOREACH tabla IN ARRAY protegidas LOOP
        EXECUTE format('SELECT md5(coalesce(jsonb_agg(to_jsonb(x) ORDER BY to_jsonb(x)::text)::text, ''[]'')) FROM public.%I x',tabla) INTO huella;
        IF huella IS DISTINCT FROM huellas->>tabla THEN
            RAISE EXCEPTION 'Se detectó un cambio inesperado en la tabla protegida %; rollback.',tabla;
        END IF;
    END LOOP;
    RAISE NOTICE 'Etapa 2 validada: 10 órdenes, 2 sin diagnóstico, 2 sin autorización, 3 en reparación, 1 terminada sin entregar y 2 entregadas/liquidadas. Sin refacciones ni cambios de catálogos/usuarios.';
END;
$etapa2$;

SET CONSTRAINTS ALL IMMEDIATE;

-- Resultado 1: 10 filas. Caso = ID del vehículo existente, NO ID de la orden.
-- Casos 1/2: pendiente diagnóstico; 3/4: pendiente autorización;
-- 5/6/7: reparación parcial; 8: terminada con deuda; 9/10: entregadas y saldo 0.
SELECT o.id_vehiculo AS caso,o.id_orden,o.estado AS estado_reparacion,
    CASE WHEN entrega.clave_operacion IS NOT NULL THEN 'Entregada y cobrada'
         WHEN o.estado='Terminada' THEN 'Reparación terminada; pendiente de cobro y entrega'
         WHEN o.estado='En proceso' THEN 'En reparación'
         WHEN p.estado='Pendiente de autorización' THEN 'Pendiente de autorización'
         ELSE 'Pendiente de diagnóstico' END AS fase,
    o.id_mecanico,r.folio,p.version,p.estado AS estado_presupuesto,
    coalesce(c.cargos,0) AS cargos_netos,coalesce(pa.cobrado,0) AS cobrado_neto,
    greatest(coalesce(c.cargos,0)-coalesce(pa.cobrado,0),0) AS saldo_pendiente,
    greatest(coalesce(pa.cobrado,0)-coalesce(c.cargos,0),0) AS saldo_a_favor,
    u.id_area,CASE WHEN u.id_orden IS NOT NULL THEN 'Dentro' ELSE 'Fuera' END AS presencia,
    entrega.fecha AS entregada_en
FROM public.ordenestrabajo o
JOIN public.recepciones r ON r.id_orden=o.id_orden
LEFT JOIN public.presupuestos p ON p.id_orden=o.id_orden
LEFT JOIN public.ubicacionesvehiculo u ON u.id_orden=o.id_orden
LEFT JOIN public.operacionesorden entrega ON entrega.id_orden=o.id_orden AND entrega.tipo='entregar'
LEFT JOIN LATERAL(SELECT sum(d.cantidad::numeric*d.precio_unitario) cargos FROM public.detalleorden d WHERE d.id_orden=o.id_orden)c ON true
LEFT JOIN LATERAL(SELECT sum(pag.monto) cobrado FROM public.pagos pag WHERE pag.id_orden=o.id_orden)pa ON true
WHERE o.motivo LIKE 'ETAPA2 | CASO %'
ORDER BY o.id_vehiculo;

-- Resultado 2: conteos insertados, verificados antes del COMMIT.
SELECT 'citas' AS tabla,10 AS esperados,count(*) AS obtenidos FROM public.citas
UNION ALL
SELECT 'ordenestrabajo' AS tabla,10 AS esperados,count(*) AS obtenidos FROM public.ordenestrabajo
UNION ALL
SELECT 'recepciones' AS tabla,10 AS esperados,count(*) AS obtenidos FROM public.recepciones
UNION ALL
SELECT 'diagnosticos' AS tabla,8 AS esperados,count(*) AS obtenidos FROM public.diagnosticos
UNION ALL
SELECT 'presupuestos' AS tabla,8 AS esperados,count(*) AS obtenidos FROM public.presupuestos
UNION ALL
SELECT 'partidaspresupuesto' AS tabla,16 AS esperados,count(*) AS obtenidos FROM public.partidaspresupuesto
UNION ALL
SELECT 'eventospresupuesto' AS tabla,22 AS esperados,count(*) AS obtenidos FROM public.eventospresupuesto
UNION ALL
SELECT 'decisionespresupuesto' AS tabla,6 AS esperados,count(*) AS obtenidos FROM public.decisionespresupuesto
UNION ALL
SELECT 'ejecucionesorden' AS tabla,9 AS esperados,count(*) AS obtenidos FROM public.ejecucionesorden
UNION ALL
SELECT 'detalleorden' AS tabla,9 AS esperados,count(*) AS obtenidos FROM public.detalleorden
UNION ALL
SELECT 'ubicacionesvehiculo' AS tabla,8 AS esperados,count(*) AS obtenidos FROM public.ubicacionesvehiculo
UNION ALL
SELECT 'movimientosvehiculo' AS tabla,12 AS esperados,count(*) AS obtenidos FROM public.movimientosvehiculo
UNION ALL
SELECT 'operacionesorden' AS tabla,5 AS esperados,count(*) AS obtenidos FROM public.operacionesorden
UNION ALL
SELECT 'pagos' AS tabla,3 AS esperados,count(*) AS obtenidos FROM public.pagos
UNION ALL
SELECT 'operacionescobro' AS tabla,3 AS esperados,count(*) AS obtenidos FROM public.operacionescobro
UNION ALL
SELECT 'registroscobro' AS tabla,3 AS esperados,count(*) AS obtenidos FROM public.registroscobro
ORDER BY tabla;

COMMIT;
