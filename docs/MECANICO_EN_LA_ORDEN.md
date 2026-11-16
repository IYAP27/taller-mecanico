# Mecánico obligatorio antes de reparar

Corrección del flujo de demo del 10 de noviembre de 2026. Verificada únicamente
en `.env.pruebas`. La recepción conserva `id_mecanico=NULL`: no se cambió el
esquema, no hay SQL nuevo ni migraciones y se mantiene `managed=False`.
No se asignaron mecánicos a órdenes anteriores ni se modificó la base original.

## Uso desde el detalle

1. Recibir un vehículo como antes, con o sin fotos/área y sin pedir mecánico.
2. Abrir el detalle de esa orden. La cabecera muestra **Asignar mecánico** y
   explica el bloqueo de ejecución/cierre. Seleccionar un mecánico existente y
   guardar sin salir del detalle. Si el catálogo está vacío, registrar uno en
   Mecánicos y actualizar la lista.
3. Se actualizan el nombre, la lista de órdenes y las restricciones de Resumen
   y Ejecución. Ya se pueden registrar servicios realizados, piezas utilizadas
   y terminar la reparación, respetando las demás validaciones existentes.
4. Una orden sin reparación puede cancelarse y entregarse sin mecánico,
   conservando los requisitos de cargos/cobrado/saldos y ubicación existentes.
5. Las órdenes cerradas o entregadas permanecen de consulta. Si carecían de
   mecánico, se muestra ese dato histórico; no se ofrece asignación retroactiva.

Inicio: usar `--settings=config.settings_test` como indica el README y abrir
`http://localhost:5173`. No se requiere cambiar `.env` ni reiniciar la base.

## Validación y permisos

- `POST /api/ordenestrabajo/{id}/asignar-mecanico/`, cuerpo `{id_mecanico: entero}`:
  exige sesión/CSRF y los permisos existentes `view_recepciones` + `add_recepciones`
  o superusuario activo. Solo orden abierta, sin entrega. Devuelve la orden
  actualizada. Repetir la misma asignación no crea registros adicionales.
- Ejecución vuelve a leer/bloquear la orden y rechaza con 409 cualquier servicio
  o pieza nueva sin mecánico, sin crear cargo, consumo ni clave confirmada.
- Cierre incorpora el mismo bloqueo por falta de mecánico, incluso cuando se
  confirmen todas las partidas que se dejarían sin ejecutar.
- El CRUD antiguo tampoco permite cambiar mecánico sin los permisos de recepción.
  Sus órdenes cerradas siguen siendo de consulta y no se pueden reabrir.
- Asignación, ejecución, cierre y cambios de la orden comparten los bloqueos
  existentes y la fila de orden; las solicitudes concurrentes se revalidan.
- Una consulta idempotente de una ejecución anterior conserva su resultado;
  no cambia el historial ni vuelve a consumir stock. La regla aplica al registro
  de nuevas ejecuciones, no a reinterpretar las anteriores.

La cancelación/entrega no requiere mecánico. Una orden histórica Terminada sin
mecánico puede entregarse si cumple sus demás condiciones; no se completa su
mecánico ni se modifica su cierre anterior. Las correcciones de ejecución,
cobros, stock y ubicación conservan sus reglas.

## Comprobaciones

- `scripts/check_mecanico_orden.py`: **13 pruebas**: recepción/presupuesto opcionales,
  rechazo de ambos tipos de ejecución y cierre, asignación, precios/stock y flujo
  posterior, reintentos, permisos también por CRUD, datos inválidos, cancelación
  sin reparación, histórica entregada/terminada sin relleno, y dos carreras reales
  con conexiones independientes (asignación frente a ejecución/cancelación).
- **147 regresiones** de ejecución (21), ciclo (33), cobros (32), ajustes (23),
  áreas (20) y recepción/fotografías (18). Las fixtures que reparan ahora tienen
  un mecánico ficticio explícito; las que prueban recepción sin asignación lo
  conservan opcional. Se retiran mecánicos y demás datos propios al finalizar.
- Prueba integral HTTP real por Vite: **86 comprobaciones**, ampliada para fallar
  si se puede ejecutar/cerrar sin mecánico. Tras la asignación completa la misma
  orden con fotos, área, diagnóstico, autorización, servicio y pieza, cierre,
  pago, entrega y nuevas sesiones. Stock 3→2, saldo 0 y una sola salida.
- Regresiones HTTP de ejecución, ajustes, ciclo, cobros y áreas adaptadas para
  asignar el mecánico ficticio mediante la nueva acción antes de reparar/cerrar.
- Django check, ESLint y compilación Vite. Los registros existentes se conservaron
  mediante comparación de hashes/conteos; no se imprimieron datos personales.

No hay navegador disponible para renderizar la interfaz: falta la comprobación
visual manual de la asignación y su actualización en escritorio y móvil de 390 px.
