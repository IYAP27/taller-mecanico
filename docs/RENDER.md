# Demo en Render: un servicio web, preparación sin publicar

React y Django se construyen con `deploy/Dockerfile.render`. Caddy escucha HTTP
en `0.0.0.0:$PORT`, sirve React y estáticos y envía `/api`, `/admin` y `/api-auth`
a Gunicorn en `127.0.0.1:8000`. Render termina HTTPS y redirige HTTP público.
No hace falta un servicio Static Site, Compose ni un certificado Caddy.

El perfil `config.settings_render` hereda `DEBUG=False`, sesiones PostgreSQL,
cookies `__Host-` Secure/HttpOnly/SameSite=Lax, registro público desactivado,
hosts exactos y CSRF del origen HTTPS. Caddy reconstruye el encabezado HTTPS;
el visitante no controla el que recibe Django. No publicar el puerto 8000.
Fuentes: [servicios web](https://render.com/docs/web-services) y
[Docker en Render](https://render.com/docs/docker).

## Base existente: no reinstalar

Reutilizar la configuración privada de `~/.config/taller-demo-supabase/backend.env`.
Conservar exactamente `TALLER_DEMO_ID`, `DJANGO_SECRET_KEY`, la conexión PostgreSQL,
la URL, clave backend y bucket de Storage de la demo ya instalada.
No ejecutar `bootstrap_demo`, `seed_demo_data`, `migrate`, dumps ni SQL 001–009.
El arranque solo comprueba configuración, identidad, privilegios y bucket privado,
genera archivos estáticos locales y lanza los servidores. No crea usuarios ni datos.
Una base vacía o con otra identidad se rechaza, sin intentar instalarla.

## Variables (nombres, sin secretos)

Plantilla: `deploy/render.env.example`. Configurar en **Environment**:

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
DEMO_PRIVATE_ROOT
```

`DEMO_DOMAIN` es opcional: omitirla para usar `RENDER_EXTERNAL_HOSTNAME`, que
Render proporciona. No copiar el dominio local de la configuración privada.
Si se configura, usar exactamente el dominio del servicio sin esquema, puerto
ni ruta. Con dominio propio, actualizarla y acceder siempre por ese dominio.
No se permiten comodines. `PORT` lo proporciona Render (por defecto 10000);
el inicializador lo valida, sin fijar un puerto público distinto.

Usar PostgreSQL directo o pooler **de sesión en 5432**, TLS requerido; reutilizar
la conexión comprobada. Mantener `SUPABASE_STORAGE_BUCKET` en `recepciones`,
privado, y una Secret key exclusivamente en backend. No definir `VITE_*` con
credenciales, no subir el archivo privado ni copiarlo dentro de la imagen.

## Crear el servicio después de revisar

1. Revisar el diff y preparar una rama en un repositorio Git conectado a Render.
   Incluir los archivos nuevos necesarios y conservar el trabajo existente.
   Revisar exclusiones antes de cualquier commit/push; los archivos privados
   permanecen fuera del repositorio. Este paso no se ejecutó automáticamente.
2. Render → **New → Web Service**, seleccionar el repositorio y la rama revisada.
3. Elegir runtime **Docker**. Root Directory: raíz del repositorio (vacío).
   Dockerfile Path: `deploy/Dockerfile.render`. Build context: raíz (`.`).
   Docker Command y Pre-deploy Command: vacíos; se usa el CMD de la imagen.
4. Elegir región adecuada para Supabase. Mantener **una instancia**. Desactivar
   Auto Deploy durante la revisión para controlar cuándo se publica.
5. Configurar las variables anteriores por el panel, sin copiarlas a logs.
   `TALLER_DEMO_ENABLED` habilitado y `DEMO_PRIVATE_ROOT` exactamente en
   `/var/data/taller/private_media`. No importar el dominio local ni las rutas
   privadas WSL como configuración del alojamiento.
6. Adjuntar disco persistente en `/var/data/taller` (por ejemplo, 1 GB). Este
   perfil requiere elegir un plan que admita disco; revisar coste antes de crear.
   El inicializador prepara solo el directorio del diario y baja a UID/GID 10001
   antes de ejecutar Django, Gunicorn y Caddy. No se ejecutan servidores como root.
7. Health Check Path: `/api/auth/sesion/`. Publicar únicamente cuando se haya
   revisado esta configuración. Render asignará la URL HTTPS del servicio.
8. En logs deben aparecer `check`, `check_demo_access`, `check_demo_storage` y
   `collectstatic` correctos, seguidos del inicio de Gunicorn/Caddy. Si una
   comprobación falla, el servicio se detiene sin mostrar parámetros privados.

Las fotos permanecen en Supabase; el disco conserva los diarios de compensación
de cargas interrumpidas. Sin disco se perderían al reiniciar. No escalar a varias
instancias con este diseño. El montaje implica reinicios con breve interrupción.
Respaldar PostgreSQL, objetos privados de Storage y diarios por separado;
ninguno sustituye al otro. [Discos de Render](https://render.com/docs/disks).

## Protección frente a Data API

La auditoría `check_demo_access` verifica la identidad instalada, RLS en todas las
tablas de `public` y la ausencia de privilegios efectivos de `anon`,
`authenticated` y `service_role` en tablas, funciones y secuencias. Considera
privilegios heredados y de PUBLIC mediante las funciones de PostgreSQL.
Si encuentra exposición, aborta sin corregir grants automáticamente.

Además, comprobar manualmente en Supabase que **Data API esté desactivada** y
la exposición automática de nuevas tablas también. La auditoría SQL no certifica
esas opciones del panel. El SQL propietario de Django puede operar; una clave
backend elevada no debe llegar al navegador. La API Storage permanece habilitada
para el bucket privado. Las sesiones Django y sus permisos protegen las fotos.

## Comprobaciones locales y resultados

Comandos desde la raíz, usando las dependencias existentes:

```bash
backend/.venv/bin/python -B scripts/check_render_config.py
npm --prefix frontend run build
backend/.venv/bin/python -B scripts/check_render_supabase.py \
  --env-file "$HOME/.config/taller-demo-supabase/backend.env" \
  --accounts-file "$HOME/.config/taller-demo-supabase/accesos-demo.json"
```

El último comando **crea una recepción ficticia con foto por ejecución**, no hace
limpieza ni sobrescribe cuentas. Prueba el perfil Django mediante su cliente de
pruebas con CSRF y conexión real a Supabase; no equivale a probar el proxy.

Verificado el 16 de noviembre de 2026:

- Ocho pruebas del perfil Render aprobadas, incluido fallback del dominio Render,
  HTTPS/CSRF, cookies y Storage. Django check sin errores; HSTS sin preload tiene
  el aviso de despliegue esperado `security.W021`.
- Auditoría real de Supabase correcta: 47 tablas con RLS, sin grants efectivos
  de Data API; bucket privado verificado.
- Login CSRF, cookies seguras, recepción ficticia **orden 3** con foto en Supabase,
  reapertura tras nuevo login, 403 para consulta sin permiso y sesión anónima.
  Referencias de fotografías anteriores conservadas.
- React compilado correctamente.
- En la revisión inicial Docker Desktop **no estaba disponible**: el cliente no encontraba
  `dockerDesktopLinuxEngine`. No se construyó ni probó la imagen unificada ni se
  validó Caddy en ejecución en ese primer ensayo. Esta limitación quedó resuelta
  en la comprobación de contenedores descrita abajo. No se creó un servicio Render.

Cuando Docker esté disponible:

```bash
docker build -f deploy/Dockerfile.render -t taller-render:demo .
```

No probar login directamente por HTTP: las cookies Secure necesitan HTTPS.
Para validar el contenedor local hace falta un proxy TLS de loopback y el dominio
HTTPS exacto en `DEMO_DOMAIN`/CSRF; no usar `DEBUG=True` ni quitar Secure para ello.
La alternativa es completar la verificación siguiente en el servicio Render.

## Imagen unificada comprobada localmente

Prueba realizada con Docker Desktop activo: **30 comprobaciones aprobadas**.
URL: **https://render.taller.localhost**, puerto 443 publicado exclusivamente en
`127.0.0.1`. Un Caddy adicional de prueba termina TLS y simula el balanceador de
Render; el contenedor de aplicación es la imagen unificada sin reemplazar su CMD
ni montar código alternativo. Ese proxy adicional no se despliega en Render.

Se corrigió `deploy/start-render.py`: tras `setuid`, HOME seguía en `/root` y
libpq fallaba por permisos al buscar certificados PostgreSQL. Ahora HOME se
obtiene del usuario efectivo antes de lanzar las comprobaciones y servidores.
Se reconstruyó la imagen y se repitió la prueba completa.

Confirmado por peticiones HTTPS reales, validando CA y nombre del certificado:

- Caddy en `0.0.0.0:10000`, Gunicorn en `127.0.0.1:8000`, procesos con UID 10001.
- Comprobaciones de identidad, RLS/permisos, bucket y Django completadas al arrancar.
- React, sus assets y los estáticos Django responden correctamente; assets sin
  secretos del backend y rutas privadas bloqueadas.
- Login real con CSRF y cookies Secure/HttpOnly/SameSite=Lax; sin CSRF, 403.
- Recepción y foto **existentes de la orden 3** consultables. PNG validado y
  bytes idénticos al volver a iniciar sesión; `Cache-Control: private, no-store`.
- Cuenta Consulta sin permiso y sesión anónima reciben 403 al solicitar la foto.
- Cantidades de órdenes, recepciones y fotos idénticas antes y después. No se
  cargó semilla ni se ejecutó el instalador; solo se escribieron sesiones y
  metadatos normales de login.

Contenedores dejados activos:

```text
taller-render-prueba
taller-render-tls-prueba
```

La configuración auxiliar, el archivo de entorno compatible con Docker (0600),
el certificado público de la CA y el reporte están fuera del repositorio en
`~/.config/taller-demo-supabase/render-image-test/` (0700). La configuración
privada original se conserva. El navegador debe confiar en `caddy-root.crt` de
esa carpeta para evitar el aviso del certificado local. No se instaló confianza
global ni se desactivó la validación TLS. No hubo revisión visual en navegador.

Comandos utilizados (desde la raíz; esta sesión WSL necesitó `sg docker -c`):

```bash
docker build -f deploy/Dockerfile.render -t taller-render:demo .
docker network create taller-render-prueba
docker run -d --name taller-render-prueba --network taller-render-prueba \
  --env-file "$HOME/.config/taller-demo-supabase/render-image-test/backend.docker.env" \
  -v taller-render-prueba-journal:/var/data/taller taller-render:demo
docker run -d --name taller-render-tls-prueba --network taller-render-prueba \
  -p 127.0.0.1:443:443 \
  --mount "type=bind,source=$HOME/.config/taller-demo-supabase/render-image-test/Caddyfile,target=/etc/caddy/Caddyfile,readonly" \
  -v taller-render-prueba-tls:/data caddy:2
```

Los recursos anteriores ya existen: no repetir su creación para reiniciar.
Para comprobar la API desde WSL sin modificar DNS ni desactivar TLS:

```bash
curl --noproxy '*' --resolve render.taller.localhost:443:127.0.0.1 \
  --cacert "$HOME/.config/taller-demo-supabase/render-image-test/caddy-root.crt" \
  --silent --output /dev/null --write-out '%{http_code}\n' \
  https://render.taller.localhost/api/auth/sesion/
```

Devuelve 200. Para detener y arrancar de nuevo conservando volúmenes:

```bash
docker stop taller-render-tls-prueba taller-render-prueba
docker start taller-render-prueba taller-render-tls-prueba
```

El nombre local se usa solo para este ensayo: en Render omitir DEMO_DOMAIN para
tomar RENDER_EXTERNAL_HOSTNAME o configurar el dominio HTTPS real del servicio.

## Verificación tras publicar, desde otro dispositivo

1. Abrir la URL HTTPS y comprobar React, Inicio, assets y `/api/auth/sesion/`.
2. Entrar con la cuenta existente de Recepción (accesos en el archivo privado),
   consultar órdenes y abrir una foto ya existente. No recrear cuentas ni semilla.
3. Crear una recepción con el vehículo ficticio que no esté físicamente dentro
   del taller; cargar una imagen ficticia, recargar y volver a abrirla.
4. Con `demo_consulta` y sin sesión, comprobar que el endpoint de esa foto da 403.
   Confirmar que la respuesta válida usa `Cache-Control: private, no-store` y que
   no hay claves ni enlaces públicos en HTML, JS o respuestas API.
5. Verificar búsqueda, permisos de Cobros y el recorrido de la orden hasta entrega
   con cuentas limitadas. No usar datos reales. Revisar escritorio y 390 px.
6. Reiniciar/desplegar otra vez y confirmar que órdenes, fotos y sesiones siguen
   disponibles y que no se han duplicado la semilla ni las cuentas. Revisar diarios
   con el comando de recuperación documentado antes de borrar un objeto huérfano.

En la Shell del servicio, revisar/recuperar diarios con:

```bash
python manage.py cleanup_recepcion_files --settings=config.settings_render
```

Este comando puede eliminar objetos sin referencia de operaciones fallidas;
comprueba la identidad y los bloqueos antes de hacerlo. No se ejecuta al arrancar.

Pendientes antes de anunciar la demo: disco montado
y permisos UID 10001 en Render, variables reales del servicio, ajuste del panel
Data API, dominio/HTTPS real y comprobación visual y de reinicio. El catálogo CRUD
antiguo conserva sus permisos actuales: la cuenta Consulta no es un rol global
de solo lectura; no compartir sus accesos como si lo fuera.
