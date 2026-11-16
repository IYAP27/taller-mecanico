# Comprobación local y bloqueo de contenedores

**Antecedente:** el bloqueo descrito aquí se resolvió al habilitar Docker Desktop
y activar la pertenencia existente al grupo Docker. La comprobación posterior
con imágenes reales, 92 verificaciones y acceso local está documentada en
[DEMO_CONTENEDORES_LOCAL.md](DEMO_CONTENEDORES_LOCAL.md).

La construcción y el arranque de imágenes quedaron bloqueados en esta WSL:
`docker` y `podman` no están instalados, no hay socket de Docker disponible y
`sudo -n true` indica que necesita contraseña. No se encontró Docker Desktop
accesible desde la distribución. No se modificó el sistema para intentar eludir
ese requisito ni se pidieron contraseñas.

El comando solicitado se intentó y falló antes de construir:

```bash
docker compose -f compose.demo.yaml build
# docker: command not found
```

Para completar esa parte hace falta habilitar Docker Desktop con integración
para esta WSL, o disponer de Docker Engine y Compose v2 accesibles por esta cuenta.
Después se deben revisar y probar las imágenes y el proxy de
[la guía de despliegue](DEMO_NUBE.md). El perfil de nube exige PostgreSQL con TLS
y Storage de Supabase: no apuntarlo a la base original como atajo para arrancar.
Un ensayo en contenedores con PostgreSQL local necesitará un perfil aislado para
esa base y almacenamiento privado local; aún no se ha probado ese perfil.

## Comandos que sí se ejecutaron

Desde la raíz del proyecto:

```bash
npm --prefix frontend run build
backend/.venv/bin/python -B scripts/check_demo_config.py
pg_virtualenv -t backend/.venv/bin/python -B scripts/check_demo_bootstrap.py --http
```

El último comando crea y elimina un clúster PostgreSQL temporal. Verifica el
directorio de `pg_virtualenv` antes de conectar; no usa `.env`, `.env.pruebas`
ni las bases del taller. Lee los nombres de variables de `.env.demo.example` y
completa valores de ensayo solamente en el proceso. No escribe un archivo con
credenciales ni instala paquetes.

Para comprobar HTTP real sin Docker, `--http` inicia temporalmente un backend
WSGI Python y un proxy HTTPS local de prueba que sirve `frontend/dist` y `/api`.
Genera un certificado de un día, verifica ese certificado desde el cliente y
elimina las claves temporales al terminar. No usa `-k` ni desactiva la validación
de certificados. Los puertos se eligen libres y solo escuchan en loopback.
Este proxy **no es Caddy ni Gunicorn**, ni ejecuta una imagen de contenedor.

La excepción de ensayo usa la conexión del clúster desechable y almacenamiento
local privado temporal. No cambia `settings_demo`: el perfil de nube conserva
PostgreSQL con TLS, variables obligatorias y el adaptador de Supabase Storage.

## Resultado comprobado

- HTML y assets compilados de React: HTTP 200 por HTTPS; no se ejecutó JavaScript
  en un navegador ni se hizo revisión visual.
- API y estáticos de Django bajo el mismo origen: HTTP 200.
- Claves de sesión, PostgreSQL y Storage ausentes del HTML y assets públicos.
- Instalación inicial, migraciones reales, rechazo de reinstalación y semilla
  ficticia idempotente sobre la base temporal.
- Login real mediante HTTPS, cookies Secure y CSRF para Recepción, Cobros y una
  cuenta sin permisos adicionales.
- Recepción con PNG ficticio y área; consulta autorizada de bytes de la foto,
  `private, no-store` y conservación del archivo al reiniciar sesión.
- Consulta de foto rechazada con 403 para Cobros, cuenta sin permiso y sesión
  anónima. Operaciones financieras rechazadas para Recepción y cuenta sin permiso.
- Diagnóstico, asignación de mecánico, presupuesto, autorización, ejecución,
  cierre, cobro y entrega: stock de cinco a cuatro una sola vez, saldo en cero y
  una única salida física que libera el lugar.

Los servidores, datos, cuentas y fotos del ensayo se eliminan al terminar. El
resultado no deja una demo persistente abierta. Las ocho pruebas de configuración
y Storage simulado también pasaron; no prueban un bucket real de Supabase.

## Variables para completar en Supabase y el alojamiento

Usar [backend/.env.demo.example](../backend/.env.demo.example), en un archivo
privado fuera del repositorio o en el gestor de secretos del alojamiento.

| Destino | Variables |
| --- | --- |
| Identidad y dominio de demo | `TALLER_DEMO_ENABLED`, `TALLER_DEMO_ID`, `DEMO_DOMAIN` |
| Sesiones de Django | `DJANGO_SECRET_KEY` |
| PostgreSQL nuevo de Supabase | `DEMO_DB_HOST`, `DEMO_DB_PORT`, `DEMO_DB_NAME`, `DEMO_DB_USER`, `DEMO_DB_PASSWORD` |
| Bucket privado de Supabase | `SUPABASE_URL`, `SUPABASE_STORAGE_KEY`, `SUPABASE_STORAGE_BUCKET` |
| Directorios persistentes del backend | `DEMO_PRIVATE_ROOT`, `DEMO_STATIC_ROOT` |
| Ubicación del archivo privado para Compose | `DEMO_ENV_FILE` |

El backend recibe la configuración privada. El servicio web de Compose solo
recibe `DEMO_DOMAIN`; React no usa estas claves ni variables `VITE_*` con secretos.
Configurar en Supabase el bucket privado, los límites de archivos y Data API
desactivada según la guía. Faltan comprobar la conexión y los permisos reales del
proyecto, construir las imágenes y validar Caddy/TLS y otro dispositivo.
