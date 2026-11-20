# Taller Mecánico — Render + Supabase

React/Vite y Django/DRF bajo un dominio HTTPS. Caddy sirve React y `/api` en
`0.0.0.0:$PORT`; Gunicorn escucha solo en loopback. PostgreSQL, sesiones, fotos
privadas y diarios de recuperación residen en Supabase. Render Free no requiere
disco. El arranque no instala esquema, migra datos ni carga semillas.

## Configuración privada

Se conserva `~/.config/taller-demo-supabase/backend.env` fuera de Git (0600,
carpeta 0700). Los accesos vigentes permanecen en `accesos-demo.json`, también
privado. No publicar sus valores, usar `source` ni incluirlos en React o `VITE_*`.
Variables necesarias:

```text
TALLER_DEMO_ENABLED
TALLER_DEMO_ID
DJANGO_SECRET_KEY
DEMO_DB_HOST
DEMO_DB_PORT
DEMO_DB_NAME
DEMO_DB_USER
DEMO_DB_PASSWORD
SUPABASE_URL
SUPABASE_STORAGE_KEY
SUPABASE_STORAGE_BUCKET
```

Conservar la identidad UUID y clave Django existentes. PostgreSQL usa TLS y
conexión directa o pooler **de sesión 5432**. Storage usa el bucket privado y una
Secret key backend (también admite service_role JWT legada). Las fotos se sirven
solo por la API autenticada y con permiso de recepción; no por enlaces públicos.

## Desarrollo

Requiere Python 3.12, Node 24 y PostgreSQL solo para las regresiones aisladas.
Instalar dependencias cuando sea necesario, sin actualizar sus versiones:

```bash
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements-demo.txt
npm --prefix frontend ci
```

El perfil de desarrollo usa **el Supabase configurado**, sin base local ni seed.
Las operaciones desde la interfaz afectan esa base. Ejecutar en dos terminales:

```bash
TALLER_LOCAL_DEVELOPMENT=true \
DJANGO_DEMO_ENV_FILE="$HOME/.config/taller-demo-supabase/backend.env" \
backend/.venv/bin/python backend/manage.py runserver 127.0.0.1:8000 \
  --settings=config.settings_development
```

```bash
npm --prefix frontend run dev -- --host 127.0.0.1
```

Abrir `http://127.0.0.1:5173`. Este perfil permite cookies HTTP solo en desarrollo
loopback, con nombres separados; DEBUG permanece desactivado. En Render se fuerza
`config.settings_render`, HTTPS, cookies Secure/HttpOnly y CSRF del dominio exacto.

## Comprobaciones

```bash
DJANGO_DEMO_ENV_FILE="$HOME/.config/taller-demo-supabase/backend.env" \
  backend/.venv/bin/python backend/manage.py check
backend/.venv/bin/python -B scripts/check_render_config.py
backend/.venv/bin/python -B scripts/check_render_diagnostics.py
npm --prefix frontend run test
npm --prefix frontend run lint
npm --prefix frontend run build
pg_virtualenv -t backend/.venv/bin/python -B scripts/run_regressions.py
```

La suite de regresión crea esquema y fixtures dentro de un clúster aislado y
verifica su directorio efectivo antes de escribir. Rechaza bases existentes;
no necesita ni lee secretos Supabase. Conserva pruebas de stock, compatibilidad,
permisos, cobros, concurrencia, transiciones, fotografías y diario PostgreSQL.
El doble local de Storage existe solo en las pruebas; no en la imagen de Render.

## Despliegue

