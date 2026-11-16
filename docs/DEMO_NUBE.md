# Demo en la nube: preparación para revisar antes de publicar

Para Render como **un único servicio**, seguir [docs/RENDER.md](RENDER.md).
Ese perfil reutiliza el Supabase ya inicializado: no repetir el instalador ni la
semilla descritos abajo. Los Dockerfiles y Compose de esta guía siguen siendo
la alternativa con dos contenedores y Caddy gestionando su propio HTTPS.

No se creó ningún proyecto de Supabase, bucket ni alojamiento. Los comandos de
publicación de esta guía se ejecutan después de revisar la configuración y
completar las variables privadas. La base original y `.env.pruebas` se conservan.
Esta es una demo con datos ficticios, no una declaración de aptitud para datos
reales de clientes o una instalación de producción con varios talleres.

## Arquitectura y configuración

Se propone un servidor con Docker Compose v2, DNS propio y puertos 80/443:

- Caddy sirve React y los estáticos de Django, obtiene HTTPS y envía `/api/` y
  `/admin/` a Gunicorn por una red interna. Gunicorn no publica su puerto al host.
- React conserva las peticiones relativas `/api/...`; no lleva claves Supabase,
  URL de base, variables `VITE_*` con secretos ni configuración CORS adicional.
  Vite es solo desarrollo/compilación; no se publica `npm run dev` ni preview.
- Django usa `config.settings_demo` y `config.wsgi_demo`. No importa el archivo
  local ignorado `settings.py`, ni lee `.env` o `.env.pruebas`. El arranque local
  documentado con `config.settings_test` permanece igual.
- PostgreSQL y fotos residen en un proyecto Supabase NUEVO y dedicado. No se
  restaura el respaldo real ni se exportan usuarios, clientes, pagos o fotos reales.

`backend/.env.demo.example` es la plantilla sin credenciales. Crear el archivo
real **fuera del repositorio**, con directorio 0700 y archivo 0600, o usar el
gestor de secretos del alojamiento. No subirlo como archivo estático ni incluirlo
en la imagen. No pegar sus valores en terminal compartida, tickets o capturas.
Completarlo con un editor seguro; no usar `source` con datos de conexión.

| Variable | Configuración requerida |
| --- | --- |
| `TALLER_DEMO_ENABLED` | `true`, aceptación explícita del entorno independiente |
| `TALLER_DEMO_ID` | UUID aleatorio nuevo y estable para esta base; no cambiarlo al reiniciar |
| `DEMO_DOMAIN` | Dominio real sin `https://`, puerto ni ruta |
| `DJANGO_SECRET_KEY` | Secreto aleatorio estable de al menos 50 caracteres, distinto del local |
| `DEMO_DB_HOST/PORT/NAME/USER/PASSWORD` | Conexión del proyecto nuevo; nombre suele ser `postgres` |
| `SUPABASE_URL` | Origen HTTPS del proyecto, sin `/storage/v1` ni rutas |
| `SUPABASE_STORAGE_KEY` | Secret key **sb_secret_…**, exclusivamente en backend; admite service_role JWT legada si es necesario |
| `SUPABASE_STORAGE_BUCKET` | Nombre del bucket privado nuevo |

La clave de sesión estable y el UUID deben conservarse entre reinicios.
`DEBUG=False` es fijo. Las cookies tienen prefijo `__Host-`, Secure, HttpOnly,
SameSite=Lax, sin dominio compartido y sesión de ocho horas. La API entrega el
token CSRF; React no necesita leer la cookie. CSRF acepta únicamente el origen
HTTPS configurado. Hay redirección a HTTPS y HSTS de una hora, sin precarga
permanente (`security.W021` esperado en `check --deploy`). No se incluye el dominio
de una demo temporal en la lista de precarga del navegador.

