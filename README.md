# Gestión de taller mecánico

Aplicación con React/Vite, Django/DRF y PostgreSQL. Incluye respaldo, configuración
de pruebas, clientes ampliados, recepción con fotos privadas y áreas/ubicación
física de vehículos, clasificación/compatibilidad de refacciones y diagnóstico,
presupuesto versionado, decisión manual, ejecución autorizada, correcciones/devoluciones y control de cobros/reembolsos, cierre, cancelación y entrega en la orden. Los cambios de esquema se aplicaron únicamente a la copia de pruebas;
la base original conserva su esquema y sus datos anteriores.

## Estructura

- `backend/config/`: configuración, rutas y puntos de entrada Django.
- `backend/taller/`: modelos, serializadores, API, autenticación e inventario.
- `frontend/src/`: módulos React; `App.jsx` administra navegación y sesión.
- `database/schema.sql`: referencia actual exportada de la copia de pruebas, sin datos ni propietarios.
- `database/schema_baseline.sql`: referencia histórica inicial, conservada sin cambios.
- `database/changes/`: cambios SQL transaccionales que se aplican a la copia de pruebas.
- `scripts/`: preparación y verificación de una copia de pruebas.
- `docs/`: procedimiento de recuperación e informe de la restauración realizada.

## Dependencias observadas

El entorno existente usa Python 3.12.3 y PostgreSQL 16.15. Las dependencias
necesarias están fijadas en `backend/requirements.txt`, incluidas las transitivas
instaladas en Linux. Las versiones originales se registraron desde metadatos
locales. `django-cors-headers==4.9.0` también está instalado, pero no se
importa ni está habilitado en la configuración actual; no es necesario para el
proxy Vite utilizado aquí y no se añadió a los requisitos de ejecución.
Para validar y decodificar las fotografías se instaló únicamente Pillow 13.0.0
en el entorno virtual existente y se registró en los requisitos.

El frontend tiene `package-lock.json`. Se observaron Node 24.22.1 y npm 11.19.1;
Vite y su plugin React declaran Node `^20.19.0 || >=22.12.0`.

Solo en una instalación nueva, después de revisar el entorno y disponer de
acceso al registro de paquetes, se pueden preparar las dependencias con:

```bash
cd backend
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

```bash
cd frontend
npm ci
```

La instalación completa no se repitió durante la preparación; solo se agregó
Pillow para la etapa de recepción. No se
debe recrear el entorno virtual existente para seguir usando esta copia.

## Configuración local conservada

`backend/.env` y `backend/config/settings.py` se conservaron sin cambios y están
excluidos de Git. El segundo contiene una clave local fija; se versiona en su
lugar `backend/config/settings.example.py`, que exige `DJANGO_SECRET_KEY` desde
el entorno. No se debe publicar la configuración local original.

En otro checkout, cuando aún no existan los archivos locales, copiar
`backend/.env.example` a `backend/.env` y
`backend/config/settings.example.py` a `backend/config/settings.py`. Completar
las credenciales y una clave Django aleatoria directamente en el archivo local
o gestor de secretos; nunca incorporarlas a Git ni escribirlas en comandos que
queden en el historial. No copiar sobre archivos existentes.

La configuración usa `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST` y `DB_PORT`.
La plantilla nueva también requiere `DJANGO_SECRET_KEY`. El archivo `.env`
existente sigue funcionando con la configuración local conservada.

## Iniciar con la base de pruebas restaurada

La selección local está en `backend/.env.pruebas`, con permisos `0600` y excluida
de Git. Contiene únicamente `DB_TEST_NAME`; no sustituye `backend/.env`.
`config.settings_test` copia la configuración original en memoria, conserva la
conexión al mismo servidor y cambia únicamente el nombre de la base. Exige el
prefijo `taller_pruebas_` y rechaza el nombre de la base original.

Desde `backend/`:

```bash
.venv/bin/python -B manage.py check --settings=config.settings_test --database=default
.venv/bin/python -B manage.py runserver 127.0.0.1:8000 --settings=config.settings_test
```

En otra terminal, desde `frontend/`:

```bash
npm run dev
```

Abrir `http://localhost:5173`. El proxy de Vite apunta a
`http://127.0.0.1:8000/api`; ese puerto debe corresponder al backend seleccionado.
La configuración de pruebas usa nombres de cookies y una clave de firma distintos
del entorno original, y deshabilita el envío de correo. La clave de pruebas se
genera en memoria; puede persistirse mediante `DJANGO_TEST_SECRET_KEY` en el
archivo local de pruebas. No se imprimen sus valores.

