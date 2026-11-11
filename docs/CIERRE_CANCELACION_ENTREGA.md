# Cierre de reparación, cancelación y entrega

Etapa SQL `009`, 10 de noviembre de 2026, aplicada exclusivamente a la base
de `backend/.env.pruebas`. Checkpoint `checkpoint/antes-cierre-entrega-20261110`
sobre `5e6fb00`. Sin modificaciones a la base original, migraciones ni paquetes
nuevos. El modelo nuevo conserva `managed=False`.

## Probar en pantalla

Desde la raíz, en terminales separadas si los servidores no están activos:

```bash
backend/.venv/bin/python -B backend/manage.py runserver 127.0.0.1:8000 --settings=config.settings_test
```

```bash
npm --prefix frontend run dev
```

Abrir `http://localhost:5173`, recargar e iniciar sesión con los permisos
existentes de recepción o superusuario. **Órdenes → Abrir detalle → Resumen**
muestra saldos, estado de reparación, entrega por separado, ubicación, siguiente
paso, acciones y motivos de bloqueo. Los enlaces llevan a Ejecución, Cobros y
Ubicación dentro del mismo detalle. La lista de órdenes y la cabecera se
actualizan después de una operación confirmada.

1. En una orden ficticia abierta con una ejecución, elegir **Terminar reparación**.
   Registrar observación opcional. Si hay partidas autorizadas sin ejecutar,
   confirmar cada partida/cantidad y escribir su motivo; confirmar también la
   revisión completa. Incluye versiones sustituidas que tuvieron autorización,
   cuyos pendientes nunca se transfirieron. No se descuentan cantidades ni se
   crean cargos por las partidas dejadas sin ejecutar.
2. Terminar con deuda es válido. El vehículo conserva su área y presencia; el
   siguiente paso indica revisar Cobros. Las nuevas ejecuciones y ajustes de
   ejecución quedan bloqueados como antes para órdenes cerradas. Revisarlos
   antes de terminar: esta etapa no implementa reapertura.
3. Entrar a **Cobros** con permiso financiero y liquidar el saldo. Volver a
   Resumen y actualizar si los importes cambiaron desde otra sección.
4. Elegir **Registrar entrega**, indicar nombre de quien recibe y observación
   opcional. Con saldo pendiente y saldo a favor en cero, la entrega se guarda
   junto con la salida física si el vehículo está dentro. Se libera el lugar
   y la reparación conserva su estado **Terminada** o **Cancelada**.
5. Probar también registrar primero la salida desde Ubicación y luego entregar.
   Se enlaza esa salida existente; no se crea otro movimiento. Si el vehículo
   está presente en otra orden, esta entrega se bloquea para no sacarlo de ella.
6. En otra orden ficticia abierta sin cargos ni cobrado netos, elegir **Cancelar
   orden** y escribir motivo obligatorio. La ubicación se conserva hasta salida
   o entrega; cancelar no devuelve dinero ni repone piezas.
7. Con piezas utilizadas, registrar primero las correcciones/devoluciones que
   realmente correspondan; si queda dinero recibido, resolverlo en Cobros. Una
   devolución dañada reduce cargo pero no devuelve disponibilidad. Cancelar
   después no cambia ese efecto. Si hay refacciones históricas sin ejecución
   vinculada, la cancelación permanece bloqueada aun con precio cero.
8. Ante resultado incierto usar **Reintentar la misma operación**. No sustituir
   su clave, borrar almacenamiento del navegador ni registrar otra operación
   para tratar de resolver el primer envío desconocido.

Una entrega ya registrada no se repite ni se edita. Un retorno posterior del
vehículo requiere otra orden/recepción. No se implementa reapertura, corrección
de cierre, cancelación ni entrega, ni reversión del historial de esta etapa.

## Reglas y trazabilidad

Se agrega `operacionesorden` con UUID v4, tipo (`terminar`, `cancelar`, `entregar`),
orden, solicitud canónica, fecha/usuario del servidor, estados anterior/resultante,
observación, motivo o nombre de quien recibe según operación, salida relacionada
y contexto inmutable. El contexto conserva saldos al confirmar, situación física,
las partidas revisadas y sus motivos/cantidades sin ejecutar. No altera las
partidas, presupuestos, ejecuciones, cargos o pagos originales.

Un índice único permite solo un cierre de reparación o cancelación por orden;
otro permite una sola entrega. No se completa artificialmente la auditoría de
órdenes anteriores. Una orden histórica Terminada/Cancelada sigue con ese estado
y sin un usuario/fecha de cierre inventados. Puede entregarse si cumple los
saldos; si nunca tuvo presencia ni movimientos físicos, no se inventa salida.
La entrega indica ese caso y conserva `id_salida=null`.