Solo Caddy debe alcanzar Gunicorn. Si se adapta a otro alojamiento, su proxy
debe eliminar los encabezados de reenvío del visitante y reconstruir
`X-Forwarded-Proto`; de lo contrario no activar esa confianza. Ajustar red,
dominio, límites y TLS antes de exponer el servicio. Ver
[checklist de Django](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/)
y [encabezados del proxy de Caddy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy#defaults).

## Proyecto y base nueva de Supabase

1. Crear un proyecto exclusivo para la demo y confirmar que `public` no contiene
   tablas de aplicación. La existencia de esquemas internos de Supabase es normal;
   el instalador no los toca. No usar el proyecto original, una copia con datos
   personales ni una base donde ya existan tablas de Django.
2. Desactivar **Data API** para este proyecto antes de instalar: Django usa una
   conexión PostgreSQL directa, no PostgREST ni Supabase Auth. No exponer `public`
   mediante REST/GraphQL. Mantener también desactivada la exposición automática de
   nuevas tablas. La API Storage se utiliza por separado. Véase
   [desactivar Data API](https://supabase.com/docs/guides/api/securing-your-api#disable-the-data-api).
3. Obtener la conexión desde Connect. Usar conexión directa con IPv6 disponible
   o pooler compartido **de sesión, puerto 5432** para un host IPv4. Este perfil
   no acepta el pooler transaccional 6543. PostgreSQL exige TLS (`sslmode=require`),
   se desactivan prepared statements y cursores de servidor para simplificar la
   operación. Revisar límites de conexiones del plan para dos workers/dos threads.
   Ver [conexiones de Supabase](https://supabase.com/docs/guides/database/connecting-to-postgres).
4. El usuario SQL debe poder crear las tablas, funciones, índices, triggers y
   permisos iniciales y ser propietario de los objetos de la aplicación. No se
   usa la clave de API como contraseña PostgreSQL. Para esta demo aislada se puede
   usar el propietario del proyecto; separar un rol de ejecución de menor
   privilegio requiere revisión posterior de grants y RLS.

### Orden del esquema: elegir una sola ruta

La revisión actual de `database/schema.sql` contiene **47 tablas, cinco funciones,
cuatro triggers, cero vistas y ningún registro**. Ya incorpora SQL **001 a 010**,
incluidos clientes, recepción, ubicaciones, compatibilidad, presupuestos,
ejecuciones, ajustes, cobros y ciclo de la orden. También contiene diez tablas
`auth_*`/`django_*`, pero no sus registros de migraciones ni permisos.

**No importar ese dump completo y después ejecutar `migrate`:** las tablas ya
existirían sin historial. Tampoco usar `--fake` o `--fake-initial` para ocultarlo.
**No importar el esquema actual y luego los SQL 001–010:** duplicaría columnas,
tablas y restricciones. `schema_baseline.sql` y `changes/001…009` son la ruta
histórica para actualizar instalaciones antiguas, no la instalación nueva.
El SQL 010 incorpora el diario PostgreSQL usado por Render Free; no repetirlo
cuando ya esté incluido en el esquema instalado. Ver su guía para la demo existente.

La ruta preparada para la nueva demo es `bootstrap_demo`:

1. Verifica la conexión efectiva y rechaza cualquier tabla, vista, secuencia o función
   existente en `public`, antes de escribir.
2. Crea una identidad de entorno (`taller_demo_entorno`) con el UUID configurado.
   Las operaciones del taller comprueban esta identidad además del nombre de DB;
   esto permite usar `postgres` sin depender del nombre de `.env.pruebas`.
3. Ejecuta migraciones **reales** de Django (`auth`, `admin`, `contenttypes`,
   `sessions`) para crear tablas e historial.
4. Importa `database/demo_schema.sql`: derivación verificable de `schema.sql`,
   con **37 tablas de negocio**, mismas funciones, índices, constraints y
   triggers, conservando las FK hacia `auth_user` y sin crear tablas de Django.
5. Crea content types/permisos de los modelos `managed=False` usando el registro
   actual y los permisos financieros explícitos que los dumps sin datos no traen.
   Crea grupos, sin asignar usuarios automáticamente.
6. Habilita RLS sin políticas públicas y revoca acceso a tablas, secuencias y
   funciones de `PUBLIC`, `anon`, `authenticated` y `service_role` (si existen).
   Django usa el propietario SQL, no esos roles API; no se usa FORCE RLS.

Todo ocurre dentro de una transacción. Una segunda instalación se rechaza; no
hay DROP, limpieza ni sobrescritura para hacerla pasar. El instalador verifica
que el DDL derivado siga coincidiendo byte a byte con la generación actual.
`managed=False` permanece en todos los modelos del negocio.

Para regenerar/revisar el DDL cuando cambie la referencia, sin conexión:

```bash
backend/.venv/bin/python -B scripts/build_demo_schema.py
git diff -- database/demo_schema.sql
```

No regenerarlo durante un despliegue como sustituto de revisión. Las futuras
actualizaciones de una demo ya instalada necesitarán un plan SQL incremental y
respaldo; `bootstrap_demo` no es un comando de actualización.

## Fotografías privadas

Crear manualmente el bucket indicado en el proyecto nuevo:

- **Public desactivado**, límite por archivo 5 MiB; MIME JPEG, PNG y WebP.
- Sin políticas que concedan lectura, escritura o listado a `anon` o
  `authenticated`. Las cuentas de esta aplicación son sesiones Django, no
  usuarios de Supabase Auth.
- La secret key permanece únicamente en Django y permite al backend
  operar en Storage. No usarla en React, una variable `VITE_*`, URL o log.

Las claves nuevas se envían mediante `apikey`, sin tratarlas como JWT en
`Authorization: Bearer`. Para una service_role JWT legada se conserva también
Bearer. Ambas resuelven al rol elevado del backend; no usar claves publishable
o anon para esta integración. Ver [API keys de Supabase](https://supabase.com/docs/guides/getting-started/api-keys).

`SupabasePrivateStorage` usa REST autenticado y la abstracción Storage de Django.
Conserva claves relativas `recepciones/<id>/<uuid>.<ext>`, no URLs temporales ni
rutas absolutas. No permite URL pública/firmada, nombres arbitrarios, renombrado
silencioso o sobrescritura (`x-upsert=false`). Comprueba que el bucket sea privado
antes de guardar/leer. Las imágenes siguen validándose/decodificándose en Django.

La consulta sigue siendo `/api/recepciones/<id>/fotos/<id>/contenido/`: exige
sesión y permiso `view_recepciones` **antes** de abrir Storage, y transmite los
bytes sin redirigir al visitante a Supabase. La respuesta lleva `private,
no-store`. Un archivo inexistente devuelve 404 y una indisponibilidad de Storage
devuelve 503; no se oculta una carga incompleta como recepción exitosa.
Ver [descargas privadas](https://supabase.com/docs/guides/storage/serving/downloads#private-buckets)
y [creación de buckets](https://supabase.com/docs/guides/storage/buckets/creating-buckets).

PostgreSQL y Storage no comparten transacción. El diario durable existente se
mantiene en el volumen `demo_journal`: permite compensar subidas fallidas y
recuperar cargas interrumpidas sin borrar fotos con referencia. No quitar ese
volumen; usar inicialmente **una sola instancia backend**, aunque tenga varios
workers. Antes de escalar a hosts distintos se necesita un diario compartido.

Programar y revisar la recuperación (sin borrar manualmente objetos):

```bash
docker compose -f compose.demo.yaml exec backend python manage.py cleanup_recepcion_files --settings=config.settings_demo
```

## Publicación: comandos preparados, todavía no ejecutados

En el alojamiento, con Docker Compose v2 instalado y DNS listo, revisar ambos
Dockerfiles, `deploy/Caddyfile` y `compose.demo.yaml`. Crear el archivo privado
siguiendo el formato env_file de Compose; conservar literalmente caracteres
especiales de las contraseñas. No versionarlo ni mostrar `docker compose config`
con secretos expandidos.

```bash
# Variables no secretas para localizar el archivo y seleccionar el dominio.
export DEMO_ENV_FILE=/ruta/privada/taller-demo.env
export DEMO_DOMAIN=demo.tu-dominio.example

docker compose -f compose.demo.yaml build
docker compose -f compose.demo.yaml run --rm backend python manage.py check --deploy --settings=config.settings_demo
docker compose -f compose.demo.yaml run --rm backend python manage.py bootstrap_demo --settings=config.settings_demo
docker compose -f compose.demo.yaml run --rm backend python manage.py seed_demo_data --settings=config.settings_demo
docker compose -f compose.demo.yaml run --rm backend python manage.py check_demo_storage --settings=config.settings_demo
```

El dominio exportado debe coincidir con `DEMO_DOMAIN` del archivo privado. La
semilla es explícita e idempotente: cliente/vehículos ficticios, mecánico, dos
áreas ficticias, servicio, pieza declarada universal y compra de cinco unidades.
No inventa órdenes recibidas, trabajos, autorizaciones, pagos ni entregas.

Crear cuentas con contraseñas distintas mediante entrada oculta, sin argumentos
de contraseña, staff ni superusuario:

```bash
docker compose -f compose.demo.yaml run --rm backend python manage.py create_demo_user --username demo_recepcion --rol recepcion --settings=config.settings_demo
docker compose -f compose.demo.yaml run --rm backend python manage.py create_demo_user --username demo_cobros --rol cobros --settings=config.settings_demo
docker compose -f compose.demo.yaml run --rm backend python manage.py create_demo_user --username demo_consulta --rol consulta --settings=config.settings_demo
```

| Cuenta | Accesos explícitos |
| --- | --- |
| Recepción | Consultar/registrar recepción y fotos; permisos operativos existentes, sin cobros |
| Cobros demo | `view_pagos` y `add_pagos`; sin fotos, recepción, anulaciones ni reembolsos |
| Consulta | Sin permisos adicionales; no fotos ni operaciones financieras |

**Consulta no es un rol global de solo lectura**: las APIs básicas antiguas de
clientes, vehículos y catálogos todavía permiten CRUD a cuentas autenticadas.
Este cambio conserva esa política. No dar estas cuentas a público no confiable
ni cargar datos reales. Revisar permisos de esos CRUD y protección contra abuso
del login con el alojamiento antes de ampliar la audiencia.

El registro público queda desactivado tanto en la API como en la interfaz.
Los superusuarios mantienen sus facultades; si se necesita administración,
crear una cuenta administrativa separada con `createsuperuser` una vez instalada
la demo y no compartirla para el recorrido. Anular/reembolsar exige permisos
específicos; no se conceden por pertenecer a Recepción o Cobros demo.

Después de revisar instalación, Storage y cuentas, publicar:

```bash
docker compose -f compose.demo.yaml up -d
```

Caddy necesita DNS y puertos 80/443 accesibles para emitir el certificado. En un
PaaS con TLS administrado hay que adaptar la entrada/red al proveedor y probar
encabezados; no publicar directamente Gunicorn ni confiar cualquier proxy.

## Comprobación desde otro dispositivo

Usar el dominio HTTPS público desde una laptop y un teléfono (390 px), con
cuentas distintas, no `localhost`, sin ignorar advertencias de certificados:

1. Login Recepción → Inicio; conteos/listados y buscador por `DEMO001`,
   `DEMO-001`, `#<orden>` y `REC-…`; abrir orden/consultar órdenes del vehículo.
2. Recibir un vehículo ficticio con una foto y área; verificar cliente/vehículo
   reutilizados y mecánico inicialmente opcional.
3. Desde la orden capturar diagnóstico, asignar mecánico, cotizar el servicio y
   una pieza, emitir y registrar autorización manual. Stock debe seguir en cinco.
4. Ejecutar ambos renglones una vez. Reintento con la misma clave no duplica
   cargos; stock queda en cuatro. Terminar reparación permite el saldo pendiente,
   conserva el área y bloquea entrega mientras se deba dinero.
5. En otra sesión/dispositivo Cobros demo registra el importe exacto del servidor;
   saldo pendiente y saldo a favor quedan en cero. Esa cuenta no debe ver fotos.
6. Recepción registra la entrega: libera el área y deja una sola salida física.
   Recargar/reiniciar sesión conserva diagnóstico, versiones, ejecución, pago,
   entrega y aviso único. Inicio deja de contarla como lista para entregar.
7. Sin sesión y con demo_consulta, intentar la URL de foto y una operación
   financiera: rechazo. En ventana privada probar también URL pública directa
   de Supabase: no debe dar acceso. Verificar que no haya secretos en Network,
   bundles, errores ni almacenamiento del navegador.
8. Revisar teclado, foco, mensajes de error/bloqueo, carga y tablas a 390 px.
   Cortar temporalmente la conexión a Storage en un ensayo controlado: no mostrar
   recepción exitosa incompleta y recuperar el diario antes de seguir.

## Respaldo y recuperación de la demo

Configurar respaldos fuera del repositorio y acceso restringido: un `pg_dump`
custom del esquema `public` incluye negocio, usuarios Django, sesiones, UUID y
migraciones. Usar una conexión directa/de sesión y un cliente PostgreSQL de
versión compatible, con credenciales mediante servicio/passfile protegido, no
en argumentos. Los hashes de contraseñas y registros también son sensibles.

**El respaldo SQL no incluye los bytes de Storage.** Respaldar por separado el
bucket privado, el manifiesto de claves y el volumen del diario; conservar las
mismas claves al restaurar. No cambiar/eliminar bucket, volumen o UUID como
atajo para corregir errores. Ensayar recuperación en otro proyecto vacío,
restaurando el dump (sin bootstrap ni SQL 001–010), archivos y secretos de sesión
según el plan de recuperación. Verificar referencias, fotos autorizadas, stock,
saldos, conteos, entrega e identidad antes de abrir el servicio restaurado.

## Qué se verificó aquí y qué queda pendiente

Verificaciones locales: configuración Django de demo sin conexión, HTTPS/CSRF,
guardas de identidad y contrato Storage con respuestas simuladas; instalación
completa en un PostgreSQL desechable aislado, migraciones reales, rechazo de
reinstalación, semilla idempotente, cuentas limitadas y recorrido completo con
foto usando storage local de prueba. Se ejecutaron Django check, ESLint y build.
La verificación de despliegue deja únicamente W021 por no habilitar HSTS preload.

Pasaron ocho pruebas de configuración/Storage simulado, 34 comprobaciones del
recorrido sobre el clúster aislado y 18 pruebas de regresión de recepción/fotos
en `.env.pruebas`, con los registros existentes conservados y fixtures revertidos.

Docker Desktop ya permitió construir y arrancar las imágenes con un perfil
exclusivamente local: Caddy, Gunicorn y PostgreSQL aislado. Pasaron 92
comprobaciones HTTPS, incluido login, CSRF, fotografía privada y flujo completo.
Ver [demo en contenedores locales](DEMO_CONTENEDORES_LOCAL.md) para comandos,
configuración privada, certificado y acceso. No se emitieron certificados públicos
ni se hizo revisión visual en escritorio/390 px. Siguen pendientes la conexión
real, permisos del rol SQL, límites del plan, API keys, privacidad/políticas y
fallos de red de un bucket Supabase real.

Se añadió un ensayo HTTP real por HTTPS local con PostgreSQL desechable,
React compilado, login y fotos privadas. Usa servidores Python de prueba,
no imágenes, Caddy ni Gunicorn. Ver [resultado y bloqueo de Docker](DEMO_COMPROBACION_LOCAL.md).

Comandos de regresión sin servicios externos:

```bash
backend/.venv/bin/python -B scripts/check_demo_config.py
# PostgreSQL local instalado: crea y elimina un cluster temporal, no la base del taller.
pg_virtualenv -t backend/.venv/bin/python -B scripts/check_demo_bootstrap.py
# Añadir --http para servir React y API mediante HTTPS local durante el ensayo.
cd frontend
npm run lint
npm run build
node --test tests/*.test.mjs
```