Una variable `DB_TEST_NAME` ya exportada tiene prioridad sobre `.env.pruebas`.
Revisarla si se quiere seleccionar otra copia existente. El módulo de pruebas
no crea bases ni tablas al importar la configuración.

## Compatibilidad con la base original

Esta revisión requiere `001` (clientes), `002` (recepción), `003` (áreas/ubicación),
`004` (clasificación/compatibilidad), `005` (diagnóstico/presupuesto/autorización), `006` (ejecución autorizada), `007` (correcciones/devoluciones), `008` (cobros/reembolsos) y `009` (cierre/cancelación/entrega). Usar siempre
`--settings=config.settings_test` al iniciarla: la base original aún tiene el
esquema previo. El arranque con `config.settings` corresponde a la revisión
anterior del código. No se debe aplicar el SQL nuevo a la base original.

Los procesos de desarrollo se iniciaron para verificar las etapas integradas
y el flujo financiero con `config.settings_test` y Vite. No hay despliegue de producción
configurado: `DEBUG`, hosts, HTTPS y gestión de secretos requieren revisión antes
de publicar el sistema.

## Si Clientes devuelve HTTP 500

En esta revisión, `manage.py runserver` sin `--settings` sigue seleccionando la
configuración original. El incidente de Clientes se debió a un backend ya
iniciado con `config.settings`, mientras Vite mostraba el formulario nuevo.
El traceback indicaba `UndefinedColumn` (`42703`) por `clientes.apellidos`.

Detener únicamente el backend de este proyecto en su terminal y arrancarlo con
el comando de pruebas de arriba; conservar Vite y la base original. No aplicar
el SQL a la original para solucionar ese desajuste. Después, recargar la página
e iniciar sesión otra vez: las cookies de pruebas son distintas de las
originales. Consultar [el diagnóstico y la verificación HTTP](docs/INCIDENTE_CLIENTES_500.md).

La lista muestra el error y permite reintentar si una solicitud falla. El mensaje
de lista vacía aparece únicamente después de una consulta exitosa sin resultados.
Las cinco pruebas de renderizado se ejecutan desde la raíz con:

```bash
npm --prefix frontend run test:clientes
```

## Esquema y recuperación

Los modelos del negocio tienen `managed=False`: `migrate` no reconstruye sus
tablas. La copia de pruebas ya incluye las tablas internas de Django y sus datos.
No ejecutar migraciones ni cargar `database/schema.sql` sobre la base original.
El SQL de esquema no sustituye al respaldo completo para recuperar registros o
estados actuales de secuencias.

La ampliación de clientes está documentada en [Clientes](docs/CLIENTES.md), con
el script SQL, las guardas de destino y las pruebas que usan datos ficticios.

Consultar también [el procedimiento de respaldo y restauración](docs/RESPALDO_Y_PRUEBAS.md)
y [el informe histórico de verificación](docs/VERIFICACION_RESTAURACION.md). Las
pruebas de stock y concurrencia de compatibilidad están documentadas en la nueva
etapa; la prueba de carga global sigue pendiente.

## Recepción de vehículos

Consultar [Recepción y fotos privadas](docs/RECEPCIONES.md) para el SQL aplicado,
los permisos, las pruebas y el respaldo de fotografías. Desde **Órdenes de trabajo**
se puede **Recibir vehículo** y consultar **Ver recepción** en cada orden. No se
necesita un mecánico al ingresar; se asigna desde el detalle antes de ejecutar
trabajos o terminar la reparación.

