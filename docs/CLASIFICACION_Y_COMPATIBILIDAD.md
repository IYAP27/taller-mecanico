# Clasificación y compatibilidad de refacciones

Cambio `004`, aplicado exclusivamente a la copia elegida por
`backend/.env.pruebas`. El punto de control previo es
`checkpoint/antes-compatibilidad-20261108` sobre `056ab48`. Se conservan
`managed=False`, la configuración original y los datos anteriores. No se
instalaron dependencias ni se ejecutaron migraciones.

## Cambio de flujo desde SQL 006

La comparación y el catálogo se conservan. Las piezas se utilizan ahora desde
[Ejecución autorizada](EJECUCION_AUTORIZADA.md), revalidando compatibilidad y stock.
El CRUD de refacciones de orden queda de consulta; no se pueden crear/editar
cargos manuales para eludir la autorización. Las **13** pruebas actuales de
`check_compatibilidad.py` cubren catálogo/comparación; los casos de utilización,
stock, historia y concurrencia están en `check_ejecucion.py`. El script HTTP de
compatibilidad reutiliza `check_ejecucion_http.py`. Las **21** pruebas descritas
abajo son la evidencia histórica de la etapa anterior.

## Probar en pantalla

Conservar el backend actual con `config.settings_test` y recargar Vite. Si no
están activos, desde la raíz, en terminales separadas:

```bash
backend/.venv/bin/python -B backend/manage.py runserver 127.0.0.1:8000 --settings=config.settings_test
```

```bash
npm --prefix frontend run dev
```

Abrir `http://localhost:5173` e iniciar sesión con una cuenta activa existente.

1. En **Refacciones**, los registros anteriores aparecen **Sin clasificar**.
   No se dedujo compatibilidad a partir del nombre/código de las piezas.
2. Crear o editar una refacción: seleccionar **Universal**, **Específica por
   vehículo** o **Sin clasificar**. Universal muestra: “Universal declarada por
   el taller: verifica las especificaciones antes de usar”.
3. Para una específica usar **Agregar aplicación**: marca, modelo, año inicial,
   año final y motorización opcional. Pueden agregarse, editarse y quitarse varias
   aplicaciones antes de guardar todo en una sola operación. Cambiar a otra
   clasificación retira explícitamente sus aplicaciones del catálogo al guardar;
   el formulario lo advierte y conserva las validaciones históricas.
4. En **Vehículos**, capturar la motorización cuando se conozca; dejarla vacía si
   se desconoce. No se modifican automáticamente marca, modelo ni año existentes.
5. En **Inventario**, consultar clasificación y aplicaciones junto a las mismas
   cantidades de compras, asignaciones y disponibles de antes.
6. En **Órdenes → Refacciones**, se muestra el vehículo actual con marca, modelo,
   año y motorización. Elegir **Compatibles (incluye universales)**,
   **Universales** o **Todas**. La selección actual se conserva visible aunque
   no pertenezca al filtro. Cada opción indica su resultado; debajo se muestran
   aplicaciones y explicación.
7. Una incompatibilidad confirmada bloquea guardar. Para **Compatibilidad por
   verificar**, marcar la confirmación explícita y escribir una observación.
   La confirmación nunca se precarga desde un registro anterior. Si otra persona
   cambió el catálogo/vehículo, usar **Actualizar compatibilidad** y revisar otra
   vez; el servidor revalida toda escritura aunque se omita la interfaz.
8. En la tabla de piezas de la orden, abrir **Validación registrada** para ver
   la evidencia, fecha, usuario y observación de cada guardado. Las filas previas
   muestran **Sin evaluación histórica. Compatibilidad por verificar** hasta
   que una persona las edite explícitamente.

Las pruebas automatizadas usan únicamente marcas, modelos y piezas ficticias.
No se cargaron aplicaciones comerciales ni se declara correcta una compatibilidad
real. La comprobación visual interactiva de esta etapa, especialmente en móvil,
queda pendiente; el formulario usa la cuadrícula adaptable y el estilo existente.

## Comparación y significado de los resultados

Se reutilizan `vehiculos.marca` y `vehiculos.modelo` (texto hasta 50 caracteres)
y `vehiculos.anio` (entero); se agrega `motorizacion` opcional de hasta 100
caracteres. Los valores previos se conservan exactamente. Al comparar, se recortan
espacios externos, colapsan espacios repetidos y se convierte a mayúsculas.
Las aplicaciones nuevas se guardan con esa normalización. No hay corrección de
ortografía, sinónimos, marcas equivalentes, eliminación de acentos ni inferencias
por el nombre de una pieza. La motorización se compara como un descriptor completo.

