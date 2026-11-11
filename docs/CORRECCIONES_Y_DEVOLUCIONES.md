# Correcciones de ejecuciones y devoluciones físicas

> Etapa posterior `009`: [Cierre, cancelación y entrega](CIERRE_CANCELACION_ENTREGA.md)
> reemplaza el bloqueo temporal de cancelación con acciones auditadas en Resumen.
> Terminar/cancelar ya no se hace por edición del estado. Las cancelaciones nuevas
> conservan consumo y reintegros; no reponen stock por cambiar el estado.


> Desde SQL `008`, [Cobros y reembolsos](COBROS_Y_REEMBOLSOS.md) permite registrar
> pagos, anulaciones y dinero devuelto con permisos financieros independientes.
> Las menciones a ausencia de reembolsos o pagos sin ese control en este informe
> describen la etapa original. Los ajustes no reembolsan automáticamente; el saldo
> actual usa cobrado neto. La cancelación con ejecuciones continúa bloqueada.


Cambio `007`, aplicado únicamente en `.env.pruebas`. Punto de control:
`checkpoint/antes-ajustes-20261109`, sobre `dc12d59`. La base original no se
modificó. Se conserva `managed=False`, sin migraciones ni paquetes nuevos.

## Probar en pantalla

Recargar `http://localhost:5173` y entrar con una cuenta que ya tenga los permisos
del grupo **Recepción**, o con un superusuario. En una orden **Pendiente** o
**En proceso**, abrir **Detalle → Ejecución → Historial de ejecuciones y ajustes**.
Se requiere una ejecución real previamente vinculada a una partida autorizada;
los cargos históricos sin vínculo permanecen de consulta.

Si los servidores no están activos, iniciar desde la raíz en terminales separadas:

```bash
backend/.venv/bin/python -B backend/manage.py runserver 127.0.0.1:8000 --settings=config.settings_test
```

```bash
npm --prefix frontend run dev
```

1. En un servicio, elegir **Corregir servicio**. Indicar cantidad parcial o total
   y motivo. Se reduce el cargo al precio original, sin movimiento de inventario.
2. Para una pieza registrada por error pero **realmente no utilizada**, elegir
   **Corregir pieza no utilizada**. Indicar motivo y confirmar expresamente que
   no se utilizó y sigue físicamente disponible. Se reduce el cargo y se corrige
   el consumo, reintegrando esa cantidad a disponibilidad. No es una devolución
   física; no usarla si la pieza sí fue utilizada.
3. Para una pieza que regresa físicamente, elegir **Registrar devolución física**.
   Indicar cantidad, motivo y condición: **Apta para reutilizar**, **Dañada** o
   **No reutilizable**. Todas reducen el cargo; solo la apta aumenta disponibles.
   Para un lote de condiciones distintas, registrar operaciones separadas.
4. El formulario explica el efecto de cargo e inventario antes de confirmar.
   Precio, importe, fecha y usuario no se capturan: los determina el servidor.
   La confirmación muestra cantidad × precio original, sin estimaciones fiscales.
5. Guardar y revisar cantidades históricas, revertidas y netas; importes original,
   ajustado y neto; y los ajustes dentro de la ejecución de origen. El detalle
   conserva motivo, condición, usuario, fecha y referencias al ajuste de cargo y
   movimiento de inventario. No aparecen botones para editar o borrar ajustes.
6. Consultar **Resumen**, cargos e **Inventario**. Un saldo a favor se muestra
   **pendiente de resolver**. Reducir el cargo no devuelve dinero ni modifica
   pagos. El sistema no presume que se haya realizado un reembolso externo.
7. Intentar ajustar otra vez cantidades ya corregidas/devueltas o ejecutar de
   nuevo lo revertido: se rechaza. El pendiente autorizado sigue descontando
   toda la ejecución histórica, no solo su cantidad neta.

Los formularios usan la cuadrícula adaptable y las tablas con desplazamiento del
proyecto. La comprobación visual interactiva de esta etapa, especialmente en
móvil, queda pendiente; se verificaron API, flujo HTTP, ESLint y compilación.

## Efectos y límites

