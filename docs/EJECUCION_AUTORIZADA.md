# Ejecución desde partidas autorizadas

> Etapa posterior `009`: [Cierre, cancelación y entrega](CIERRE_CANCELACION_ENTREGA.md)
> reemplaza el bloqueo temporal de cancelación con acciones auditadas en Resumen.
> Terminar/cancelar ya no se hace por edición del estado. Las cancelaciones nuevas
> conservan consumo y reintegros; no reponen stock por cambiar el estado.


> Desde SQL `008`, [Cobros y reembolsos](COBROS_Y_REEMBOLSOS.md) permite registrar
> pagos, anulaciones y dinero devuelto con permisos financieros independientes.
> Las menciones a ausencia de reembolsos o pagos sin ese control en este informe
> describen la etapa original. Los ajustes no reembolsan automáticamente; el saldo
> actual usa cobrado neto. La cancelación con ejecuciones continúa bloqueada.


SQL `006`, aplicado únicamente en la copia elegida por `backend/.env.pruebas`.
Checkpoint previo: `checkpoint/antes-ejecucion-20261109`, sobre `5a1e29c`.
La base original no se modificó. No se instalaron paquetes ni se ejecutaron
migraciones; se conserva `managed=False`.

## Etapa posterior: correcciones y devoluciones

Desde SQL `007`, [Correcciones y devoluciones](CORRECCIONES_Y_DEVOLUCIONES.md)
permite ajustes vinculados a ejecuciones, sin editar/borrar el original. Los
cargos se presentan brutos, ajustados y netos; inventario agrega solo reintegros
aptos. La cancelación continúa bloqueada y no se implementaron reembolsos. Las
reglas y resultados de abajo describen la etapa `006`; el documento nuevo explica
la ampliación actual de cálculos e historial.

## Probar en pantalla

Recargar `http://localhost:5173` e iniciar sesión con una cuenta activa que ya
pertenezca al grupo **Recepción** o un superusuario. Backend y Vite se verificaron
contra pruebas mediante HTTP. Si no están activos, iniciar desde la raíz, en
terminales separadas:

```bash
backend/.venv/bin/python -B backend/manage.py runserver 127.0.0.1:8000 --settings=config.settings_test
```

```bash
npm --prefix frontend run dev
```

1. Abrir **Órdenes → Abrir detalle**. Consultar **Presupuesto**: debe existir
   una versión **Autorizado**, vigente, con la decisión del cliente registrada.
2. Abrir la sección **Ejecución**. Por cada versión se muestran autorización,
   cantidad ejecutada y pendiente por partida. El historial conserva las
   ejecuciones aunque después se sustituya su versión.
3. Pulsar **Servicio realizado** o **Pieza utilizada**. Precio y descripción se
   toman de la partida autorizada, sin recapturarlos. Se propone todo el pendiente;
   puede reducirse la cantidad entera para registrar una ejecución parcial.
4. Si una pieza queda por verificar, confirmar expresamente y escribir una
   observación nueva de su uso. La confirmación de la cotización no autoriza por
   sí sola el uso con compatibilidad desconocida. Incompatibilidades conocidas o
   falta de stock se rechazan al guardar, aunque la pantalla estuviera desactualizada.
5. Guardar: ejecución, cargo y consumo (solo piezas) se confirman juntos. La vista
   actualiza historial, pendientes, disponibilidad, total de cargos y saldo. Las
   secciones de cargos y Resumen consultan los datos actuales al abrirlas.
6. Probar otra cantidad hasta completar: no se permite exceder lo autorizado.
   Una orden **Terminada** o **Cancelada** no admite ejecuciones nuevas.
7. Consultar **Servicios ejecutados** y **Refacciones asignadas**: ahora son de
   consulta. Identifican cada ejecución, versión y partida; los registros
   anteriores se distinguen como históricos sin evidencia de autorización.
8. Si se necesita otro presupuesto después de ejecutar, crear una nueva versión.
   Empieza vacía para definir **trabajo adicional**. No copia cantidades realizadas
   ni pendientes. Al guardar partidas, confirmar que el alcance adicional fue
   revisado. Al emitir, la versión previa queda sustituida, sus ejecuciones no se
   alteran y su pendiente deja de ser ejecutable.