Se requiere un superusuario o pertenecer al grupo **Recepción**. Las cuentas
registradas no reciben esos permisos automáticamente. El documento explica cómo
asignar el grupo únicamente en la copia de pruebas. Tras asignarlo, recargar la
página para actualizar los permisos de la sesión.

Las fotos están en `backend/private_media/`, excluidas de Git y sin acceso público.
El respaldo PostgreSQL no contiene sus bytes: respaldar esa carpeta por separado,
con acceso restringido y junto a una instantánea compatible de la base.

## Áreas y ubicación física

En **Áreas del taller** configurar los espacios reales, su capacidad y actividad.
No se sembraron áreas de ejemplo. La vista muestra ocupación, lugares disponibles,
vehículos presentes y **Abrir orden**; los ingresos sin área aparecen por separado.

Desde **Recibir vehículo** puede elegirse un área opcional. Desde la orden o su
recepción, **Ver ubicación e historial** permite trasladar, dejar sin área o
registrar la salida física. Terminar o cancelar una reparación no libera el lugar.
Se reutilizan los permisos del grupo **Recepción** y de superusuarios.

Consultar [Áreas y movimientos](docs/AREAS_Y_UBICACIONES.md) para reglas,
concurrencia y pruebas. Se conserva `managed=False`; no ejecutar migraciones.
Para actualizar la referencia del esquema tras futuros SQL revisados:

```bash
backend/.venv/bin/python -B scripts/export_test_schema.py
```

Ese comando usa exclusivamente `.env.pruebas`, solo exporta esquema y revisa
secretos. `schema.sql` es una referencia de consulta; para actualizar una copia
existente usar los incrementales que le falten, nunca cargar la referencia
completa encima de sus datos. La secuencia histórica parte de
`schema_baseline.sql`; los respaldos recuperables incluyen también datos y fotos.


## Clasificación y compatibilidad de refacciones

En **Refacciones**, elegir Universal, Específica por vehículo o Sin clasificar.
Las específicas admiten varias aplicaciones relacionadas por marca, modelo,
rango de años y motorización opcional. En **Vehículos** puede anotarse el motor
sin alterar los datos previos; en **Inventario** se consultan clasificación y
aplicaciones junto a las mismas existencias.

En **Órdenes → Refacciones**, se muestra el vehículo y se filtra el catálogo por
compatibles, universales o todas. El servidor rechaza incompatibilidades conocidas
y exige confirmación explícita con observación para lo que quede por verificar.
Universal es una declaración del taller: verificar especificaciones antes de usar.
Los registros anteriores siguen sin clasificar y sus detalles no se modifican.

Consultar [Clasificación y compatibilidad](docs/CLASIFICACION_Y_COMPATIBILIDAD.md)
para el SQL `004`, criterios de comparación, historia, permisos, pruebas y pasos
en pantalla. No se modificó el mecanismo de inventario ni se agregaron paquetes.


## Diagnóstico, presupuesto y autorización

**Órdenes → Abrir detalle** reúne Resumen, Recepción, Ubicación, Diagnóstico y
Presupuesto, con acceso a Servicios ejecutados, Refacciones asignadas y Cobros.
Los diagnósticos anteriores se conservan; los nuevos registran fecha/usuario del
servidor y trabajo recomendado. Para consultar se requiere el permiso existente
de consulta de recepción, y para operar ambos permisos del grupo Recepción o
superusuario. No se concedieron permisos nuevos a las cuentas.

Los presupuestos guardan borradores, versiones emitidas y decisiones manuales del
cliente. Cotizar y autorizar **no registra ejecución ni consume o reserva stock**.
No cambia total ejecutado, pagos, estado de reparación ni salida física. Los
cambios sobre una versión emitida generan otra; al emitirla se sustituye la
anterior sin borrar su contenido/decisión/historia.