| Declaración o información | Resultado |
|---|---|
| Universal | Compatible por declaración del taller, con nota para verificar especificaciones |
| Sin clasificar | Por verificar |
| Específica sin aplicaciones | Por verificar |
| Faltan marca, modelo o año | Por verificar para una específica |
| Coinciden marca, modelo y año dentro del rango inclusivo; aplicación sin restricción de motor o motor coincidente | Compatible |
| Coinciden marca, modelo y año pero la aplicación exige motor y el vehículo no lo tiene registrado | Por verificar |
| Ninguna aplicación coincide y los datos conocidos permiten descartar todas | Incompatible |

Basta una aplicación completamente coincidente. Una aplicación con motorización
vacía es una declaración del taller sin esa restricción; no significa que el
motor del vehículo se haya verificado. Si hay una candidata que requiere un motor
desconocido y ninguna coincide plenamente, se pide verificación. Escribir un valor
ficticio o un marcador como “desconocido” no sirve para identificar un motor:
cuando no se conozca, dejar el campo vacío.

Años entre 1900 y 2100, siguiendo el rango de captura existente de vehículos;
ambos extremos son obligatorios y el final no puede preceder al inicial. Marca y
modelo no pueden estar vacíos. Se rechazan duplicados por refacción, marca,
modelo, ambos años y motorización normalizados, tanto en la API como en SQL.
Rangos distintos pueden solaparse: no son duplicados exactos y la comparación
considera todas las aplicaciones. Solo las específicas admiten aplicaciones.

## Historia y permisos

Cada POST/PUT/PATCH exitoso de una pieza de orden registra una evaluación nueva
con valores copiados del catálogo y vehículo en ese momento, usuario de sesión,
fecha del servidor y observación. Se revalida incluso una edición de cantidad o
precio. Si está por verificar, debe confirmarse de nuevo; una confirmación nunca
permite saltarse una incompatibilidad conocida.

No se rellenaron evaluaciones para detalles anteriores. Cambiar el catálogo o
vehículo no reescribe detalles ni sus evaluaciones. Una edición explícita agrega
evidencia sin borrar las anteriores. La API ignora intentos de enviar historial,
usuario o fecha como autoridad. No existe API para editar/borrar la evidencia.
La acción previa de quitar una pieza sigue disponible: deja su evidencia
vinculada a la orden, con el identificador original del detalle, aunque el vínculo
al detalle eliminado quede nulo. No se eliminaron detalles existentes como parte
de este cambio. El historial de la tabla muestra las evaluaciones de sus detalles
vigentes; no se agregó una pantalla de auditoría de piezas retiradas.

Se mantienen los permisos anteriores del catálogo, vehículos y refacciones de
orden: **sesión autenticada**, con CSRF en escrituras. No se exige el rol Recepción
para estos módulos ni se amplían privilegios de cuentas. Los endpoints de áreas,
recepción y fotos conservan sus permisos particulares. La API rechaza solicitudes
sin sesión; ocultar un botón no constituye la protección.

## Transacciones, inventario y API

`InventarioProtegidoMixin` y su llave PostgreSQL `(74201,1)` no se modificaron.
Siguen realizando la validación de stock después de guardar dentro de la misma
transacción. Una falta de existencias revierte también la evidencia de
compatibilidad. Compras, cantidades, precios, fórmulas y reglas de cancelación
continúan iguales.

Se añade un bloqueo de compatibilidad `(74204,1)` antes de leer y validar las
escrituras de catálogo, vehículos, órdenes y piezas de orden. Impide que cambien
las aplicaciones o los datos del vehículo entre evaluación y guardado. El orden
de adquisición es inventario → compatibilidad → ubicación, cuando corresponda.
El catálogo no adquiere después el bloqueo de inventario. Los controles son para
las operaciones de la API; quien escriba directamente con SQL/ORM debe seguir
esas mismas transacciones y validaciones. Las restricciones SQL refuerzan rangos,
clasificación y duplicados, pero no sustituyen la validación de compatibilidad
entre varias tablas que hace la API.

Antes de cualquier escritura de los módulos ampliados, se comprueba el destino
efectivo frente a `.env.pruebas` y se rechaza la configuración original.

