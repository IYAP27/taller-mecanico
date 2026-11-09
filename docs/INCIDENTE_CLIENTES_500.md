# Clientes: HTTP 500 por configuración del backend

## Causa confirmada

Vite atendía `127.0.0.1:5173` y reenviaba `/api` a `127.0.0.1:8000`. Al iniciar
el diagnóstico, ese puerto pertenecía al hijo Django **11000**, iniciado por el
autoreloader **10996**, ambos desde `backend/` de este proyecto. El hijo tenía
`DJANGO_SETTINGS_MODULE=config.settings`; el comando no incluía
`--settings=config.settings_test`.

Se resolvió la configuración con el entorno del proceso activo y se comprobó
mediante `current_database()` que coincidía con la configuración original y no
con `.env.pruebas`. Su tabla `clientes` conservaba únicamente `id_cliente`,
`nombre`, `telefono` y `correo`; faltaban las siete columnas de la ampliación.
La conexión usada para ese diagnóstico se forzó a `READ ONLY`.

Las solicitudes anónimas por Vite y directamente al backend devolvían HTTP 403.
Para reproducir el error autenticado sin crear cuentas ni sesiones en la base
original, se ejecutó `GET /api/clientes/` mediante DRF con el mismo entorno del
proceso, un usuario solo en memoria y conexión de solo lectura. La respuesta fue
HTTP 500. La excepción fue `ProgrammingError`, causada por
`psycopg.errors.UndefinedColumn`, SQLSTATE `42703`, por `clientes.apellidos`.

El traceback pasaba por la representación de la lista en DRF, la evaluación del
queryset y el compilador/ejecutor SQL de Django. El problema era la selección de
la base del backend en ejecución; no se corrigió devolviendo una lista vacía.
No se publican cuerpos de respuestas, credenciales, consultas con valores de
clientes ni el contenido completo de la página de depuración.

## Corrección operativa

Se verificó primero, en lectura, que la copia exacta de `.env.pruebas` tenía las
once columnas de clientes. Se detuvieron únicamente los procesos **10996** y
**11000**, después de confirmar su directorio y que ejecutaban `manage.py
runserver`. Se inició el backend siguiendo el README:

```bash
cd backend
.venv/bin/python -B manage.py runserver 127.0.0.1:8000 --settings=config.settings_test
```

El nuevo proceso que atendía el puerto 8000 fue **12147**. Su entorno seleccionó
`config.settings_test`; resolviendo ese entorno y consultando su conexión se
confirmó el destino `taller_pruebas_20261107t213623z_3491c3` y las once columnas.
Vite conservó su proceso **11179**, puerto y configuración. Los PID describen
esta comprobación y pueden cambiar en reinicios posteriores.

No se ejecutó SQL de ampliación, migraciones, escrituras ni cambios de permisos
en la base original. Se conservaron los archivos locales de configuración.

Al cambiar de configuración se deben recargar la página e iniciar sesión otra
vez: el backend de pruebas utiliza cookies de sesión/CSRF propias. Un 403 sin
sesión después de cambiar de backend no significa que falten columnas.

## Corrección de React

Clientes mantiene estados explícitos `cargando`, `correcta` y `error`. Los
errores de consulta se conservan separados de los del formulario; limpiar un
error de edición no elimina el error de la lista.

- Mientras se consulta, se muestra la indicación de carga.
- Una carga fallida muestra el detalle recibido y el botón **Reintentar**.
- Una consulta exitosa con filas muestra la tabla.
- Únicamente una consulta exitosa sin filas muestra **No hay clientes registrados**.
- Una respuesta con un formato de lista inesperado también se trata como error.

El componente de listado se prueba con React DOM Server y el transformador JSX
de Vite ya instalado, sin arrancar un segundo servidor ni instalar paquetes.
Las cinco pruebas cubren fallo inicial, carga pendiente, éxito vacío, éxito con
datos ficticios y fallo de recarga tras resultados previos:

```bash
cd frontend
npm run test:clientes
./node_modules/.bin/eslint src/Clientes.jsx tests/clientes-lista.test.mjs
npm run build
```

## Verificación por HTTP real

Se comprobó primero el PID, la configuración y el destino efectivo del backend.
Antes de cada escritura se volvió a confirmar que el puerto 8000 conservaba ese
proceso y que la conexión de verificación apuntaba exactamente a `.env.pruebas`.

Con una cuenta y una sesión ficticias de la copia se hicieron solicitudes reales
a `127.0.0.1:5173`, pasando por el proxy de Vite y usando cookies/CSRF:

| Solicitud | Resultado |
|---|---:|
| Login de cuenta ficticia | 200 |
| `GET /api/clientes/` | 200, lista real |
| `POST /api/clientes/` con datos ficticios | 201 |
| `GET /api/clientes/{id}/` de la fixture | 200 |
| `PUT /api/clientes/{id}/` de la fixture | 200 |
| Nueva consulta de lista con la edición | 200 |
| `DELETE` de la fixture | 204 |
| Logout de la cuenta ficticia | 200 |

Se confirmó directamente que la edición estaba guardada en la copia, incluido
un código postal con ceros iniciales. Se eliminaron la cuenta, cliente y sesión
ficticios. La comparación de los clientes antes y después confirmó que los
registros existentes se conservaron. No se mostraron sus valores ni las
credenciales temporales.

Se probaron los estados visuales mediante renderizado de React y el flujo de
datos mediante HTTP. Queda pendiente una prueba interactiva en navegador.
