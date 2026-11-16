# Taller Mecánico en Render Free, sin disco persistente

Un solo **Web Service / Docker / Free** sirve React y `/api` en el mismo dominio
HTTPS. PostgreSQL, sesiones, referencias de fotos y diarios de limpieza viven en
el proyecto Supabase ya instalado; los objetos siguen en el bucket privado
`recepciones`. No se reinstala la base ni se carga semilla al arrancar.

Render Free no permite discos persistentes y pierde los archivos locales al
recrear la instancia; se suspende tras 15 minutos sin tráfico y el siguiente
acceso puede tardar. No se garantiza servicio continuo ni disponibilidad para
un taller en producción. [Condiciones de Render Free](https://render.com/docs/free).

## Cambios en el formulario de Render

| Campo | Configuración |
| --- | --- |
| Tipo | Web Service |
| Runtime | Docker |
| Instance Type | **Free** |
| Rama | `main`, con la actualización de Render Free |
| Root Directory | Vacío: raíz del repositorio |
| Dockerfile Path | `deploy/Dockerfile.render` |
| Docker Build Context | `.` |
| Docker Command | Vacío: usar el CMD de la imagen |
| Pre-deploy Command | Vacío |
| Health Check Path | `/api/auth/sesion/` |
| Disks | **Ninguno** |

En **Environment**:

- **Eliminar `DEMO_PRIVATE_ROOT`** si apuntaba a `/var/data/taller/private_media`.
  El perfil Render fija sus temporales en `/tmp/taller-recepciones`; no se necesita
  configurar una ruta local ni montar un volumen.
- Omitir `DEMO_STATIC_ROOT`, `DJANGO_DEMO_ENV_FILE` y cualquier configuración de
  la demo WSL. Los estáticos se generan dentro del contenedor.
- Omitir `DEMO_DOMAIN` para usar automáticamente `RENDER_EXTERNAL_HOSTNAME`. Si se
  usa dominio propio, establecer exactamente ese nombre, sin esquema ni puerto.
  No reutilizar `render.taller.localhost` en el alojamiento.
- Mantener **sin cambiar sus valores** las variables siguientes de la demo:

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

`PORT` y `RENDER_EXTERNAL_HOSTNAME` los proporciona Render; no son secretos.
No configurar claves en React ni `VITE_*`. La plantilla versionada es
`deploy/render.env.example` y no contiene credenciales. Usar PostgreSQL directo
con IPv6 o pooler de **sesión en 5432**, TLS requerido; no pooler transaccional.
Mantener el bucket privado y la clave backend exclusivamente en Environment.

## Actualización única de la demo existente: SQL 010

El SQL nuevo `database/changes/010_diario_fotos_postgresql.sql` crea solamente
`operacionesarchivosrecepcion`, con RLS, sin grants para PUBLIC ni roles de Data
API. El modelo continúa con `managed=False`. No modifica recepciones, fotos,
clientes, inventario, órdenes, cargos ni pagos anteriores.

Ya se aplicó a la demo Supabase configurada, tras verificar su identidad.
**No repetirlo**; si la tabla ya existe el comando se detiene sin reaplicarlo.
Para otra demo identificada que aún no tenga esta actualización, desde la raíz:

```bash
DJANGO_DEMO_ENV_FILE="$HOME/.config/taller-demo-supabase/backend.env" \
  backend/.venv/bin/python -B backend/manage.py apply_render_free \
  --settings=config.settings_render
```

Alternativa con la imagen construida y un archivo privado compatible con
`docker --env-file` (sin comillas de formato dotenv en los valores):

```bash
docker run --rm --env-file /ruta/privada/backend.docker.env \
  taller-render:free python manage.py apply_render_free --settings=config.settings_render
```

La identidad UUID y base efectiva se comprueban antes de escribir y toda la
actualización es transaccional. No usar el editor SQL sin verificar el destino.
No ejecutar `bootstrap_demo`, `migrate`, dumps, SQL 001–009 ni `seed_demo_data`
sobre la demo existente. `schema.sql` y `demo_schema.sql` ahora ya incluyen
001–010; una instalación completamente nueva usa solo el instalador documentado,
sin aplicar los SQL incrementales encima.

## Diario durable y recuperación

Antes de subir fotos, la recepción adquiere el bloqueo transaccional 74202.
Registra operación, UUID del entorno, token de bloqueo y claves relativas de
Storage en una **conexión PostgreSQL independiente y confirmada**. No guarda
imágenes, credenciales, URLs firmadas ni nombres de personas en el diario.
Así, el diario sobrevive aunque la transacción principal revierta o se mate el
contenedor. Si no puede confirmarse, no comienza la subida.

Después del commit se retira el diario. Si hay fallo, se intenta compensar. La
recuperación bloquea el registro, verifica el entorno y prueba el bloqueo de la
recepción: omite cargas activas, conserva fotos con referencia PostgreSQL y
elimina únicamente objetos sin referencia. Retira el diario solo cuando todas
las eliminaciones finalizan; un error conserva el registro para reintentar.
Varias recuperaciones se serializan por registro. Una foto ya inexistente no
convierte un reintento en error.

El arranque ejecuta `check`, `check_demo_access`, `check_demo_storage`,
`cleanup_recepcion_files` y `collectstatic`; **nunca instala el esquema**.
Un error de configuración detiene el arranque. Las limpiezas que fallen quedan
pendientes en PostgreSQL y se reintentan en el siguiente arranque o con:

```bash
docker run --rm --env-file /ruta/privada/backend.docker.env \
  taller-render:free python manage.py cleanup_recepcion_files --settings=config.settings_render
```

Render Free no requiere acceso Shell para esta recuperación: puede ejecutarse
localmente con la misma configuración privada o al recrear el servicio. El
comando puede borrar objetos huérfanos; no borra fotos que tengan referencia.
Mantener una instancia de demo. Si la aplicación está suspendida no hay un
proceso de limpieza en segundo plano; el diario permanece para el próximo inicio.

El modo local anterior con almacenamiento de fotos en archivos mantiene su
diario de archivos. Antes de retirar un volumen de una instalación antigua,
recuperar sus `.json` pendientes con la configuración antigua. No borrar un
volumen con diarios sin revisar. El ensayo anterior no tenía diarios pendientes;
su volumen se conservó y no se necesitó importar ninguno.

Solo los archivos temporales de una solicitud usan `/tmp` y los objetos validados
se procesan en memoria. El contenedor no necesita conservar archivos para volver
a abrir una foto. Respaldar PostgreSQL (incluye diarios) y Storage por separado.

## Imagen y HTTPS

```bash
docker build -f deploy/Dockerfile.render -t taller-render:free .
```

Caddy escucha en `0.0.0.0:$PORT` y sirve React y `/api`; Gunicorn escucha en
`127.0.0.1:8000`. Render termina TLS. Caddy reconstruye el encabezado HTTPS antes
de enviarlo a Django. `DEBUG=False`, cookies `__Host-` Secure/HttpOnly/Lax, hosts
exactos y CSRF HTTPS permanecen activos. No se publica el puerto interno 8000.
La imagen arranca directamente como UID 10001 con HOME correcto, sin inicializar
ni cambiar permisos de un disco. Gunicorn usa un worker/un hilo para limitar
concurrencia y memoria en esta demo Free; las solicitudes largas se atienden en
serie y no se ha realizado una prueba de carga.

[Servicios web de Render](https://render.com/docs/web-services),
[Docker en Render](https://render.com/docs/docker).

## Protección de Supabase

`check_demo_access` comprueba identidad, RLS y ausencia de privilegios efectivos
de `anon`, `authenticated` y `service_role` sobre tablas, funciones y secuencias
de `public`, incluido el diario. No cambia grants automáticamente. Comprobar en
el panel que Data API y la exposición automática de tablas estén desactivadas;
la auditoría SQL no certifica esas opciones del panel. Storage sigue habilitado
con bucket privado y Django comprueba permisos antes de devolver los bytes.

## Pruebas y comprobación en pantalla

La prueba de contenedores usa la imagen **sin ningún volumen ni bind mount** en
la aplicación, con el proxy TLS local del ensayo anterior, fuera del contenedor
para simular Render. El proxy conserva solo su CA local y no datos de la app.
URL local: **https://render.taller.localhost**. El certificado de la CA del proxy
está en `~/.config/taller-demo-supabase/render-image-test/caddy-root.crt`; las
credenciales permanecen en la carpeta privada y nunca se imprimen.

```bash
backend/.venv/bin/python -B scripts/check_render_config.py
# Requiere proxy y configuración privados del ensayo de contenedores anterior.
# Crea UN vehículo y UNA recepción ficticios por ejecución; reemplaza solo
# el contenedor de prueba y simula un corte. No ejecutar en el alojamiento.
backend/.venv/bin/python -B scripts/check_render_free_container.py
```

Resultados verificados:

- Imagen final construida y arrancada con **cero volúmenes y bind mounts** en la
  aplicación; 24 comprobaciones HTTPS reales aprobadas.
- Login CSRF, carga de foto privada, consulta, 403 sin permisos/sesión y persistencia
  de sesión y fotos al matar/recrear el contenedor.
- Diario confirmado sobrevive al rollback; un fallo de Storage no pierde la
  limpieza. La recuperación omite cargas activas, elimina la huérfana y conserva
  la foto de la orden 3. El diario queda retirado después de recuperar.
- Dos ensayos crearon únicamente datos ficticios: vehículos nuevos del cliente
  demo y recepciones/órdenes **4 y 5**. No se alteraron sus órdenes anteriores.
- Ocho pruebas de configuración, 34 comprobaciones de instalación/flujo en
  PostgreSQL desechable y regresiones específicas del diario aprobadas; estas
  últimas incluyen rutas, entorno y dos recuperaciones simultáneas del mismo
  registro (una sola eliminación). Django check y ESLint correctos. React se
  incluye compilado en la imagen; no se cambiaron sus componentes en esta etapa.
- El arranque auditó RLS/grants en las 48 tablas de la demo y el bucket privado.
  La base original y `.env.pruebas` no se modificaron.
- Reporte local fuera de Git:
  `~/.config/taller-demo-supabase/render-image-test/verificacion-free.json`.

Regresión del diario sin Supabase:

```bash
pg_virtualenv -t backend/.venv/bin/python -B scripts/check_recepcion_journal_db.py
```

Los contenedores locales quedan activos; para detenerlos conservando los datos
remotos:

```bash
docker stop taller-render-tls-prueba taller-render-prueba
```

Desde el navegador:
entrar como Recepción, abrir la recepción ficticia del ensayo, consultar su foto,
recargar y volver a iniciar sesión. Comprobar también la foto anterior de la
orden 3 y el rechazo 403 con Consulta o sin sesión. Repetir desde otro dispositivo
cuando esté publicado en Render y revisar escritorio y 390 px.

Antes de publicar: revisar esta actualización de `main` en GitHub, seleccionar Free
sin disco y actualizar Environment según esta guía. No se ha creado ni modificado
un servicio Render. Siguen pendientes HTTPS real del alojamiento, suspensión y
reactivación Free y la revisión visual. No se presenta esta demo como producción.

## Diagnóstico seguro de un arranque fallido

El mensaje antiguo `Falló check ... Detalles omitidos` se generaba en
`deploy/start-render.py` al fallar `manage.py check --settings=config.settings_render`.
Ese comando carga configuración y revisa Django, antes de las comprobaciones
explícitas de la identidad de PostgreSQL y del bucket. Por tanto, ese mensaje
por sí solo no confirmaba un problema de permisos de Supabase.

Cada etapa ahora se ejecuta mediante `deploy/render-command.py`, que captura la
salida interna y devuelve exclusivamente un JSON controlado. No registra valores,
excepciones completas, tracebacks ni cadenas de conexión. Ejemplo de fallo
reproducido al omitir una variable (no identifica la causa del primer despliegue):

```json
{"stage":"check","status":"error","category":"CONFIG_MISSING","variables":["DJANGO_SECRET_KEY"]}
```

| Categoría | Qué revisar en Environment, sin compartir sus valores |
| --- | --- |
| `CONFIG_MISSING` | Copiar la variable nombrada desde la configuración privada existente; no dejarla vacía |
| `CONFIG_WEAK` | Reutilizar el `DJANGO_SECRET_KEY` existente, con al menos 50 caracteres; no generar otro para resolver el fallo |
| `CONFIG_INVALID` | Formato de la variable nombrada: UUID, dominio sin esquema/ruta, activación explícita o puerto de sesión |
| `CONFIG_UNSAFE_TARGET` | Se seleccionó una base local de pruebas; no debe usarse en Render |
| `DJANGO_SYSTEM_CHECK` | Revisar los códigos de Django listados en `check_ids` |
| `DATABASE_DNS`, `DATABASE_NETWORK`, `DATABASE_TIMEOUT` | Endpoint y conectividad de PostgreSQL; si no hay IPv6, usar el pooler de sesión 5432 del mismo proyecto |
| `DATABASE_AUTH` | Usuario/contraseña PostgreSQL, no la API key de Storage |
| `DATABASE_TLS` | Conexión TLS/certificados, sin desactivar SSL |
| `DEMO_IDENTITY_OR_PERMISSION` | UUID estable y destino de la demo ya instalada; no regenerar identidad ni reinstalar |
| `COMMAND_CHECK_FAILED` | Revisar la etapa (`check_demo_access` o `check_demo_storage`); la auditoría o bucket no pasó |
| `DIAGNOSTIC_UNAVAILABLE`, `UNEXPECTED_ERROR`, `DEPENDENCY_MISSING` | Revisar imagen y etapa; no activar DEBUG ni volcar el entorno para investigar |

`DEMO_DOMAIN` vacío **o con espacios** usa `RENDER_EXTERNAL_HOSTNAME`. Antes, una
cadena con espacios impedía ese fallback; se corrigió sin aceptar dominios con
esquema o rutas. Si falta también el hostname de Render, el diagnóstico indica
`DEMO_DOMAIN`; se puede configurar el dominio público explícitamente.

Se reprodujo el arranque sin volumen con el hostname público
`taller-mecanico-etzt.onrender.com`, sin `DEMO_DOMAIN`, usando solo las variables
privadas documentadas y `RENDER_EXTERNAL_HOSTNAME`. La imagen anterior ya
arrancaba con esa configuración completa. No se tiene acceso al Environment ni
al error original detallado de Render: **la causa exacta del primer despliegue
sigue sin confirmar**. El diagnóstico nuevo permitirá identificarla en sus logs.

La imagen nueva pasó 20 comprobaciones HTTPS reales con ese dominio simulado
localmente: arranque completo sin volumen, hosts/CSRF correctos, React, login,
foto existente de la orden 3 y 403 sin permiso. No se crearon registros del
taller ni se reaplicó SQL. El diagnóstico de variable omitida también se probó
ejecutando el CMD completo del contenedor; regresó código 1 y JSON seguro.
Reporte privado: `~/.config/taller-demo-supabase/verificacion-render-public.json`.

Pruebas de regresión, sin red ni base de datos (6 pruebas nuevas y 8 existentes):

```bash
backend/.venv/bin/python -B scripts/check_render_diagnostics.py
backend/.venv/bin/python -B scripts/check_render_config.py
```

Cubren variables ausentes e inválidas, dominio público automático y con espacios,
clasificación de fallos y ausencia de valores privados en stdout/stderr. La prueba
HTTPS de la imagen utiliza resolución local explícita y CA de prueba para el
hostname público; no modifica DNS/hosts ni el servicio de Render. No reinstala ni
reaplica SQL 010. Después del push, desplegar el último commit de `main` y revisar
el JSON de la primera etapa que falle. No enviar capturas de Environment con valores.