- `GET/POST /api/refacciones/` y `GET/PUT/PATCH /api/refacciones/{id}/`: agregan
  `clasificacion` y `aplicaciones` como una lista relacionada. En PATCH, omitir
  aplicaciones conserva las anteriores; proporcionarlas reemplaza la lista
  completa. Cada elemento debe incluir marca/modelo/ambos años, también en PATCH.
- `GET /api/refacciones/para-orden/?id_orden=ID&filtro=todas|compatibles|universales`:
  vehículo actual y catálogo con `compatibilidad.estado` y `motivo` en una lectura
  protegida. Un filtro inválido devuelve 400, una orden inexistente 404.
- `GET /api/refacciones/inventario/`: añade clasificación/aplicaciones; mantiene
  los cálculos existentes.
- Vehículos: nuevo campo opcional `motorizacion`; los payloads previos siguen
  siendo válidos y omitirlo al editar conserva su valor.
- `POST/PUT/PATCH /api/refaccionesorden/`: acepta `confirmar_compatibilidad` y
  `observacion_compatibilidad`. Devuelve `historial_compatibilidad` como solo lectura.
  Incompatible o falta de confirmación: 400 sin cambios parciales. Sin sesión o
  CSRF: 403. No se simulan listas vacías para esconder fallos.

## SQL, esquema y recuperación

`database/changes/004_clasificacion_compatibilidad.sql` está aplicado solo en
pruebas. Agrega clasificación con default `sin_clasificar`, motor vacío y las
tablas `aplicacionesrefaccion` y `validacionescompatibilidad`, con FK, CHECK e
índices. Compara hashes internos de los valores previos para abortar si algún
valor de refacciones, vehículos o detalles cambiara inesperadamente.

En otra copia que ya tenga `001`, `002` y `003`, aplicarlo una sola vez mediante:

```bash
backend/.venv/bin/python -B scripts/apply_test_sql.py database/changes/004_clasificacion_compatibilidad.sql
```

Después se actualizó `database/schema.sql` con el exportador de solo esquema,
revisado contra secretos; `schema_baseline.sql` permanece sin cambios. No cargar
la referencia completa sobre una base existente ni aplicar un incremental que
ya esté incluido. El respaldo inicial conserva el esquema anterior: para
recuperar la versión actual se necesita un respaldo reciente con sus datos y
las fotos privadas por separado. Véase [respaldo y pruebas](RESPALDO_Y_PRUEBAS.md).
No se creó un nuevo respaldo en esta etapa.

## Verificaciones realizadas

- **21 pruebas** de integración, con rollback por caso y limpieza de las fixtures
  confirmadas para carreras en conexiones independientes: registros previos,
  clasificación, varias aplicaciones, normalización, límites de años, motor,
  datos insuficientes, rangos/duplicados, PATCH incompleto, permisos, CSRF,
  rechazo de destino no autorizado, evidencia y conservación del historial.
- Stock insuficiente al agregar/editar: revierte detalle y evaluación; reducir
  o borrar compras asignadas sigue bloqueado; cancelar/reactivar conserva su
  regla de disponibilidad. En la carrera por la última unidad solo una asignación
  se confirma. Reclasificar frente a asignar produce evidencia coherente con el
  catálogo leído bajo bloqueo.
- Flujo HTTP real por Vite con sesión/CSRF: catálogo sin clasificar, confirmación,
  varias aplicaciones, filtros, edición, incompatibilidad, falta de stock,
  inventario y motorización. El script verifica proceso/configuración y destino
  antes de escribir; limpia sus propias filas y sesión ficticias.
- Regresiones: **20 pruebas** de áreas y **18 de recepción/fotos** satisfactorias.
- Django check con la base de pruebas, ESLint y compilación React satisfactorios.
- Las comprobaciones internas de conservación de filas existentes pasaron. No
  se mostraron datos personales ni secretos. Las secuencias de pruebas pueden
  avanzar por las inserciones de fixtures; no se reiniciaron.

Desde la raíz:

```bash
backend/.venv/bin/python -B scripts/check_compatibilidad.py
backend/.venv/bin/python -B scripts/check_compatibilidad_http.py
backend/.venv/bin/python -B backend/manage.py check --settings=config.settings_test --database=default
npm --prefix frontend run lint
npm --prefix frontend run build
```

El script HTTP requiere el backend de pruebas en 8000 y Vite en 5173.
Las pruebas cubren estos casos y las carreras indicadas; no representan una prueba
de carga global ni certifican compatibilidades mecánicas reales.