| Operación | Reducción del cargo | Reintegro a disponibles | Registro físico/administrativo |
|---|---|---|---|
| Corrección de servicio | Cantidad × precio original | Ninguno | Corrección administrativa |
| Corrección de pieza no utilizada | Cantidad × precio original | Toda la cantidad | Corrección del consumo; exige confirmación física |
| Devolución apta | Cantidad × precio original | Toda la cantidad | Devolución física apta |
| Devolución dañada/no reutilizable | Cantidad × precio original | Cero | Devolución física fuera de disponibilidad |

El precio de la ejecución se conserva aunque haya cambiado el catálogo. Los
importes usan `Decimal` en el servidor y `numeric` en PostgreSQL; no se agregaron
impuestos ni descuentos. Cantidad: entero positivo. Motivo: obligatorio hasta
1000 caracteres. Una corrección no admite condición de devolución y una devolución
no admite presentarse como confirmación de pieza nunca utilizada.

Todas las operaciones consumen el **mismo límite** por ejecución:
`cantidad original - suma de cantidades de todos sus ajustes`. Una pieza ya
corregida no puede devolverse otra vez, ni viceversa. El control es por cantidades;
no se introdujeron números de serie ni seguimiento unitario que antes no existía.
La condición y la afirmación de que una pieza no fue utilizada son declaraciones
manuales del operador, conservadas con su identidad de sesión y motivo.

Se pueden ajustar ejecuciones de versiones sustituidas si la orden sigue abierta:
la corrección se refiere al hecho histórico, no a una autorización para ejecutar
otra vez. Las órdenes terminadas/canceladas no admiten **operaciones nuevas**.
Recuperar mediante replay una operación ya confirmada no constituye otra operación.

Los ajustes **no reabren cantidades autorizadas**, no trasladan pendientes ni
reviven versiones sustituidas. Una reposición o trabajo adicional requiere un
presupuesto revisado y autorización nueva. El borrador también registra el último
ajuste considerado: si hay ajustes después del guardado, emitir exige revisar y
guardar otra vez el alcance adicional. La cancelación permanece bloqueada mientras
existan ejecuciones, incluso si todas quedan con cantidad neta cero.

## Datos e historial conservados

No se modifican ni eliminan ejecuciones, cargos originales o pagos. Se agregan:

- `ajustesejecucion`: operación, UUID v4, petición canónica, orden/ejecución de
  origen, tipo, cantidad, precio original, importe, motivo/condición/confirmación,
  usuario y fecha del servidor.
- `ajustescargo`: una reducción financiera por operación, vinculada al cargo
  original concreto de servicio o refacción. No es una salida de caja.
- `movimientosinventarioajuste`: un movimiento por ajuste de pieza, con cantidad
  física, cantidad reintegrada disponible, tipo y destino. Un servicio no genera
  movimiento. Una devolución dañada registra cantidad física, con reintegro cero.

Las FK conservan trazabilidad y coherencia entre orden y ejecución. Claves únicas
impiden duplicar la operación o sus efectos. Todos los modelos nuevos son
`managed=False`. Los históricos sin ejecución no se vinculan por coincidencia de
pieza, cantidad o precio: siguen de consulta y sin ajustes en este flujo.

Los endpoints originales de cargos y ejecuciones siguen sin POST/PUT/PATCH/DELETE
que permitan eludir el flujo (Ejecución conserva su POST controlado). No se crearon
rutas para modificar o eliminar ajustes financieros o de inventario por separado.
El administrador de PostgreSQL puede actuar fuera de la API; esta etapa no
implementa una auditoría inviolable frente a un acceso administrativo directo.

## Cálculos únicos para evitar duplicaciones

Los cargos originales siguen siendo positivos e íntegros. El resumen calcula:

- Bruto: suma de cargos originales, incluidos los históricos.
- Ajustes: suma **solo de `ajustescargo`**, una vez, por categoría.
- Neto: bruto menos ajustes; los totales de servicios/refacciones/orden son netos.
- Saldo pendiente: máximo entre neto menos pagos y cero.
- Saldo a favor: máximo entre pagos menos neto y cero, **pendiente de resolver**.

La cantidad revertida se presenta aparte, sin volver a restarla del importe neto.
Los DTO de cargos conservan `cantidad`, `subtotal` originales y agregan
`cantidad_revertida`, `cantidad_neta`, `importe_ajustado`, `subtotal_neto`.
El resultado original de registrar una ejecución sigue estable para reintentos;
la vista de historial agrega los ajustes y métricas actuales por separado.

