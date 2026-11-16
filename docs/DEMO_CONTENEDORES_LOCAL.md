# Demo local con Docker Desktop, Caddy y Gunicorn

La demo quedó construida y arrancada en este equipo. Dirección:

**https://taller.localhost:8443**

Proyecto Compose: `taller-demo-local-60c6514d`. Solo Caddy publica puertos:
`127.0.0.1:8080` y `127.0.0.1:8443`. HTTP redirige a la dirección HTTPS local.
Ni PostgreSQL ni Gunicorn publican puertos al host. No se habilitó acceso LAN,
túnel, DNS público ni alojamiento en la nube.

## Configuración y secretos

Se conservaron los cambios existentes. Se añadió `compose.demo.local.yaml` como
complemento del perfil de nube y una configuración Django/Caddy explícitamente
local. El `.env` de la raíz solo contiene rutas, dominio, nombre de proyecto y
selección de archivos Compose; está excluido de Git y del contexto Docker.
Ese archivo permite resolver `DEMO_ENV_FILE` y `DEMO_DOMAIN` incluso en el
comando original de construcción.

La configuración privada se generó a partir de `backend/.env.demo.example` en:

`/home/iyap/.config/taller-demo-local/`

| Archivo | Uso |
| --- | --- |
| `backend.env` | Variables privadas del backend y selección explícita del ensayo local |
| `postgres.password` | Contraseña del PostgreSQL local, montada como secret de Compose |
| `accesos-demo.json` | Usuarios y contraseñas ficticios: Recepción, Cobros y consulta |
| `caddy-root.crt` | Certificado raíz público de la CA local de Caddy |
| `verificacion.json` | Resultado sin contraseñas de la comprobación HTTPS |

El directorio tiene permisos 0700 y los archivos privados 0600. Las contraseñas
se generaron sin mostrarse en la terminal ni pasarse como argumentos de comandos.
Para obtener los accesos, abrir `accesos-demo.json` con un editor local; no
copiarlo a Git, capturas, logs ni carpetas del frontend.

El servicio web solo recibe `DEMO_DOMAIN`. Las claves de Django y la base no
aparecen en HTML/assets. PostgreSQL recibe su contraseña por un archivo privado;
el backend recibe su propia configuración privada. No hay claves reales de
Supabase en esta prueba.

### Certificado en el navegador

Caddy emitió el certificado con su CA interna. La comprobación automatizada
validó cadena y nombre usando `caddy-root.crt`, sin `-k` ni omitir validación TLS.
Para abrir la demo sin aviso en el navegador de Windows, importar **solo ese
certificado público raíz** en el almacén de confianza apropiado del usuario.
No se cambió automáticamente la confianza del equipo. Nunca importar ni compartir
claves privadas de la CA. Los clientes sin esa confianza mostrarán un aviso.

Los navegadores resuelven el dominio reservado `.localhost` al equipo local.
El comprobador fuerza exclusivamente `taller.localhost:8443` a `127.0.0.1`,
conservando SNI, el nombre del certificado, el Host, cookies y Origin reales.

## Comandos que funcionaron

Desde la raíz, la preparación inicial fue:

```bash
backend/.venv/bin/python -B scripts/prepare_demo_containers.py --directory /home/iyap/.config/taller-demo-local
docker compose build
docker compose up -d postgres
docker compose run --rm -T backend python manage.py bootstrap_demo --settings=config.settings_demo_local
docker compose run --rm -T backend python manage.py seed_demo_data --settings=config.settings_demo_local
backend/.venv/bin/python -B scripts/create_container_demo_accounts.py
docker compose up -d
backend/.venv/bin/python -B scripts/check_running_demo_containers.py
docker compose ps
```

**Ya se ejecutaron: no volver a ejecutar preparación ni bootstrap sobre esta
instalación existente.** Ambos rechazan sobrescribir configuración/objetos.
Las cuentas se transmiten por stdin al contenedor, sin contraseñas en argumentos.
La sesión del agente necesitó `sg docker -c 'docker compose …'` para activar la
pertenencia ya existente al grupo Docker; no se usó sudo ni se cambiaron permisos
del socket. Una terminal nueva con el grupo activo puede usar Docker directamente.

La raíz selecciona automáticamente `compose.demo.yaml` y `compose.demo.local.yaml`.
El equivalente explícito es:

```bash
docker compose -f compose.demo.yaml -f compose.demo.local.yaml up -d
```