9. Intentar cancelar una orden con ejecuciones: se rechaza. Hasta implementar
   anulaciones/devoluciones no se permite usar la cancelación antigua para reponer
   automáticamente piezas ya utilizadas.

La verificación visual interactiva, especialmente en móvil, sigue pendiente.
Las secciones y formularios usan el diseño adaptable actual y las tablas mantienen
su desplazamiento horizontal. No se agregaron pagos ni movimientos físicos.

## Operaciones y reintentos

Cada envío usa un UUID v4 generado por el navegador. La API valida la clave y
la vincula al usuario, orden, partida, cantidad y confirmación/observación
normalizadas. Es única en PostgreSQL.

- Primer éxito: 201, con ID de ejecución y cargo.
- Misma clave, mismo usuario y misma petición: 200, `repetida=true`, con la misma
  ejecución. No registra cargo ni consumo adicional.
- Misma clave con otro cuerpo o usuario: 409.
- La recuperación de un éxito previo ocurre antes de validar el estado actual:
  funciona aunque entretanto se termine la orden o se sustituya el presupuesto.
  Recuperar el resultado no es ejecutar otra vez.

El botón se bloquea durante el envío y también hay una protección inmediata en
memoria frente a eventos repetidos. Antes del POST se conserva exactamente el
cuerpo y la clave en `localStorage`, separados por usuario y orden. Si no puede
conservarse la petición, no se inicia la escritura.

Ante fallo de red, respuesta no interpretable, 5xx o pérdida de sesión, la clave
se mantiene. **Reintentar la misma operación** envía el mismo cuerpo; no permite
sustituirlo por otra cantidad/partida mientras esté pendiente. Puede recuperarse
al volver a la orden, recargar o abrirla en el mismo perfil y origen del navegador. Un rechazo definido de campos,
referencia o conflicto (400/404/409) permite corregir la captura con una operación
nueva; una respuesta exitosa limpia la pendiente.

La clave de recuperación se conserva en el almacenamiento local de ese navegador
y cuenta hasta confirmar el resultado. No borrar el almacenamiento ni usar otro
perfil/equipo para repetir una operación incierta con una clave nueva. Se muestra
un aviso de salida mientras existe una petición pendiente. Esto no es una cola
offline y el modo privado puede descartar el almacenamiento al cerrar el navegador.
Si se pierde la clave, consultar primero el historial antes de registrar otra
operación; no se puede deducir que dos claves distintas representan el mismo
trabajo físico. La API sigue imponiendo el límite autorizado por partida.

## Cargos, stock y conservación

`ejecucionesorden` guarda origen, usuario, fecha, cantidad, precio/descripción
copiados, subtotal Decimal, evidencia de compatibilidad y petición canónica.
Cada ejecución crea **una fila nueva** en `detalleorden` o `refaccionesorden`,
con FK única hacia esa ejecución. No mezcla cantidades ni precios con otra
operación del mismo catálogo, ni con registros anteriores.

Las restricciones antiguas `UNIQUE(orden,servicio)` / `UNIQUE(orden,refaccion)` se
reemplazaron por índices únicos parciales para filas históricas cuyo
`id_ejecucion` sea nulo. Así se conserva la unicidad histórica y se admiten cargos
diferentes por ejecución/versiones/precios. Las FK compuestas impiden vincular
un cargo de una orden a una ejecución de otra. No se rellenaron orígenes para
registros anteriores ni se modificaron sus cantidades/precios.

Los totales de la orden siguen sumando **solo** sus filas de cargos, una vez.
No se suman otra vez los subtotales del historial de ejecuciones. La disponibilidad
sigue siendo compras menos filas de refacciones de órdenes no canceladas: cada
uso agrega su fila, sin efectuar un segundo descuento en otra tabla/contador.
Terminar la reparación no repone stock; la salida física sigue siendo independiente.
Cotizar y autorizar continúan sin reservar ni consumir unidades.

El archivo `inventario.py`, su validación de existencias y su llave `(74201,1)`
se conservan. La ejecución verifica el destino antes de escribir, adquiere esa
llave, luego compatibilidad `(74204,1)` y presupuestos `(74205,1)`, y bloquea la
fila de la orden. Dentro de la misma transacción relee estado, autorización,
pendiente y stock; revalida compatibilidad; crea ejecución/cargo; y ejecuta la
validación de existencias existente. Un error revierte ejecución, cargo y clave.