La fórmula de disponibilidad ahora se centraliza en `anotar_existencias`:

`compras - asignaciones/consumos brutos de órdenes no canceladas + reintegros disponibles`.

Solo se suma `movimientosinventarioajuste.cantidad_disponible`. Una devolución
no reutilizable no se descuenta otra vez, porque su unidad ya estaba fuera de
stock disponible por el consumo original. Su cantidad se muestra aparte como
no reutilizable. Inventario, cotización, ejecución y validación de compras usan
la misma fórmula. Cotizar y autorizar continúan sin reservar ni consumir stock.

Se preservó el bloque `InventarioProtegidoMixin`, su transacción y la llave
`(74201,1)`. La fórmula se amplió para incluir reintegros; no se quitó el control
de stock negativo. Una compra sigue sin poder reducirse/borrarse si deja stock
negativo considerando consumos y reintegros vigentes.

## Integridad, reintentos y permisos

Antes de escribir se compara el destino efectivo con `.env.pruebas`. Las acciones
usan `lock_execution`: stock `(74201,1)` → compatibilidad `(74204,1)` → presupuestos
`(74205,1)` → filas de orden y ejecución. Bajo esos bloqueos se releen estado y
cantidad restante. Operación, ajuste financiero y movimiento se confirman en una
transacción; cualquier error revierte los tres, incluida la clave.

La suma de cantidades ajustadas se comprueba después de esperar el bloqueo.
Corrección y devolución simultáneas no pueden sobrepasar el origen. Las lecturas
compuestas de resumen/cargos también adquieren los bloqueos para no mezclar
cantidades e importes de momentos diferentes.

Primer éxito: 201. Misma clave, usuario y petición normalizada: 200,
`repetida=true`, sin otro efecto. Otra petición/usuario con esa clave: 409. La
clave no puede reutilizarse entre ejecución y ajuste; ambos caminos comprueban
el uso cruzado bajo la misma llave de stock. Un UUID se valida como versión 4.

Se reutiliza la recuperación del navegador de Ejecución: se conserva cuerpo y
clave en `localStorage`, por cuenta y orden, antes de enviar. Una operación de
ajuste pendiente no puede ser reemplazada por una ejecución nueva ni otro ajuste.
Fallo de red, respuesta no interpretable, 5xx o pérdida de sesión mantienen la
petición; **Reintentar la misma operación** conserva exactamente sus valores y
elige el endpoint correcto. Un éxito limpia la pendiente; los rechazos definidos
400/404/409 permiten corregir con otra operación. No borrar almacenamiento ni
repetir con una clave nueva mientras el resultado sea incierto. La pérdida del
perfil/almacenamiento puede perder la clave local; consultar el historial antes
de registrar otra operación.

| Permisos existentes | Consultar ajustes | Las tres operaciones |
|---|---|---|
| Sin sesión o sin permisos de recepción | No | No |
| `taller.view_recepciones` | Sí | No |
| Consulta y `taller.add_recepciones` (grupo Recepción) | Sí | Sí |
| Superusuario activo | Sí | Sí |

La API verifica cada acción y CSRF en escrituras. No se concedieron permisos ni
se crearon usuarios reales. Se conserva el permiso autenticado previo para leer
cargos/resumen. No se ampliaron los permisos de pagos, ubicación o fotos.

## API, SQL y recuperación

- `POST /api/ajustes-ejecucion/`: `id_orden`, `id_ejecucion`, `clave_operacion`,
  `tipo`, `cantidad`, `motivo`; para devolución, `condicion`; para corrección de
  pieza, `confirmar_no_utilizada=true`.
- Tipos: `correccion_servicio`, `correccion_pieza`, `devolucion_fisica`.
  Condiciones físicas: `apta`, `danada`, `no_reutilizable`.
- `GET /api/ajustes-ejecucion/?id_orden=ID` y `GET /api/ajustes-ejecucion/{id}/`:
  consulta de operaciones con sus referencias financieras y de inventario.