Consultar [Diagnóstico, presupuesto y autorización](docs/DIAGNOSTICO_PRESUPUESTO_AUTORIZACION.md)
para SQL `005`, permisos, concurrencia, límites y pasos de prueba en pantalla.


## Ejecución desde lo autorizado

En **Órdenes → Abrir detalle → Ejecución**, seleccionar una partida autorizada
vigente. Se conserva precio/descripción y se propone su cantidad pendiente, que
puede reducirse para ejecución parcial. Servicios realizados generan cargo;
piezas utilizadas generan cargo y consumo de stock. El servidor revalida estado,
cantidad, compatibilidad y existencias; una clave de operación impide duplicar
cargos al reintentar.

Servicios y refacciones de la orden quedan de consulta; las nuevas ejecuciones
no se editan/borran por CRUD. Los históricos siguen separados sin atribuirles
presupuestos inexistentes. La cancelación usa ahora la acción explícita de Resumen: exige cargos y cobrado netos en cero, y bloquea piezas históricas sin destino verificable. Pagos y ubicación permanecen independientes.

Con ejecuciones previas, una versión nueva empieza vacía y requiere confirmar
el alcance adicional antes de emitir. No se copian pendientes ni cantidades ya
realizadas. Consultar [Ejecución autorizada](docs/EJECUCION_AUTORIZADA.md) para
SQL `006`, permisos, reintentos, límites de recuperación y pruebas.


## Correcciones y devoluciones

**Detalle → Ejecución → Historial** permite corregir servicios registrados por
error, corregir piezas realmente no utilizadas con confirmación explícita, o
registrar devoluciones físicas con condición. Cada ajuste conserva el origen,
reduce el cargo al precio original y registra su efecto de inventario por separado.
Solo las piezas no utilizadas o devueltas aptas vuelven a disponibilidad.

Las cantidades históricas y cargos originales no se editan. Se muestran cantidades
revertidas/netas y cargos netos, sin reabrir lo autorizado ni duplicar movimientos.
El ajuste deja saldo a favor sin registrar un reembolso automático. Su resolución
manual se gestiona ahora desde Cobros con permisos financieros específicos.
Cancelación y operaciones nuevas en órdenes terminadas/canceladas siguen bloqueadas.

Consultar [Correcciones y devoluciones](docs/CORRECCIONES_Y_DEVOLUCIONES.md) para
SQL `007`, permisos existentes, fórmulas, reintentos y pasos de prueba.


## Cobros y reembolsos

**Detalle de orden → Cobros** reúne pagos recibidos, anulaciones de registros y
reembolsos manuales con su historial. Los pagos anteriores conservan importes y
fechas sin atribuirles metadatos inexistentes. Los nuevos registran usuario/hora
servidor; abonos hasta liquidar, sin anticipos ni sobrepagos. Se puede cobrar una
orden terminada con saldo; una cancelada no admite nuevos cobros.

Anular un registro exige motivo y no significa devolver dinero. Un reembolso
registra dinero ya devuelto, vinculado a uno o varios pagos vigentes; solo hasta
el saldo a favor y la disponibilidad individual. No ejecuta transferencias ni
cambia cargos, inventario, ubicación o reparación. Los pagos, anulaciones y
reembolsos no se editan ni borran. Saldos calculados con decimales en el servidor,
bloqueos coordinados con ajustes y claves de operación para reintentos.

Se requieren permisos financieros explícitos: `view_pagos`, `add_pagos`,
`anular_pagos` y `reembolsar_pagos`, según acción. SQL `008` los crea sin asignarlos.
Recepción por sí sola no habilita facultades financieras; superusuarios activos
pueden operar. Ver [Cobros y reembolsos](docs/COBROS_Y_REEMBOLSOS.md) para asignación,
API, cálculos, transacciones, verificaciones y pasos de prueba en pantalla.


## Cierre, cancelación y entrega