Las compras conservan su protección: no pueden reducirse ni borrarse si dejan
stock negativo. No se tocaron pagos, ubicación ni las opciones de estados de
reparación. La API y un trigger nuevo rechazan cancelar una orden con ejecuciones.
La cancelación histórica de una orden sin ejecuciones conserva su comportamiento
anterior, sin atribuirle origen nuevo.

## Versiones y alcance adicional

Lo ejecutado se suma por **partida de origen**, nunca por nombre/código de pieza
para trasladarlo a otra versión. Solo una versión con estado `Autorizado` y su
decisión registrada puede ejecutarse. Al emitir otra versión, la previa pasa a
`Sustituido` y ya no admite nuevas ejecuciones; mantiene cantidades realizadas y
pendientes históricas por separado.

Si la orden tiene ejecuciones, crear una nueva versión desde otra comienza vacía,
conservando solo la referencia de origen. No se copian ni restan cantidades
silenciosamente. El operador define trabajo adicional y el cliente lo autoriza
como otra versión. La confirmación `confirmar_alcance_adicional` es obligatoria
al guardar partidas de esa orden. No es una autorización del cliente ni sustituye
su decisión posterior.

Un borrador preparado antes de ejecutar tampoco se emite ciegamente: al guardar
se registra la última ejecución considerada. Si hubo otras ejecuciones desde
ese guardado, emitir devuelve 409 y exige revisar/guardar de nuevo el alcance.
Esto evita que una carrera entre emitir y ejecutar duplique automáticamente el
alcance copiado. No se resucita una autorización sustituida ni se transfieren
pendientes al rechazar una versión nueva.

Los cargos históricos se conservan como tales. Sus relaciones con un presupuesto
no pueden deducirse por coincidencia de catálogo, precio o cantidad; deben
revisarse operativamente antes de preparar trabajo nuevo.

## Permisos e inmutabilidad

Se reutilizan los permisos existentes:

| Cuenta | Consultar ejecución | Registrar ejecución |
|---|---|---|
| Sin sesión o sin permisos de recepción | No | No |
| `taller.view_recepciones` | Sí | No |
| Consulta y `taller.add_recepciones` (grupo Recepción) | Sí | Sí |
| Superusuario activo | Sí | Sí |

La API valida cada acción y usa autenticación de sesión con CSRF en escrituras.
No se concedieron permisos nuevos. Los antiguos endpoints de cargos conservan
su permiso de consulta autenticada, pero POST/PUT/PATCH/DELETE se cerraron para
todos. También se cerraron sus formularios de edición/borrado. Ni los históricos
se pueden aumentar por esa vía para eludir la autorización.

Las ejecuciones y sus cargos no se editan ni eliminan por la API. No hay anulaciones,
devoluciones ni reembolsos. Las FK protegen su origen y las claves únicas refuerzan
la idempotencia. Las comprobaciones entre tablas/transiciones usan la API y sus
bloqueos; no se implementó una auditoría inviolable frente a un administrador que
escriba directamente en PostgreSQL o mediante ORM fuera del flujo.

## API y SQL

- `GET /api/ejecuciones/?id_orden=ID`: versiones y cantidades, compatibilidad y
  disponibilidad actuales, historial y usuario de la sesión para recuperar su clave.
- `POST /api/ejecuciones/`: `id_orden`, `id_partida`, `cantidad`,
  `clave_operacion` UUID v4; para piezas por verificar,
  `confirmar_compatibilidad` y `observacion_compatibilidad`.
  No admite precios, descripciones, fecha, usuario ni otros campos de autoridad.
- `GET /api/ejecuciones/{id}/`: resultado conservado de una ejecución.
- Cargos antiguos: GET/listado únicamente; informan `origen`, `ejecucion_id`,
  `partida_id`, `presupuesto_version` y descripción conservada para ejecuciones.
- Presupuestos: al guardar partidas con ejecuciones previas se requiere además
  `confirmar_alcance_adicional=true`; la emisión verifica que no haya ejecuciones
  nuevas sin considerar desde el guardado.