| Acción | Condiciones principales | Efectos |
| --- | --- | --- |
| Terminar reparación | Pendiente/En proceso; confirmar todos los pendientes autorizados actuales con motivo por partida | Estado Terminada + auditoría. Conserva deuda, pagos y ubicación |
| Cancelar | Orden abierta, cargos netos=0, cobrado neto=0, sin piezas históricas de destino incierto | Estado Cancelada + auditoría. Conserva ubicación y todos los efectos físicos previos |
| Entregar | Terminada/Cancelada, saldo pendiente=0 y saldo a favor=0, sin otra entrega | Auditoría separada; salida física si sigue dentro, o vínculo a la salida anterior |

La consulta y la confirmación usan los mismos cálculos financieros de Cobros:
no se suman ejecuciones ni distribuciones de reembolsos por segunda vez. Los
motivos de bloqueo indican **Ejecución** para cargos y **Cobros** para dinero.
Los cargos históricos sin vínculo no se convierten en ejecuciones autorizadas;
su regularización física/financiera posterior queda fuera de esta etapa.

Después del cierre los presupuestos y sus decisiones quedan de consulta para
impedir nuevas autorizaciones pendientes que no fueron revisadas. Los endpoints
antiguos ya no pueden asignar estados terminales ni reabrir una orden cerrada;
tampoco crearla ya cerrada o eliminar una orden cerrada. La edición de órdenes
abiertas conserva el cambio entre Pendiente y En proceso. Los endpoints de
movimiento rechazan reingresar un vehículo en una orden ya entregada.

Cobros mantiene sus permisos y operaciones. Una corrección financiera posterior
a una entrega puede producir deuda/saldo a favor: se muestra como siguiente paso
resolverlo en Cobros, sin borrar la entrega ni reabrir reparación. La entrega
comprueba los saldos al confirmarse; no prohíbe futuras correcciones financieras.

## Inventario: cancelaciones nuevas y anteriores

La fórmula previa excluía del consumo todas las órdenes Canceladas; aplicar esa
exclusión a cancelaciones nuevas repondría piezas dañadas o utilizadas sin un
movimiento que lo justificara. Ahora se distingue la existencia de una operación
**cancelar** registrada por `009`:

- Cancelación nueva auditada: se conserva el consumo bruto de sus ejecuciones y
  los reintegros aptos registrados. Su cambio de estado **no cambia disponibles**.
  Una pieza devuelta dañada permanece fuera de disponibilidad. Una ejecutada a
  precio cero también conserva su consumo. No se reintegra dos veces una apta.
- Cancelación anterior sin esa auditoría: se conserva exclusivamente la exclusión
  de cálculo que ya existía. Esto no acredita una devolución real. No se crean
  salidas, reintegros o responsables para justificarla. Resumen muestra un aviso
  cuando hay refacciones en una cancelación histórica de ese tipo.
- Orden abierta con cualquier `refaccionesorden.id_ejecucion IS NULL`: cancelación
  bloqueada porque no existe evidencia suficiente del destino de esas piezas,
  incluso si su precio es cero. No hay botón para inventar esa relación.

La revisión de catálogo confirmó un registro histórico de refacción excluido
por la regla previa. No se mostraron datos personales ni se modificó ese registro.
No se cambian compras, cantidades, precios, movimientos de devolución ni el
bloqueo que impide stock negativo. No existe vista SQL adicional que aplique
otra fórmula de existencias; las lecturas y validación comparten
`inventario.anotar_existencias`.

## Permisos, API y concurrencia

Consultar ciclo/historial exige sesión y `taller.view_recepciones`. Terminar,
cancelar y entregar exigen además `taller.add_recepciones`; superusuarios activos
pueden operar. Se reutilizan exactamente los permisos del grupo Recepción, sin
conceder permisos financieros ni asignar accesos nuevos. Liquidar o devolver dinero
sigue requiriendo los permisos de [Cobros](COBROS_Y_REEMBOLSOS.md).

- `GET /api/ciclo-ordenes/?id_orden=...`: resumen coherente, acciones y bloqueos,
  pendientes autorizados, situación física, siguiente paso e historial.
- `POST /api/ciclo-ordenes/`: orden, UUID v4 y tipo; para terminar admite observación,
  `confirmar_pendientes` y `pendientes_sin_ejecutar=[{id_partida,cantidad,motivo}]`;
  cancelar exige motivo; entregar exige `recibe_nombre` y admite observación.
- `GET /api/ciclo-ordenes/{uuid}/`: operación original inmutable. PUT/PATCH/DELETE
  no existen (405). No se admiten fecha, usuario, estado final ni salida del cliente.

Antes de escribir se verifica la conexión efectiva contra `.env.pruebas`.
`transaction.atomic` toma las llaves existentes en orden: stock `(74201,1)` →
compatibilidad → presupuestos → patio `(74203,1)` → fila de orden. Finanzas y
ajustes se coordinan por la misma primera llave. Patio y orden se bloquean antes
de comprobar o registrar salida. Se revalidan estado, saldos, pendientes y
presencia bajo esos bloqueos. Una falla revierte evento, estado, salida y
liberación de lugar, además de la clave. Se conserva la validación de stock final.

