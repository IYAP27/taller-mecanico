# Diagnóstico, presupuesto y decisión del cliente

El cambio `005` se aplicó únicamente a la base seleccionada por
`backend/.env.pruebas`. Punto de control previo:
`checkpoint/antes-presupuestos-20261109`, sobre `44aa2b9`.
Se conservaron el esquema y los registros de la base original. No se ejecutaron
migraciones ni se instalaron paquetes.

## Etapa posterior: ejecución

Desde SQL `006`, [Ejecución autorizada](EJECUCION_AUTORIZADA.md) permite registrar
servicios realizados y piezas utilizadas. Cotizar/autorizar siguen sin generar
cargos. Los antiguos formularios de cargos son de consulta. Si ya existen
ejecuciones, una nueva versión empieza vacía y requiere revisar el alcance
adicional, sin copiar pendientes. Las verificaciones de esta página describen
la etapa `005`; el documento nuevo explica el flujo actual y sus pruebas.

## Probar el flujo en pantalla

Abrir `http://localhost:5173`, recargar e iniciar sesión con una cuenta que ya
tenga permisos del grupo **Recepción** o con un superusuario. No se concedieron
permisos a cuentas existentes. Los procesos de desarrollo se iniciaron para la
verificación HTTP con la base de pruebas. Si siguen activos, no iniciar otros
en los mismos puertos. Para arrancarlos desde la raíz en terminales separadas:

```bash
backend/.venv/bin/python -B backend/manage.py runserver 127.0.0.1:8000 --settings=config.settings_test
```

```bash
npm --prefix frontend run dev
```

1. En **Órdenes de trabajo**, pulsar **Abrir detalle**. Las secciones son
   **Resumen**, **Recepción**, **Ubicación**, **Diagnóstico**, **Presupuesto**,
   **Servicios ejecutados**, **Refacciones asignadas** y **Pagos**. Reutilizan
   los componentes previos; Recepción ya no repite el formulario de ubicación
   dentro de este detalle. El cliente y vehículo se toman de la orden.
2. En **Diagnóstico**, registrar hallazgos y trabajo recomendado opcional.
   No se pide fecha ni usuario. Los registros anteriores se conservan; las
   correcciones se agregan como una entrada nueva, sin borrar el antecedente.
3. En **Presupuesto**, crear un borrador vacío y agregar partidas de servicio o
   refacción usando sus catálogos. Ajustar descripción, cantidad entera y precio
   unitario. El precio del catálogo se propone al seleccionar, pero puede
   cambiarse para cotizar. No se añaden impuestos ni descuentos.
4. Las piezas muestran compatibilidad y disponibilidad actual. Puede cotizarse
   una cantidad superior a las existencias. Una incompatibilidad conocida se
   rechaza; un caso por verificar requiere confirmación explícita con observación.
5. Pulsar **Guardar borrador** para obtener subtotales y total calculados por
   el servidor. Los importes visibles se identifican como **guardados**: los
   cambios sin guardar no recalculan ni emiten un total por JavaScript.
6. Pulsar **Emitir versión para el cliente**. No envía mensajes. La versión
   queda **Pendiente de autorización** y su contenido deja de ser editable.
   Deben guardarse primero los cambios pendientes. No se puede emitir vacía.
7. Registrar la decisión comunicada: **Autorizado** o **Rechazado**, nombre de
   quien decide, medio (teléfono, WhatsApp o presencial) y observación opcional.
   Fecha y usuario que registra la comunicación provienen del servidor/sesión.
   Es un registro manual: no es una firma ni comprobación de identidad.
8. Para cambios posteriores, elegir **Crear nueva versión desde esta** o crear
   un borrador vacío. Solo puede haber un borrador por orden. Crear el borrador
   deja vigente la versión emitida anterior; **emitirlo** sustituye la vigente,
   conservando su contenido, decisión e historial. Las versiones se consultan
   con los botones superiores y el historial de cada una.
9. Volver a **Resumen**, **Refacciones asignadas**, **Servicios ejecutados** y
   **Ubicación**: cotizar y autorizar no cambian el total actual de la orden,
   las piezas asignadas, el stock, pagos, estado de reparación ni salida física.

