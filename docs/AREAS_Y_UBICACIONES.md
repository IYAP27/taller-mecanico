# Áreas del taller y ubicación física

> Etapa posterior `009`: [Cierre, cancelación y entrega](CIERRE_CANCELACION_ENTREGA.md)
> reemplaza el bloqueo temporal de cancelación con acciones auditadas en Resumen.
> Terminar/cancelar ya no se hace por edición del estado. Las cancelaciones nuevas
> conservan consumo y reintegros; no reponen stock por cambiar el estado.


Aplicado exclusivamente a `taller_pruebas_20261107t213623z_3491c3`, seleccionada
desde `backend/.env.pruebas`. Punto de control previo:
`checkpoint/antes-areas-20261108`, sobre `bd47ce6`.

## Probar en pantalla

1. Mantener el backend con `config.settings_test`, iniciar Vite y entrar con la
   cuenta que ya tiene permisos de recepción o un superusuario. Recargar la
   página para recibir la navegación nueva.
2. Abrir **Áreas del taller**. Crear los espacios que realmente correspondan al
   taller, con nombre, descripción opcional, capacidad y actividad. No se crearon
   áreas predeterminadas ni se inventó una distribución real.
3. En **Órdenes de trabajo → Recibir vehículo**, seleccionar el área opcional o
   dejar **Sin área asignada**. El servidor valida nuevamente actividad y cupo
   al guardar, aunque la lista del navegador haya quedado desactualizada.
4. Consultar el panel de ubicación dentro de la recepción o pulsar **Ver ubicación
   e historial** en la orden. Elegir destino, observación opcional y registrar el
   movimiento; no se necesita cambiar de módulo para mover o revisar historial.
5. Probar **Registrar/dejar sin área asignada** y **Registrar salida física**.
   La salida pide confirmación, libera el lugar y conserva origen, destino,
   fecha, usuario y observación en el historial.
6. Volver a **Áreas del taller** y usar **Actualizar ocupación**. Se muestran
   capacidad, ocupación, disponibilidad y vehículos con placas, orden, cliente,
   mecánico y estado de reparación. **Abrir orden** lleva al detalle de ubicación
   de esa orden dentro del módulo de órdenes.

Arranque desde la raíz en terminales separadas:

```bash
backend/.venv/bin/python -B backend/manage.py runserver 127.0.0.1:8000 --settings=config.settings_test
```

```bash
npm --prefix frontend run dev
```

Si los procesos ya están activos con esa configuración no es necesario arrancar
otros en los mismos puertos. Abrir `http://localhost:5173`.

## Semántica física y compatibilidad

- **Sin registro:** la orden no tiene presencia ni movimientos. No se supone que
  el vehículo esté dentro ni fuera. Así permanecen las órdenes y recepciones
  anteriores hasta que una persona registre un movimiento real.
- **En taller, con área:** existe una presencia y ocupa exactamente un lugar.
- **En taller, sin área:** existe presencia, pero no consume capacidad de ninguna
  área. Se muestra en una sección propia del tablero.
- **Fuera:** la última operación fue una salida y ya no existe presencia actual
  para esa orden. El historial se conserva.

Una recepción nueva registra ingreso con o sin área, junto con recepción, orden
y fotos, en la misma operación. No se rellenaron presencias para recepciones
anteriores. Si una orden histórica nunca tuvo ubicación, el operador puede
registrar directamente una salida real: el historial no inventa un ingreso previo.

Terminar o cancelar una reparación **no** registra salida, libera espacio ni
desactiva la presencia. Una salida física tampoco cambia el estado de reparación,
los pagos o el inventario. Un vehículo puede ingresar otra vez tras su salida.

Solo puede existir una presencia vigente por vehículo y una por orden. Incluso
sin área, el ingreso queda asociado a una sola orden; otra orden del mismo
vehículo debe esperar a la salida física. Un movimiento desde una orden diferente
no puede liberar el lugar de la orden que lo tiene presente. El vehículo de una
orden con historial físico no puede cambiarse para no relabelar ese historial.

