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

`database/schema.sql` describe la base; `changes/001…010` y el baseline conservan
la evolución versionada. `business_schema.sql` se deriva sin datos para pruebas;
se actualiza con `scripts/build_schema.py`, nunca se importa sobre la base vigente.
Mantener Data API desactivada y revisar RLS/grants con `check_demo_access`.
Usuarios y grupos se administran en Django; pertenecer solo a Recepción no concede
permisos financieros. No considerar «Consulta» un rol global de solo lectura.

Respaldar PostgreSQL y el bucket privado por separado. Las seis imágenes locales
antiguas se preservaron fuera de Git en
`~/.config/taller-demo-supabase/media_local_preservada/`; no se borraron fotos del
bucket. La consulta de una foto en la API queda pendiente por decisión del usuario:
en la verificación de esta limpieza había cero filas en `fotosrecepcion`.