Repositorio: `https://github.com/IYAP27/taller-mecanico`, rama `main`.
Render: Web Service → Docker → Free. Root Directory vacío, Dockerfile
`deploy/Dockerfile.render`, contexto `.`, Docker Command y Pre-deploy vacíos,
Health Check `/api/auth/sesion/`, sin disco. Configurar las variables privadas
anteriores en Environment; no regenerar identidad/clave ni reinstalar la base.
Omitir `DEMO_DOMAIN` para usar `RENDER_EXTERNAL_HOSTNAME`, o establecer el dominio
HTTPS real sin esquema/puerto/ruta. No configurar rutas privadas WSL en Render.
`PORT` lo proporciona Render. [Documentación de Render](https://render.com/docs/web-services).

```bash
docker build -f deploy/Dockerfile.render -t taller-render:current .
```

Auto-Deploy está en **On Commit**: un push a `main` publica automáticamente.
La cabecera `X-Taller-Revision` expone únicamente `RENDER_GIT_COMMIT` para comprobar
qué revisión atiende las solicitudes. Verificar React, sesión y permisos tras el
push. Render Free puede suspenderse tras inactividad y tardar en despertar.

El arranque valida configuración, identidad y acceso privado, recupera diarios
PostgreSQL y genera estáticos. Un fallo muestra JSON con `stage`, `category` y
nombres de variables, sin valores ni cadenas de conexión. No habilitar DEBUG para
investigar. La recuperación solo elimina objetos sin referencia; conserva diarios
si Storage falla. No ejecutar SQL de limpieza, migraciones ni semillas al desplegar.

`database/schema.sql` describe la base; `changes/001…012` y el baseline conservan
la evolución versionada. `business_schema.sql` se deriva sin datos para pruebas;
se actualiza con `scripts/build_schema.py`, nunca se importa sobre la base vigente.
Mantener Data API desactivada y revisar RLS/grants con `check_demo_access`.
Usuarios y grupos se administran en Django; pertenecer solo a Recepción no concede
permisos financieros. No considerar «Consulta» un rol global de solo lectura.

Respaldar PostgreSQL y el bucket privado por separado. Las seis imágenes locales
antiguas se preservaron fuera de Git en
`~/.config/taller-demo-supabase/media_local_preservada/`; no se borraron fotos del
bucket. Las fotografías privadas se respaldan junto con sus referencias antes de
una publicación y su acceso se comprueba por la API autenticada después de desplegar.

## Citas y recepción — SQL 011

El SQL `database/changes/011_citas_recepcion.sql` se probó en PostgreSQL temporal
y se aplicó a la demo tras comprobar un respaldo recuperable y copiar las fotografías.
Para otra instalación, respaldar PostgreSQL y Storage, revisar y aplicar 011 una sola
vez sobre 001–010 durante una ventana coordinada. No desplegar el código nuevo sobre el esquema
antiguo: requiere las columnas nuevas. El esquema de referencia y su derivado ya incluyen
011; una instalación nueva desde esa referencia no debe volver a aplicarlo. El arranque
sigue sin modificar el esquema. Revisar también RLS y permisos de `eventoscita` (el script
revoca acceso directo a los roles de Data API); no concede permisos financieros.

Las nuevas citas empiezan en Nueva y PostgreSQL genera `CIT-…` desde la identidad,
sin contadores en memoria. Se conserva el estado histórico: Programada se presenta
como Nueva; Atendida sin vínculo se advierte como histórica y no se recibe nuevamente.
No se inventan recepciones ni eventos históricos. El avance de citas vinculadas se deriva
de su orden y entrega. Una orden cancelada que después se entrega aparece Concluida,
con explicación de que la orden fue cancelada. Cancelar una cita no cancela una orden.

El CRUD de citas conserva su acceso autenticado anterior; los detalles con contacto e
historial requieren `view_recepciones`. Recibir requiere `view_recepciones` y
`add_recepciones`; los permisos de cobros se conservan separados. El historial no expone
fotos por nuevas rutas. Las citas recibidas no se editan ni se eliminan. La cancelación
explícita exige motivo y registra usuario/fecha. Para recepción desde cita se exige una
clave UUID de operación, se bloquea la cita y se conserva una huella de datos y fotos:
reintentos idénticos recuperan el resultado y solicitudes distintas no crean duplicados.
La clave se conserva mientras el formulario permanezca abierto; si se recarga o se cierra
tras un resultado incierto, consultar la cita/orden antes de volver a intentar.

Comprobaciones adicionales (clústeres temporales separados; nunca Supabase):

```bash
pg_virtualenv -t backend/.venv/bin/python -B scripts/check_citas_sql.py
pg_virtualenv -t backend/.venv/bin/python -B scripts/check_citas.py
```

## RFC y serie del motor — SQL 012

SQL `012_rfc_serie_motor.sql`: agrega `clientes.rfc` (opcional, sin unicidad) y
`vehiculos.numero_serie_motor` (opcional, texto de hasta 100 caracteres).
Los registros históricos quedan con NULL, sin valores inventados. El RFC acepta
formato de persona física o moral, se recorta y convierte a mayúsculas en la API;
PostgreSQL protege formato y normalización. Se permiten RFC genéricos compartidos.
**Validar formato no verifica inscripción ante el SAT**; no se implementa facturación.
La serie del motor no es el VIN ni la motorización, no exige 17 caracteres y puede
borrarse al editar. El detalle de Citas expone estos campos solo con su permiso
existente de consulta de recepción.

Orden antes de desplegar sobre una instalación 001–010: respaldar, revisar y aplicar
**011_citas_recepcion.sql → 012_rfc_serie_motor.sql**, una sola vez y de forma
coordinada con el despliegue. Si 011 ya se aplicó, solo falta 012. Ambos se aplicaron
a la demo tras comprobar la restauración aislada del respaldo; no se reinstaló la base. `schema.sql` y `business_schema.sql` ya incluyen ambos;
no volver a aplicar 011/012 a una instalación nueva creada desde esas referencias.
El arranque conserva su comportamiento sin migraciones ni semillas automáticas.
La carga hasta el mínimo de 50 clientes y 50 vehículos se realiza manualmente con
`completar_demo`, después de verificar el despliegue. No crea operaciones del taller.

```bash
pg_virtualenv -t backend/.venv/bin/python -B scripts/check_identificacion_sql.py
pg_virtualenv -t backend/.venv/bin/python -B scripts/check_identificacion.py
```

## Completar el mínimo de clientes y vehículos — carga manual

`completar_demo` reutiliza la identidad `taller_demo_entorno`/`TALLER_DEMO_ID` y
exige columnas de SQL 011 y 012. Su modo predeterminado es **simulación de solo
lectura**: muestra exclusivamente conteos actuales, faltantes y previstos.
La escritura exige `--aplicar`, verifica de nuevo la identidad y bloquea ambas
tablas durante una sola transacción. Si otra operación mantiene los bloqueos,
tras diez segundos falla sin confirmar inserciones; se puede reintentar.

Cuenta **todos** los clientes y vehículos existentes y añade solo lo que falte
para llegar a 50 en cada tabla. Repetirlo, incluso simultáneamente, no vuelve a
crear los faltantes ya cubiertos. No sobrescribe registros, no elimina datos ni
reinicia identificadores. Usa nombres `DEMO FICTICIO`, teléfono `NO CONTACTAR`,
correos `@example.invalid`, placas `DEMO-…` únicas y RFC/serie del motor vacíos.
Algunos propietarios tienen varios vehículos; no crea un cliente adicional por
cada vehículo si ya se alcanzó el mínimo. No cambia usuarios, permisos, migraciones,
la marca de semillas anterior, citas, órdenes, compras, pagos ni inventario.
Los datos son una carga manual de demostración, nunca una tarea de arranque.

**Procedimiento de publicación y futuras actualizaciones:**

1. Obtener y comprobar un respaldo recuperable de PostgreSQL y otro de Storage privado.
2. Revisar la versión efectiva del esquema. Aplicar **011** si falta y después **012**
   si falta, una sola vez. No reaplicarlos si se instaló el esquema de referencia actual.
3. Desplegar y comprobar el código compatible, conservando identidad y secretos del backend.
4. Ejecutar la simulación, revisar los conteos y, cuando se autorice, aplicar la carga.
5. Repetir la simulación: ambos faltantes deben ser cero. Comprobar las búsquedas,
   páginas y selectores; no hace falta crear citas u órdenes para cargar estos datos.

Desde la raíz del proyecto, usando la configuración privada vigente **solo cuando
se autorice la ejecución posterior en la demo**:

```bash
DJANGO_DEMO_ENV_FILE="$HOME/.config/taller-demo-supabase/backend.env" \
  backend/.venv/bin/python backend/manage.py completar_demo --simular --settings=config.settings_render

DJANGO_DEMO_ENV_FILE="$HOME/.config/taller-demo-supabase/backend.env" \
  backend/.venv/bin/python backend/manage.py completar_demo --aplicar --settings=config.settings_render

DJANGO_DEMO_ENV_FILE="$HOME/.config/taller-demo-supabase/backend.env" \
  backend/.venv/bin/python backend/manage.py completar_demo --simular --settings=config.settings_render
```

Dentro de un contenedor que ya tenga las variables privadas del backend, el
comando equivalente es `python /app/backend/manage.py completar_demo --simular`
y, tras revisar el resultado, `python /app/backend/manage.py completar_demo --aplicar`.
La simulación es una fotografía de los conteos; al aplicar se recalculan bajo bloqueo.
No imprimir el archivo privado ni pasar contraseñas o claves como argumentos.

Regresión exclusivamente temporal:

```bash
pg_virtualenv -t backend/.venv/bin/python -B scripts/check_completar_demo.py
```

## Interfaz consolidada y publicación

Los listados principales abren sus formularios mediante botones y conservan la
captura si falla una petición. Al abrir alta, edición o detalle, el foco se dirige
a su encabezado sin un segundo salto y respetando movimiento reducido. Se conservan
las altas encadenadas recepción → vehículo → cliente y la fotografía seleccionada.

Búsqueda y filtros se aplican a toda la colección autorizada antes de paginar
(10/25/50). Los selectores siguen recibiendo todos los registros. Actualizar conserva
filtros, página válida, formularios y fotos. La paginación es local; la API no cambia
su contrato de colecciones completas ni el buscador global.

La publicación de SQL 011/012 usa cambios aditivos compatibles con el código
anterior y un bloqueo transaccional breve de las tablas afectadas, con límites
de espera. Se comprueba que los registros anteriores sigan intactos. El nuevo
trigger no concede ejecución a PUBLIC ni a roles de Data API. Nunca ejecutar el
esquema completo sobre la demo existente ni revertir eliminando columnas/datos.

Los respaldos privados quedan fuera de Git. Se verificó recuperación en PostgreSQL
17 aislado comparando conteos y huellas con orden binario independiente del locale,
y se copiaron los objetos de Storage referenciados por las fotografías. El dump
conserva ACL; la restauración local omite propietarios/ACL de Supabase y compara
datos y restricciones. En una recuperación real se deben revisar roles, ACL y RLS.