Los eventos usan referencias a áreas, orden y usuario. Los nombres se presentan
con su valor actual, pero las identidades y referencias se conservan. No hay API
de edición o eliminación de movimientos.

## Catálogo y capacidad

Los nombres son únicos sin distinguir mayúsculas/minúsculas y se recortan sus
espacios externos. Descripción opcional: hasta 1000 caracteres. Capacidad: entero
entre 1 y 2147483647. La actividad se representa con `activo`.

No se puede asignar un vehículo a un área inactiva o llena, desactivar un área
ocupada ni reducir su capacidad por debajo de la ocupación actual. Puede editarse
su descripción/nombre sin borrar referencias. Las áreas con historial no se
eliminan; vacías pueden desactivarse. La interfaz ofrece crear, editar y cambiar
actividad; la API solo permite eliminar áreas nunca usadas y vacías.

La disponibilidad de un área inactiva es cero. Los datos se actualizan al abrir
la vista, después de una operación o con **Actualizar ocupación**. No se agregó
WebSocket ni actualización continua automática.

## Transacciones y concurrencia

Las escrituras y lecturas compuestas del tablero usan el bloqueo transaccional
PostgreSQL `pg_advisory_xact_lock(74203,1)`, distinto de los de inventario/fotos.
La API lo adquiere **antes** de leer presencia, actividad y cupo, usando el
aislamiento `READ COMMITTED` del backend. La ocupación se calcula a partir de las
presencias, sin un contador editable que pueda desincronizarse.

Un traslado cambia presencia y agrega historial en una transacción; una salida
elimina solo presencia y agrega su evento. Cualquier error revierte ambos.
En recepción, un área llena/inactiva o un vehículo ya presente aborta la creación
completa, incluidas orden y recepción. Un fallo de fotos revierte también la
presencia/movimiento y libera el cupo de esa operación.

Las restricciones de PostgreSQL refuerzan vehículo/orden únicos y coherencia entre
ambos mediante una FK compuesta. Triggers verifican cupo/actividad, protegen áreas
ocupadas y evitan cambiar el vehículo de órdenes con historial. Los caminos API
de movimientos y edición del catálogo comparten el mismo bloqueo; el cupo se
relee después de esperar, antes de guardar. No se modificaron las fórmulas ni los
bloqueos existentes de inventario o pagos, ni las opciones/reglas de estados.

El tablero devuelve áreas y vehículos sin asignar en una sola lectura protegida:
un traslado concurrente no puede mostrar la misma presencia en ambos conjuntos
de esa respuesta. Una vista ya abierta puede quedar desactualizada; el servidor
revalida toda escritura.

## API y permisos

Se reutilizan `taller.view_recepciones` para consultar y los permisos de consulta
más `taller.add_recepciones` para administrar/mover. El grupo **Recepción** ya los
contiene; los superusuarios también pueden operar. No se crearon ni concedieron
permisos nuevos a cuentas existentes. La API valida permisos aunque no se use
la interfaz o se fuerce una petición con el botón oculto.

| Ruta | Uso |
|---|---|
| `GET/POST /api/areas/` | Listar/crear catálogo; `?activas=1` filtra el listado |
| `GET/PATCH/PUT/DELETE /api/areas/{id}/` | Consulta/edición/borrado permitido solo sin uso |
| `GET /api/areas/tablero/` | Áreas, ocupación y presencias sin área, coherentes entre sí |
| `GET /api/areas/sin-asignar/` | Presencias registradas sin área |
| `GET /api/ordenestrabajo/{id}/ubicacion/` | Situación actual, datos de la orden e historial |
| `POST /api/ordenestrabajo/{id}/mover/` | Registrar movimiento con sesión y CSRF |

El POST de recepción acepta ahora `id_area` opcional/null. El POST de movimiento
acepta `accion` (`mover`, `sin_asignar` o `salida`), `id_area` y `observacion`
opcional de hasta 1000 caracteres. `mover` exige destino; las otras acciones no
admiten destino. Origen, fecha y usuario los determina el servidor. Los conflictos
de ocupación/actividad devuelven `409`; campos inválidos, `400`; falta de sesión
o permiso, `403`. No se sustituyen errores por listas vacías.