El formulario se adapta a la cuadrícula móvil del proyecto y las secciones se
ajustan en varias filas. La validación visual interactiva, especialmente en
móvil, queda pendiente. Los cambios sin guardar deben guardarse antes de salir
de la sección; no hay guardado automático ni emisión por mensajes/PDF.

## Diagnósticos y registros anteriores

Se amplió `diagnosticos.descripcion` de 200 a 5000 caracteres como hallazgos.
Se agregaron `trabajo_recomendado` (hasta 5000, opcional), `registrado_en`
(fecha/hora) y `usuario`. La fecha previa se conserva. En los registros
anteriores el trabajo recomendado queda vacío y usuario/fecha-hora quedan nulos:
no se inventa quién ni a qué hora los capturó.

Las entradas nuevas reciben la fecha local de Ciudad de México y fecha/hora del
servidor. El endpoint mantiene GET/listado y POST; ya no permite editar ni
eliminar entradas. Una corrección es una entrada adicional. Se reutilizó el
serializador y el componente de diagnóstico existentes. No se generaron
presupuestos ni diagnósticos para órdenes previas.

## Permisos existentes

| Cuenta/permisos previos | Consultar diagnóstico/presupuesto | Diagnosticar, crear/editar borrador, emitir y registrar decisión |
|---|---|---|
| Sin sesión o cuenta sin permisos de recepción | No | No |
| Solo `taller.view_recepciones` | Sí | No |
| `taller.view_recepciones` y `taller.add_recepciones` (grupo Recepción) | Sí | Sí |
| Superusuario activo | Sí | Sí |

Todas las acciones se comprueban en la API, con autenticación de sesión y CSRF
en escrituras. Los controles ocultos del formulario no sustituyen los permisos.
No se crearon permisos nuevos ni se asignaron grupos automáticamente.
El endpoint antiguo de diagnóstico antes permitía cualquier sesión autenticada:
esta etapa lo restringe al alcance explícito de recepción para conservar el
control del flujo. No hay una relación entre cuentas y mecánicos que permita
inferir permisos por la asignación de un mecánico a la orden. Si se requieren
roles técnicos distintos, deben definirse antes de concederlos.

Los permisos de servicios, refacciones ejecutadas y pagos se conservan tal como
estaban. Los permisos particulares de recepción/fotos y ubicación tampoco cambian.

## Versiones, importes y evidencia

Tablas nuevas, todas con modelos `managed=False`:

- `presupuestos`: orden, versión, revisión para control de cambios, estado,
  fechas/usuarios de creación/emisión, origen de una copia, contexto y total.
- `partidaspresupuesto`: catálogo relacionado, descripción y código copiados,
  cantidad, precio, subtotal y evidencia de compatibilidad.
- `decisionespresupuesto`: una decisión como máximo por versión, persona,
  medio, observación, fecha y usuario que registra la comunicación.
- `eventospresupuesto`: creación, guardados, emisión, decisión y sustitución,
  con fecha, usuario y estados anterior/nuevo.

Cada orden puede tener un borrador y una versión emitida vigente, reforzados por
índices UNIQUE parciales. Las versiones tienen número único por orden. Una
versión rechazada sigue siendo la última vigente hasta que otra la sustituye.
Los estados del presupuesto son independientes de los estados de reparación.

La API solo modifica partidas de borrador. Después de emitir, descripciones,
precios, cantidades, total, contexto y evidencia de esa versión quedan fijos;
las únicas transiciones son decidir mientras está pendiente o sustituirla al
emitir otra versión. La decisión original no desaparece si luego se sustituye.
No hay endpoints para borrar presupuestos, partidas emitidas, decisiones ni eventos.

Cantidad: entero positivo, siguiendo los detalles ejecutados existentes. Precio:
Decimal con dos decimales y límites del catálogo actual (0 a 99999999.99).
Subtotales y total usan Decimal y almacenamiento `numeric(24,2)`; el cliente no
puede imponer totales. Hasta 200 partidas por versión. No se repite un mismo
servicio/refacción: se ajusta su cantidad. No se añadieron cálculos fiscales.