Conflicto de estado, clave o cantidad autorizada: 409. Campos/compatibilidad/stock
inválidos: 400. Referencias inexistentes: 404. Sin sesión/permisos/CSRF: 403.
Métodos de edición/borrado cerrados: 405 para cuentas autenticadas.

`database/changes/006_ejecucion_autorizada.sql` es transaccional, verifica el
contexto de pruebas y compara internamente los valores de cargos/órdenes antes y
después. Está aplicado solo en la copia. En otra copia con `001` a `005`, aplicar
una vez mediante:

```bash
backend/.venv/bin/python -B scripts/apply_test_sql.py database/changes/006_ejecucion_autorizada.sql
```

Se actualizó `database/schema.sql` con el exportador de solo esquema y revisión
de secretos; `schema_baseline.sql` permanece intacto. No cargar la referencia
completa sobre datos existentes ni reaplicar incrementales ya incluidos. El
respaldo inicial no contiene mejoras ni datos posteriores: para recuperar el
estado actual hace falta un respaldo nuevo de la copia y fotos privadas por
separado. No se creó otro respaldo en esta etapa.

## Verificaciones realizadas

- **21 pruebas** de ejecución: parcial/completa, cantidades y campos, precios y
  descripciones históricos, totales sin doble conteo, compatibilidad desconocida
  e incompatible, stock insuficiente, fallo después de crear ejecución/cargo,
  permisos/CSRF/destino, órdenes terminadas/canceladas, cierre de CRUD,
  conservación de históricos, versiones y alcance adicional.
- Cinco carreras con conexiones independientes: misma clave, distintas claves
  por el último pendiente, dos órdenes por la última pieza, emisión frente a
  ejecución y cancelación frente a utilización. No quedan excesos, dobles cargos
  ni órdenes canceladas con ejecuciones.
- HTTP real por Vite con sesión/CSRF: recepción, autorización sin cargos, ejecución
  parcial/completa, replay, stock insuficiente, compatibilidad por verificar y
  rechazo de incompatibilidad, versión sustituida, precios distintos, total
  exacto, cierre del CRUD y ubicación conservada. Se verificó el backend activo
  con `config.settings_test` antes de escribir.
- **4 pruebas frontend** de persistencia exacta de petición/clave, separación por
  usuario/orden, protección contra reemplazo y tratamiento de errores inciertos.
  Se simuló el reintento de una respuesta perdida; no se hizo un corte real de red
  ni una comprobación visual interactiva del navegador.
- Regresiones: **19** de presupuesto, **13** de catálogo/comparación,
  **20** de áreas y **18** de recepción/fotos, satisfactorias. Las pruebas de
  compatibilidad que escribían por el CRUD anterior se adaptaron: las reglas de
  utilización/stock/historia ahora se verifican en `check_ejecucion.py`.
  `check_compatibilidad_http.py` reutiliza el flujo HTTP de ejecución actual.
- Django check, ESLint y compilación React satisfactorios.
- Los registros existentes coincidieron después de las pruebas; se limpiaron
  únicamente fixtures propias. Las secuencias de pruebas pueden avanzar; no se
  reiniciaron ni se mostraron datos personales/credenciales.

```bash
backend/.venv/bin/python -B scripts/check_ejecucion.py
backend/.venv/bin/python -B scripts/check_ejecucion_http.py
backend/.venv/bin/python -B scripts/check_presupuestos.py
backend/.venv/bin/python -B scripts/check_compatibilidad.py
backend/.venv/bin/python -B backend/manage.py check --settings=config.settings_test --database=default
node frontend/tests/ejecucion-operacion.test.mjs
npm --prefix frontend run lint
npm --prefix frontend run build
```

Los scripts de API usan la base exacta de `.env.pruebas`, rollback por caso y
limpieza propia para fixtures confirmadas de carreras/HTTP. El script HTTP exige
los procesos en 8000/5173 y se detiene si cambia el backend verificado.
El bloqueo global conserva las garantías actuales; no se realizó prueba de carga
global, conversión masiva de históricos ni evaluación mecánica de compatibilidades
reales. Borrar el almacenamiento del navegador, perder su perfil o salir del modo privado
puede perder la clave de recuperación de la interfaz; el historial confirmado
permanece en PostgreSQL.