## SQL y referencia de esquema

`database/changes/003_areas_ubicaciones.sql` es transaccional y exige el contexto
de `.env.pruebas`. Crea `areastaller`, `ubicacionesvehiculo` y
`movimientosvehiculo`, índices, FK compuesta, funciones y triggers. No inserta
áreas, presencias o movimientos históricos. Compara los valores de órdenes antes
y después de los cambios. Se mantuvo `managed=False` en los tres modelos nuevos.

Ya está aplicado en la copia actual. En otra copia sin ese cambio, después de
`001` y `002`, usar una sola vez:

```bash
backend/.venv/bin/python -B scripts/apply_test_sql.py database/changes/003_areas_ubicaciones.sql
```

La referencia actual `database/schema.sql` se exportó **solo desde la copia**, sin
datos, propietarios, ACL ni comentarios, y se revisó contra secretos y
sentencias de datos. El esquema inicial se conservó en
`database/schema_baseline.sql`. Para nuevas actualizaciones revisadas:

```bash
backend/.venv/bin/python -B scripts/export_test_schema.py
```

La referencia completa no se carga sobre una base ya existente ni se combina con
los mismos incrementales otra vez. Para recuperar datos, usar un respaldo nuevo
compatible y sus fotos privadas; el archivo SQL de referencia no contiene esos
datos ni las asignaciones de permisos almacenadas como registros.

## Pruebas realizadas

Las **20 pruebas** de `scripts/check_areas.py` pasaron usando fixtures ficticias,
rollback para casos normales y
conexiones independientes con fixtures confirmadas/limpiadas para concurrencia.
Comprueba recepción con/sin área, tablero coherente, campos/nombres únicos,
traslados, origen/destino/usuario/fecha del servidor, salida, reingreso, historial,
órdenes anteriores, áreas llenas/inactivas, permisos, capacidad mínima, protección
de historial y rollback de ubicación si falla una foto.

Las cuatro carreras verificadas son:

1. Dos órdenes para el último lugar: una gana y otra recibe `409`.
2. El mismo vehículo en dos órdenes/áreas: solo una presencia se confirma.
3. Desactivar frente a ocupar: nunca queda un área inactiva ocupada.
4. Reducir capacidad frente a ocupar: la ocupación nunca supera la capacidad.

Se comprobó por HTTP real a través de Vite el catálogo, recepción con y sin área,
cupo/actividad rechazados sin orden parcial, tablero, traslado, estado terminado
sin liberar lugar, salida e historial, protección de área ocupada/con historial,
sesión y CSRF. El script limpia sus áreas, órdenes, recepciones, usuarios y
sesiones ficticias. Las pruebas de fotos privadas y de clientes se mantienen como
regresión, y no se eliminan archivos o registros previos.

```bash
backend/.venv/bin/python -B scripts/check_areas.py
backend/.venv/bin/python -B scripts/check_areas_http.py
backend/.venv/bin/python -B scripts/check_recepciones.py
backend/.venv/bin/python -B scripts/check_clientes.py
backend/.venv/bin/python -B backend/manage.py check --settings=config.settings_test --database=default
```

Los scripts HTTP requieren los procesos de desarrollo en 8000/5173 y verifican
el PID/configuración antes de escribir. No muestran credenciales ni registros
personales. Las secuencias de pruebas pueden avanzar aunque se limpien fixtures.
La compilación React y ESLint forman parte de las comprobaciones. La validación
interactiva en móvil sigue pendiente; no se contrató ni conectó un servicio nuevo.

Referencias: [bloqueos PostgreSQL](https://www.postgresql.org/docs/16/explicit-locking.html#ADVISORY-LOCKS)
y [READ COMMITTED](https://www.postgresql.org/docs/16/transaction-iso.html#XACT-READ-COMMITTED).