El precio y la descripción cotizados se conservan incluso si el catálogo cambia
antes de emitir; al emitir se vuelve a validar **compatibilidad**, sin reemplazar
el precio por el precio de venta actual. La validación reutiliza
`validar_asignacion`, con las mismas reglas de clasificación, marca/modelo, años
y motorización. La evidencia se congela al emitir. La confirmación de un caso
por verificar se captura al guardar el borrador y se comprueba otra vez al emitir;
si el catálogo cambió de compatible a desconocido/incompatible, puede ser necesario
corregir el borrador antes de emitirlo. Copiar una versión no copia una autorización
ni una confirmación explícita de compatibilidad: esas confirmaciones se reinician
y la partida copiada se marca por revalidar hasta guardar o emitir correctamente.

La disponibilidad que se muestra es **actual e informativa**, incluso al mirar
una versión histórica; no forma parte de su contenido congelado ni promete stock.
No se exigen existencias y no se crean reservas. No se crean filas en
`detalleorden`, `refaccionesorden` o `pagos`. El mecanismo de inventario existente
y su bloqueo no se alteraron. Cambiar el vehículo de una orden con presupuestos
se rechaza para conservar el vínculo; actualizar sus datos mantiene el contexto
histórico de lo emitido.

## Transacciones y concurrencia

Antes de escribir se verifica la conexión efectiva contra `.env.pruebas` y se
rechaza el destino original. Los cambios usan una transacción y el bloqueo de
compatibilidad `(74204,1)`, seguido del bloqueo de presupuestos `(74205,1)`.
La API lee estado y revisión **después de adquirirlos**; no se reutiliza un estado
que estaba en la pantalla. No adquiere el bloqueo de inventario ni lo usa como
reserva. La lectura informativa de disponibilidad no modifica cantidades.

Guardar/emitir/decidir exige la revisión recibida del servidor. Una revisión
obsoleta, una versión ya emitida, una segunda decisión o un segundo borrador
reciben 409. Los campos inválidos o incompatibilidades reciben 400; una referencia
inexistente 404; falta de sesión/permisos/CSRF 403. Una operación fallida revierte
partidas, cabecera, eventos y sustituciones de esa operación.

Las decisiones contradictorias simultáneas se serializan: solo una se confirma.
Emitir una nueva versión y decidir sobre la anterior también se serializan: si la
decisión llega primero se conserva antes de sustituir; si la sustitución llega
primero, decidir la anterior recibe 409.

Las reglas de transición e inmutabilidad se aplican en la API; SQL refuerza FK,
valores de estado, integridad de partidas/subtotales, versión única y límites de
borrador/vigente/decisión. No se agregaron triggers que cambien inventario o estados.
Un acceso administrativo directo a PostgreSQL debe respetar el flujo y las
transacciones; esta etapa no crea un mecanismo de auditoría frente a un administrador
que modifique datos fuera de la API.

## API

| Ruta | Acción |
|---|---|
| `GET /api/diagnosticos/?id_orden=ID` | Entradas anteriores y nuevas de la orden |
| `POST /api/diagnosticos/` | Hallazgos (`descripcion`) y trabajo recomendado; fecha/usuario del servidor |
| `GET /api/presupuestos/?id_orden=ID` | Versiones, partidas, decisiones e historial |
| `POST /api/presupuestos/` | Crear borrador vacío o con partidas para una orden |
| `GET /api/presupuestos/{id}/` | Consultar versión completa |
| `PUT/PATCH /api/presupuestos/{id}/` | Reemplazar partidas del borrador, enviando `revision` |
| `POST /api/presupuestos/{id}/emitir/` | Emitir borrador con `revision` |
| `POST /api/presupuestos/{id}/nueva-version/` | Copiar versión emitida a un borrador nuevo |
| `POST /api/presupuestos/{id}/decision/` | Registrar decisión con `revision`, `decision`, `persona`, `medio`, `observacion` opcional |