Para esta prueba, **no arrancar solamente el archivo de nube**, que publica
80/443 y usa las reglas de conexión de Supabase. La sustitución local de puertos
usa `!override`, por lo que requiere Compose 2.24.4 o posterior; se comprobó con
Compose 5.7.0. Ver [combinación de archivos Compose](https://docs.docker.com/reference/compose-file/merge/#replace-value).

## Resultado de la prueba real

Pasaron **92 comprobaciones** desde el host contra los contenedores:

- Imágenes construidas; React compilado durante la construcción. Caddy sirve
  HTML y assets, `/api` y los estáticos de Django por HTTPS.
- Gunicorn 27.0.1 arranca como PID 1 con dos workers. Django check sin errores.
- Base efectiva `taller_demo_local` en el servicio `postgres`, con identidad de
  demo verificada; no se conectó a la original ni a `.env.pruebas`.
- Login de tres cuentas, cookies Secure/HttpOnly/SameSite=Lax, CSRF obligatorio
  y rechazo de un Origin ajeno. Registro público desactivado.
- Recepción y fotografía PNG real: carga, decodificación de la respuesta y caché
  `private, no-store`. Recepción consulta la foto; Cobros, consulta y anónimo
  reciben 403. Las rutas `.env`, `/media` y `/private_media` devuelven 404.
- Buscador por placa normalizada, placa con guion, número de orden y recepción.
- Diagnóstico, mecánico, presupuesto, autorización, ejecución y reintento sin
  duplicación; stock de cinco a cuatro una sola vez.
- Cierre con saldo, entrega inicialmente bloqueada, cobro solo por la cuenta
  autorizada, reintento de pago, entrega con saldo cero y una sola salida física.
- Persistencia al iniciar otra sesión y área liberada. Orden ficticia **#1**,
  recepción **REC-00000001**, disponibles para consulta en pantalla.

El comprobador conserva el registro ficticio. Repetirlo crea otra orden completa
y consume otra unidad del stock ficticio; no restaura ni aumenta existencias como
atajo. No hubo revisión visual en navegador ni prueba contra Supabase real.

## Detener o descartar la prueba

Los contenedores se dejaron encendidos. Para detenerlos conservando los datos:

```bash
docker compose stop
```

Para reanudarlos: `docker compose up -d`.

Cuando se decida descartar **este proyecto local**, `docker compose down --volumes`
elimina sus contenedores y volúmenes, incluida la base ficticia, fotos y CA local.
No afecta la base original del equipo. La configuración privada externa se
conserva; una nueva CA requerirá volver a comprobar/importar su certificado.

## Pendiente antes de la nube

- Crear un proyecto Supabase nuevo, desactivar Data API y configurar el rol SQL,
  conexión directa/de sesión con TLS y bucket privado.
- Crear una configuración privada nueva para nube: `TALLER_DEMO_ENABLED`,
  `TALLER_DEMO_ID`, `DEMO_DOMAIN`, `DJANGO_SECRET_KEY`, `DEMO_DB_HOST`,
  `DEMO_DB_PORT`, `DEMO_DB_NAME`, `DEMO_DB_USER`, `DEMO_DB_PASSWORD`,
  `SUPABASE_URL`, `SUPABASE_STORAGE_KEY`, `SUPABASE_STORAGE_BUCKET`,
  `DEMO_PRIVATE_ROOT`, `DEMO_STATIC_ROOT`; seleccionar su ruta en `DEMO_ENV_FILE`.
- No reutilizar el archivo local, su indicador `TALLER_DEMO_LOCAL_TEST`, sus
  contraseñas ni los valores de Supabase marcados como no utilizados. El perfil
  local desactiva TLS únicamente entre backend y PostgreSQL dentro de Docker y
  almacena fotos localmente; el de nube mantiene TLS y Storage de Supabase.
- Configurar DNS/TLS público, respaldos separados de DB/fotos y probar el bucket
  real y otro dispositivo. No llevar a la nube `compose.demo.local.yaml` ni el
  `.env` local de la raíz.
- Revisar permisos amplios de los CRUD básicos y los tres avisos moderados que
  mostró `npm ci` antes de ampliar la audiencia. No se modificó el lockfile ni
  se ejecutó `npm audit fix` automáticamente.

La guía completa de nube permanece en [DEMO_NUBE.md](DEMO_NUBE.md).