**Detalle → Resumen** muestra **Terminar reparación**, **Cancelar orden** y
**Registrar entrega**, con los motivos de bloqueo y el siguiente paso. Terminar
puede dejar saldo para cobrar después y conserva la ubicación; exige revisar
cada partida autorizada pendiente y su motivo para dejarla sin ejecutar.

Cancelar exige orden abierta, motivo, cargos netos y cobrado neto en cero. No
repone stock ni mueve el vehículo. Las cancelaciones nuevas conservan consumo y
reintegros registrados, incluso devoluciones dañadas; se bloquean piezas
históricas sin evidencia física. Se conserva el cálculo previo de cancelaciones
anteriores, sin inventar reintegros ni auditoría.

Entregar exige Terminada/Cancelada y ambos saldos en cero; registra quien recibe,
observación, usuario y hora del servidor. Si el vehículo está dentro, registra
salida y libera el lugar atómicamente. Si salió antes, conserva esa salida.
Entrega y reparación se muestran por separado. Se impiden los cambios terminales
por CRUD, reaperturas y duplicados; se reutilizan los permisos de Recepción sin
otorgar acceso financiero. Ver [Cierre, cancelación y entrega](docs/CIERRE_CANCELACION_ENTREGA.md)
para SQL `009`, condiciones históricas, permisos, API y verificaciones.


## Asignación de mecánico antes de reparar

La recepción sigue permitiendo mecánico pendiente. En la cabecera del detalle,
**Asignar mecánico** permite seleccionarlo sin salir de la orden. Servicios
realizados, piezas utilizadas y **Terminar reparación** se bloquean hasta tenerlo
asignado; la API aplica la regla bajo los mismos bloqueos transaccionales.
Cancelar/entregar sin reparación conserva sus condiciones y no exige mecánico.
Las órdenes cerradas/entregadas sin mecánico permanecen como historial sin
asignaciones retroactivas. No se cambió el esquema nullable ni se ejecutaron
migraciones. Ver [Mecánico en la orden](docs/MECANICO_EN_LA_ORDEN.md).

## Búsqueda desde la barra superior

Busca por placa parcial (sin distinguir guiones, espacios o mayúsculas), número
de orden o folio de recepción. Seleccionar una orden abre su detalle; seleccionar
un vehículo permite consultar sus órdenes. Los folios de recepción requieren
permiso de consulta de recepción; se mantienen los accesos actuales a los demás
recursos. Ver [Buscador global](docs/BUSCADOR_GLOBAL.md) para API, teclado y pruebas.

## Pantalla Inicio

Inicio es la vista inicial tras iniciar sesión. Ofrece Recibir vehículo y los
conteos de Órdenes en curso y Vehículos listos para entregar; cada tarjeta abre
su listado filtrado. Los conteos y filtros comparten las reglas existentes de
estado, saldos, entrega y ubicación, respetando los permisos de cada cuenta.
Ver [Inicio](docs/INICIO.md) para criterios, API y comprobaciones.

## Preparación de demo HTTPS con Supabase

La configuración independiente `config.settings_demo`, los contenedores y la
plantilla [backend/.env.demo.example](backend/.env.demo.example) quedan preparados
para revisión, sin publicar. No usan la base original ni `.env.pruebas`.
Ver [Demo en la nube](docs/DEMO_NUBE.md) antes de configurar el alojamiento:
instalación nueva sin duplicar SQL 001–009, migraciones de Django, fotos privadas,
cuentas limitadas, verificación desde otro dispositivo y respaldo separado.

La [demo local en contenedores](docs/DEMO_CONTENEDORES_LOCAL.md) ya se construyó
y verificó con Caddy/Gunicorn/PostgreSQL, publicada solo en loopback. Usa un
perfil local separado y configuración privada fuera del repositorio.

## Despliegue de demo en Render

Preparación de un solo servicio para React y Django, reutilizando la demo existente
de Supabase: [guía de Render Free](docs/RENDER.md). Funciona sin disco persistente;
los diarios de recuperación de fotos viven en PostgreSQL. Incluye variables,
auditoría de Data API y resultados; todavía no se ha publicado el servicio.