La primera solicitud exitosa devuelve 201. Misma clave/cuenta/cuerpo canónico:
200 y `repetida=true`, con el evento original, incluso si después se entregó.
La lista confirmada se ordena por partida; otra cuenta/cuerpo/tipo con esa clave
produce 409. Claves diferentes también se serializan contra el estado y las
restricciones únicas. Si cambian pendientes antes de confirmar, se rechaza la
lista obsoleta para revisarla, sin cerrar parcialmente.

React conserva cuerpo y clave antes del POST en `taller.ciclo.v1.{usuario}.{orden}`.
Bloqueo inmediato y botones deshabilitados evitan doble clic. Fallos de red,
JSON, servidor o sesión/permisos conservan la operación; rechazos definitivos
permiten revisarla. Comprueba que la sesión siga perteneciendo a la misma cuenta.
No se comparte esa cola entre navegadores. El historial se conserva en PostgreSQL;
la persistencia del reintento depende de conservar el perfil local del navegador.

## SQL, esquema y verificación

`database/changes/009_cierre_cancelacion_entrega.sql` está aplicado solo en pruebas.
Usa BEGIN/COMMIT, guardas exactas de destino, timeouts, FK/CHECK/UNIQUE y compara
el hash de las órdenes antes/después. Agrega la tabla y reemplaza la función del
trigger `orden_no_cancelar_ejecutada`, conservando su nombre histórico: ahora
exige auditoría al transicionar, impide reabrir y valida cargos/cobrado netos y
piezas históricas al cancelar. No migra estados ni crea eventos de órdenes previas.

En otra copia que tenga `001`–`008`, aplicar una sola vez:

```bash
backend/.venv/bin/python -B scripts/apply_test_sql.py database/changes/009_cierre_cancelacion_entrega.sql
backend/.venv/bin/python -B scripts/export_test_schema.py
```

No repetir el incremental ya aplicado ni ejecutar migraciones. La referencia
`database/schema.sql` refleja `001`–`009`, sin registros/propietarios/secretos.
`schema_baseline.sql` permanece intacto. El respaldo inicial no incluye estas
etapas; no se creó otro respaldo aquí. Para recuperar el estado actualizado,
respaldar pruebas en custom y verificar la restauración en otra base nueva,
además de fotos privadas según [Respaldo y pruebas](RESPALDO_Y_PRUEBAS.md).

Verificaciones satisfactorias:

- **33** pruebas en `scripts/check_ciclo.py`: 24 funcionales y nueve de concurrencia
  con conexiones independientes. Incluyen cierre con deuda, cobro posterior,
  pendientes/motivos/revisión obsoleta/versiones sustituidas, cancelación vacía,
  cargos/dinero pendientes, piezas históricas, devolución dañada/apta, consumo a
  precio cero, entrega con área/salida previa/histórica, permisos, CSRF, guardas,
  claves y endpoints antiguos. Fallos inyectados revierten cierre/clave y
  entrega/salida/lugar. Carreras de cierre/cancelación, ejecución/cierre,
  cobro/cierre, anulación/entrega, devolución/cancelación y salida/ingreso/entrega.
- `scripts/check_ciclo_http.py`: flujo real autenticado Vite → Django, recepción
  con área, presupuesto y ejecución parcial, confirmación de pendientes, terminar
  con deuda, cobrar después, entregar liberando lugar, replay sin salida duplicada,
  cancelar sin cargos, entrega tras salida previa y órdenes históricas.
- **146** pruebas de regresión: cobros 32, ajustes 23, ejecución 21, presupuestos 19,
  compatibilidad 13, áreas 20 y recepción 18. Los cierres ficticios de las pruebas
  previas usan ahora la acción auditada; ya no dependen del cambio de estado por
  PATCH ni de reabrir/cancelar una orden previamente terminada.
- Regresiones HTTP reales de Cobros y Áreas, adaptadas al cierre explícito.
- **18** pruebas JavaScript de conservación de solicitudes: seis de ciclo, seis
  financieras y seis de ejecución/ajustes. ESLint y compilación Vite satisfactorios.
- Django `check --settings=config.settings_test --database=default` sin incidencias.
  Conteos y hashes antes/después confirman conservación de datos existentes y
  retirada de fixtures/sesiones; no se imprimieron registros personales. Las
  secuencias pueden avanzar por los ensayos; no se reinician.

Quedan pendientes la revisión visual manual en móvil y simular una desconexión
real del navegador durante la confirmación. La entrega es un registro manual del
operador, no una firma electrónica ni verificación de identidad. No se conectan
servicios externos. Las reglas transaccionales cubren estas API; un rol con
escritura SQL privilegiada necesita sus propios controles administrativos.