Una partida acepta `tipo` (`servicio`/`refaccion`), el ID del catálogo correspondiente,
`cantidad`, `precio_unitario` y `descripcion`. Si se omiten precio/descripción se
copian del catálogo al guardar. Para piezas por verificar se envían también
`confirmar_compatibilidad=true` y `observacion_compatibilidad`. PUT y PATCH reciben
la lista **completa** de partidas, no cambios parciales ambiguos. Los campos de
autoría, fechas, estado y total enviados por el cliente no sustituyen los del servidor.
Los importes se devuelven como cadenas decimales.

## SQL y referencia del esquema

`database/changes/005_diagnostico_presupuesto_autorizacion.sql` se ejecutó una
sola vez en pruebas con `scripts/apply_test_sql.py`. Es transaccional y compara
internamente los valores previos de diagnósticos y órdenes para abortar ante una
alteración inesperada. No inserta presupuestos, decisiones, datos fiscales ni
usuarios/permisos de ejemplo.

En otra copia que ya tenga `001` a `004`, aplicar una vez:

```bash
backend/.venv/bin/python -B scripts/apply_test_sql.py database/changes/005_diagnostico_presupuesto_autorizacion.sql
```

Se actualizó `database/schema.sql` mediante `scripts/export_test_schema.py`, con
solo esquema, destino verificado y revisión de secretos; `schema_baseline.sql`
permanece igual. No cargar la referencia completa sobre una base existente ni
repetir incrementales ya aplicados. Los respaldos iniciales son anteriores a
estas mejoras: para recuperar el estado actual se necesita un respaldo nuevo de
la copia y sus fotos privadas por separado. No se creó otro respaldo en esta etapa.

## Pruebas realizadas y límites

- **19 pruebas** de diagnóstico/presupuesto: compatibilidad con registros viejos,
  totales decimales, precios/descripciones congelados, campos/duplicados,
  revisiones, borrador vacío, revalidación de compatibilidad, permisos por acción,
  CSRF, errores sin cambios parciales, versiones, decisiones e historia.
- Cuatro carreras con conexiones independientes: autorizar contra rechazar,
  autorización duplicada, doble emisión y emitir versión nueva contra decidir la
  anterior. Solo se confirma la operación permitida por el estado vigente.
- Presupuestar por encima de existencias y autorizar conserva, por comprobación
  interna, stock, servicios/piezas ejecutadas, pagos, saldo, ubicación y estado.
- HTTP real por Vite con sesión y CSRF: recepción real ficticia y su orden,
  ubicación, diagnóstico, cotización sin stock, emisión, autorización, versión
  nueva y rechazo. El backend activo se verificó como `config.settings_test`.
- Regresiones: **21 pruebas** de compatibilidad/stock, **20 de áreas** y **18 de
  recepción/fotos** satisfactorias.
- Django check con la copia, ESLint y compilación React satisfactorios.
- Los hashes internos de registros anteriores coinciden tras las pruebas y las
  filas ficticias propias se retiraron. Las secuencias pueden avanzar; no se
  reiniciaron ni se imprimieron registros personales o credenciales.

```bash
backend/.venv/bin/python -B scripts/check_presupuestos.py
backend/.venv/bin/python -B scripts/check_presupuestos_http.py
backend/.venv/bin/python -B backend/manage.py check --settings=config.settings_test --database=default
npm --prefix frontend run lint
npm --prefix frontend run build
```

El script HTTP requiere procesos escuchando en 8000/5173 y se detiene si el PID
o configuración del backend no corresponden a lo verificado. Los scripts usan
la base exacta de `.env.pruebas`, rollback por caso y limpieza explícita de sus
fixtures para las pruebas simultáneas.

No hay conversión de partidas autorizadas a ejecución, reservas, pagos nuevos,
salidas físicas, cambios automáticos de reparación, envíos de mensajes, firma,
PDF, impuestos ni descuentos. El bloqueo es global para este flujo, apropiado
para la copia actual; no se realizó una prueba de carga global ni una auditoría
de todas las operaciones del sistema. La comprobación visual interactiva de esta
etapa sigue pendiente.