- `GET /api/ejecuciones/?id_orden=ID`: historial, cantidades históricas/revertidas/
  netas y pendiente autorizado sin reabrir, con ajustes anidados por ejecución.
- `GET /api/ordenestrabajo/{id}/resumen/`: total bruto, ajustes, neto, pagos,
  saldos y `saldo_favor_pendiente_resolver`.

Campos/precio/autoría/movimientos enviados como autoridad se rechazan. Error de
campos/confirmación/condición: 400; límite/estado/clave: 409; referencia inexistente:
404; sesión/permisos/CSRF: 403; edición/borrado no admitidos: 405.

`database/changes/007_correcciones_devoluciones.sql` está aplicado solo en pruebas.
Es transaccional, verifica el contexto de destino y compara los valores previos
de ejecuciones y cargos antes/después. No crea ajustes ficticios ni altera pagos,
cargos, estados o vínculos históricos.

En otra copia con `001` a `006`, aplicar una sola vez:

```bash
backend/.venv/bin/python -B scripts/apply_test_sql.py database/changes/007_correcciones_devoluciones.sql
```

Se actualizó `database/schema.sql` mediante el exportador de solo esquema, con
revisión de secretos. `schema_baseline.sql` se conserva. No cargar la referencia
completa sobre datos existentes ni repetir incrementales aplicados. El respaldo
inicial no contiene mejoras/datos posteriores; la recuperación actual requiere
un respaldo nuevo de la copia y sus fotos privadas por separado. No se creó otro
respaldo en esta etapa.

## Comprobaciones realizadas y límites

- **23 pruebas** de ajustes: correcciones parciales/completas, confirmación,
  devolución apta/dañada/no reutilizable, límite común, precios históricos,
  saldo a favor/pagos intactos, stock, permiso por acción y CSRF, conservación de
  origen, bloqueo de órdenes cerradas/cancelación y endpoints antiguos.
- Se inyectaron fallos después de registrar el efecto financiero y antes/después
  del movimiento: se revierte todo; reintentar no encuentra una clave consumida.
- Seis carreras con conexiones independientes: mismo UUID, distintos UUID por
  unidades restantes, corrección contra devolución de las mismas cantidades,
  reintegro contra reducción de compra, cierre contra ajuste y reintegro contra
  un consumo nuevo. No quedan excesos ni stock negativo.
- HTTP real por Vite, sesión y CSRF: ejecución, corrección de servicio, confirmación
  de pieza no usada, devolución dañada y apta, replay, tope compartido, netos sin
  doble conteo, saldo a favor, pagos y ubicación conservados. Backend verificado
  con `config.settings_test` antes de escribir.
- Regresiones satisfactorias: **21** de ejecución, **19** de presupuesto,
  **13** de catálogo/comparación, **20** de áreas y **18** de recepción/fotos.
- **6 pruebas frontend** de almacenamiento exacto, separación por cuenta/orden,
  protección frente a reemplazo, errores inciertos y distinción de orígenes para
  ejecución/ajuste. La respuesta perdida se simula con replay; no se cortó la red.
- Django check, ESLint y compilación React satisfactorios. Los datos ficticios
  se retiraron y los registros previos conservaron sus hashes internos.
  Las secuencias pueden avanzar; no se reiniciaron ni se mostraron datos personales.

```bash
backend/.venv/bin/python -B scripts/check_ajustes.py
backend/.venv/bin/python -B scripts/check_ajustes_http.py
backend/.venv/bin/python -B scripts/check_ejecucion.py
backend/.venv/bin/python -B backend/manage.py check --settings=config.settings_test --database=default
node frontend/tests/ejecucion-operacion.test.mjs
npm --prefix frontend run lint
npm --prefix frontend run build
```

Las pruebas usan la base exacta de `.env.pruebas`, rollback por caso y limpieza
propia para fixtures confirmadas de concurrencia/HTTP. El script HTTP necesita
servidores en 8000/5173 y se detiene si cambia el backend verificado.
No se implementaron reembolsos, tratamiento de órdenes cerradas, cancelación,
anulación de los propios ajustes, clasificación automática de condición ni
verificación material de una declaración física. La validación visual móvil,
la prueba de carga global y la auditoría frente a modificaciones SQL privilegiadas
siguen fuera de estas comprobaciones.
