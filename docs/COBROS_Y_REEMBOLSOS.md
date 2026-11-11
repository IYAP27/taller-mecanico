# Cobros, anulaciones y reembolsos

> Etapa posterior `009`: [Cierre, cancelación y entrega](CIERRE_CANCELACION_ENTREGA.md)
> reemplaza el bloqueo temporal de cancelación con acciones auditadas en Resumen.
> Terminar/cancelar ya no se hace por edición del estado. Las cancelaciones nuevas
> conservan consumo y reintegros; no reponen stock por cambiar el estado.


Etapa `008`, 10 de noviembre de 2026. Aplicada únicamente a la base configurada
en `backend/.env.pruebas`. Checkpoint `checkpoint/antes-cobros-20261110` sobre
`349c1d2`. La base original no se modificó. No se instalaron dependencias ni
se ejecutaron migraciones; todos los modelos nuevos conservan `managed=False`.

## Probar en pantalla

Si los procesos no están activos, desde la raíz en terminales separadas:

```bash
backend/.venv/bin/python -B backend/manage.py runserver 127.0.0.1:8000 --settings=config.settings_test
```

```bash
npm --prefix frontend run dev
```

Abrir `http://localhost:5173`, recargar la aplicación e iniciar sesión con un
superusuario activo o una cuenta con los permisos financieros descritos abajo.
Seleccionar **Órdenes → Abrir detalle → Cobros**. No reemplazar `.env` ni iniciar
esta revisión contra la base original.

1. En una orden con cargos ejecutados y saldo pendiente, registrar un pago
   parcial con **Efectivo**, **Tarjeta** o **Transferencia**; referencia y
   observación pueden quedar vacías. Fecha, hora y usuario los registra el
   servidor. El formulario no permite suministrarlos.
2. Registrar otro abono hasta liquidar. El servidor rechaza nuevos importes
   superiores al saldo, incluso si dos solicitudes vieron el mismo saldo.
   Un presupuesto o una autorización sin ejecución no habilita anticipos.
3. En el historial, **Anular registro** sirve para un pago registrado por error.
   Exige motivo y anula **todo** ese registro; no lo borra y no significa que
   se haya devuelto dinero. La confirmación explica que puede aumentar el saldo
   pendiente. No está disponible si el pago tiene algún reembolso.
4. Para producir saldo a favor en pruebas, usar una orden ficticia cobrada y
   una corrección/devolución válida desde Ejecución. La reducción del cargo no
   registra un reembolso. También se reconocen sobrepagos históricos, sin
   cambiar su importe ni atribuirles metadatos inexistentes.
5. Si ya se devolvió dinero realmente, elegir **Registrar dinero devuelto**.
   Indicar método, motivo y referencia opcional. Repartir el importe entre uno
   o varios pagos vigentes con disponibilidad. El total se obtiene de esa
   distribución; la API comprueba tanto la suma como los límites individuales
   y el saldo a favor. Es posible devolver solo parte del saldo.
6. Consultar los historiales de pagos, anulaciones y reembolsos, y sus efectos
   en cargos netos, cobrado neto, saldo pendiente y saldo a favor. No existen
   botones de edición o eliminación. Si falla una consulta se muestra el error.
7. Una solicitud incierta conserva su clave y cuerpo. Usar **Reintentar la misma
   operación**; no crear otra para intentar resolver un resultado desconocido.

Se pueden cobrar órdenes **Terminadas** que todavía tengan saldo. Se rechazan
nuevos cobros en **Canceladas**. Las anulaciones administrativas y los reembolsos
permiten resolver el historial financiero de cualquier estado, sin reabrir trabajo.
La cancelación de una orden con ejecuciones sigue prohibida aunque estén revertidas.

## Permisos y asignación deliberada

La inspección previa confirmó que no había permisos de pagos/cobros/reembolsos
en `auth_permission`. La antigua API de pagos admitía CRUD a cualquier sesión.
Ahora todas sus acciones se controlan en la API y no existe edición ni borrado.
El SQL crea los siguientes permisos sobre el content type `taller.pagos`, sin
asignarlos a grupos ni usuarios ordinarios:

| Acción | Permisos necesarios |
| --- | --- |
| Consultar pagos, anulaciones, reembolsos y panel Cobros | `taller.view_pagos` |
| Registrar pagos recibidos | `view_pagos` + `taller.add_pagos` |
| Anular un registro de pago | `view_pagos` + `taller.anular_pagos` |
| Registrar dinero reembolsado | `view_pagos` + `taller.reembolsar_pagos` |

Los superusuarios activos pueden realizar todas esas acciones. Tener únicamente
los permisos del grupo **Recepción** no habilita ninguna de ellas. No se modificó
ese grupo ni se creó un grupo financiero con miembros automáticos. La sesión
expone los indicadores `permisos_cobros`, sin concederlos. El resumen agregado de
la orden conserva su permiso de consulta autenticada anterior; el historial y
cada escritura financiera requieren los permisos de la tabla.

Para asignar permisos, un administrador autorizado puede usar el administrador
Django de **esta copia** (`/admin/`, Usuarios/Grupos), escogiendo explícitamente
las cuentas responsables. Si se utiliza shell, verificar el destino dentro de
una transacción antes de escribir. Ejemplo deliberado para una cuenta existente:

```bash
backend/.venv/bin/python -B backend/manage.py shell --settings=config.settings_test
```

```python
from django.db import transaction
from django.contrib.auth.models import User, Permission
from taller.recepcion_permissions import verify_test_database

with transaction.atomic():
    verify_test_database()
    usuario = User.objects.get(pk=int(input('ID de la cuenta autorizada: ')))
    # Ajustar la lista a las facultades expresamente autorizadas para esa cuenta.
    codigos = ['view_pagos', 'add_pagos']
    permisos = Permission.objects.filter(
        content_type__app_label='taller', content_type__model='pagos',
        codename__in=codigos,
    )
    assert permisos.count() == len(codigos)
    usuario.user_permissions.add(*permisos)
```

Este procedimiento no se ejecutó para usuarios ordinarios. Cerrar/iniciar sesión
o recargar después de una asignación administrativa. No se deben conceder los
permisos de reembolso o anulación por defecto a quien solo necesita cobrar.

## Historial y cálculos

`pagos` mantiene sus columnas y sus filas originales. Una tabla relacionada
`registroscobro` aporta la procedencia de los pagos nuevos, sin completar los
anteriores artificialmente. Para un pago anterior se conserva `fecha` y se
responden usuario, hora, referencia, observación y clave como `null`. Se muestra
**Anterior, sin atribución nueva**. Los pagos nuevos se etiquetan **Registrado en
Cobros**, con metadatos del servidor; su fecha corresponde a Ciudad de México.

Se agregan cinco tablas sin datos ficticios ni backfill:

- `operacionescobro`: UUID v4 único, tipo, orden, solicitud canónica, fecha y usuario.
- `registroscobro`: vínculo único al pago nuevo, operación, referencia y observación.
- `anulacionespago`: vínculo único al pago original, operación, importe original y motivo.
- `reembolsos`: operación, importe, método, motivo y referencia del dinero devuelto.
- `aplicacionesreembolso`: distribución positiva del reembolso entre pagos de la misma orden.

Las FK compuestas impiden mezclar órdenes en vínculos financieros. Las
restricciones SQL comprueban importes positivos, métodos, motivos, tipos, UUID y
unicidad. La agregación de límites y la inmutabilidad se hacen en la API bajo
bloqueo. No hay endpoints CRUD para esas tablas de soporte ni registros
financieros editables en el administrador del proyecto.

Todos los cálculos definitivos usan `Decimal` en el servidor:

```text
Cargos netos = servicios y refacciones originales - ajustes financieros
Pagos vigentes = pagos originales - anulaciones de registros
Cobrado neto = pagos vigentes - reembolsos
Saldo pendiente = máximo(cargos netos - cobrado neto, 0)
Saldo a favor = máximo(cobrado neto - cargos netos, 0)
```

Se suma cada reembolso una sola vez desde su cabecera; no se vuelven a sumar
sus aplicaciones. Una anulación usa el monto original íntegro, sin tocar la fila
del pago. Si hay cualquier reembolso vinculado, no se permite anular ese pago,
ni siquiera su remanente. No se implementaron anulaciones parciales.

El saldo a favor puede originarse por ajustes de ejecución o por pagos históricos.
El reembolso no cambia los cargos; la devolución de piezas no cambia el libro
financiero de cobros. El resumen, Ejecución y Cobros comparten los mismos cálculos.
`pagos_recibidos` sigue siendo el total histórico bruto para compatibilidad;
`cobrado_neto` es el que se usa para el saldo. Se exponen también
`total_anulado`, `pagos_vigentes` y `total_reembolsado`.

## API, transacciones y reintentos

- `GET /api/cobros/?id_orden=...`: estado, permisos, usuario actual, resumen e historiales coherentes.
- `GET /api/pagos/?id_orden=...` y `GET /api/pagos/{id}/`: consulta protegida.
- `POST /api/pagos/`: orden, monto, método, referencia/observación opcionales, UUID v4.
- `GET/POST /api/anulaciones-pago/`: POST orden, pago, motivo y UUID v4.
- `GET/POST /api/reembolsos/`: POST orden, monto, método, motivo, referencia opcional,
  aplicaciones `[{id_pago, monto}]` y UUID v4; máximo 200 pagos distintos por operación.
- Las consultas de listas requieren `id_orden`. Los detalles de anulaciones y
  reembolsos admiten GET. PUT, PATCH y DELETE devuelven 405, incluso para superusuarios.

Las escrituras exigen sesión y CSRF. Se rechazan campos adicionales como fecha,
usuario o importes calculados suministrados por el cliente. Los cobros individuales
conservan el límite de `pagos.monto numeric(10,2)`; importes positivos con hasta
dos decimales. Los reembolsos admiten un total `numeric(24,2)`, distribuido en
importes compatibles con cada pago.

Antes de cualquier escritura se verifica la conexión efectiva contra `.env.pruebas`.
Cada operación usa `transaction.atomic`, el bloqueo compartido de stock
`(74201,1)`, después compatibilidad/presupuestos y finalmente `SELECT FOR UPDATE`
de la orden y los pagos pertinentes. Son los mismos bloqueos de ejecución y
ajustes. No se modifica su fórmula de existencias. Se conservó la serialización
global existente; puede limitar rendimiento con muchos cobros simultáneos.

Se revalidan saldo, estado, anulación y disponibilidad después de adquirir los
bloqueos. Operación, pago/metadatos o reembolso/distribución se confirman juntos.
Ante fallo se revierte también la clave. Solicitudes simultáneas se serializan:
solo una puede ocupar el último saldo o anular/reembolsar un importe disponible.

La clave es única entre las tres operaciones financieras y se vincula a la cuenta,
orden, tipo y cuerpo canónico; importes se normalizan a dos decimales y la
distribución se ordena por pago. Primer éxito 201; reintento idéntico 200 con
`repetida=true` y el resultado original inmutable, incluso si el estado o saldo
cambió después. Clave reutilizada con otro usuario, tipo o cuerpo: 409.

React guarda tipo, cuerpo y clave antes de enviar en almacenamiento local,
separados por cuenta y orden (`taller.cobros.v1...`). Un bloqueo inmediato y el
botón deshabilitado evitan doble clic. Errores de red, JSON, 5xx o sesión/permisos
conservan la solicitud. Los rechazos definitivos 400/404/405/409/422 permiten
preparar otra solicitud. Se comprueba la cuenta de la sesión antes de enviar.
No se puede sustituir una operación incierta por otra nueva. No borrar los datos
del navegador hasta resolverla; otra instalación/navegador no comparte esa cola.

## SQL, esquema y recuperación

Archivo `database/changes/008_cobros_reembolsos.sql`: BEGIN/COMMIT, guardas exactas
de destino y timeouts; no borra ni actualiza pagos. Verifica su hash agregado
antes/después y crea únicamente relaciones, restricciones, índices y los permisos
sin asignación. Se aplicó solo a pruebas. En otra copia con `001` a `007`, una vez:

```bash
backend/.venv/bin/python -B scripts/apply_test_sql.py database/changes/008_cobros_reembolsos.sql
backend/.venv/bin/python -B scripts/export_test_schema.py
```

No repetir un SQL ya aplicado. `database/schema.sql` refleja `001`–`008`, fue
exportado sin datos, propietarios ni secretos; `schema_baseline.sql` se conserva.
Los permisos se crean explícitamente mediante SQL y no están incluidos como
filas en un dump de solo esquema: usar los scripts versionados o restaurar un
respaldo completo para reproducirlos. No usar migraciones para esta etapa.

El respaldo inicial es anterior a estas mejoras. Para recuperar el estado actual
se necesita un respaldo custom nuevo de pruebas, verificado restaurándolo en
otra base nueva, y respaldo separado de fotos privadas, según
[Respaldo y pruebas](RESPALDO_Y_PRUEBAS.md). No se creó otro respaldo en esta etapa.
No revertir borrando el historial: cualquier recuperación debe preservar todas
las operaciones financieras registradas después de la instantánea.

## Verificaciones realizadas y límites

- `scripts/check_cobros.py`: **32 pruebas** (22 funcionales y 10 de concurrencia),
  con conexiones independientes, abonos/liquidación, decimales, sobrepagos,
  históricos, motivos y campos, permisos por acción, Recepción sin acceso,
  superusuario, sesión/CSRF, guardas, pagos cerrados/cancelados, anulaciones,
  distribución entre pagos, límites individuales y globales, reintentos y claves
  ligadas a usuario/cuerpo/tipo. Fallos inyectados prueban rollback de pago,
  metadatos, reembolso, aplicaciones y clave.
- Carreras: doble pago, sobrepago con claves distintas, doble anulación, doble
  reembolso, dos reembolsos por el último saldo a favor o remanente de un pago,
  anulación frente a reembolso, cobro/reembolso frente a ajuste de ejecución y
  cancelación frente a cobro, respetando las reglas de cancelación anteriores.
- `scripts/check_cobros_http.py`: recorrido real por Vite, sesión/CSRF, rechazo de
  Recepción sin permisos, presupuesto/ejecución, cobros y liquidación, anulación,
  corrección de ejecución, reembolso parcial entre pagos, saldo final coherente,
  orden terminada y orden cancelada con pago histórico. Datos ficticios y sesión
  retirados. Consulta de ubicación comparada sin confundirla con el estado de reparación.
- Regresiones: ajustes **23**, ejecución **21**, presupuestos **19**,
  compatibilidad **13**, áreas **20**, recepción **18**: **114** pruebas.
  Algunas comprobaciones antiguas asumían tablas nuevas vacías; ahora comprueban
  únicamente sus fixtures para convivir con ejecuciones/ajustes previos reales de pruebas.
- **12** pruebas de React/Node: seis de conservación de operación financiera,
  rutas aceptadas y suma de vista previa; seis de ejecución/ajustes existentes.
- Django `check --settings=config.settings_test --database=default`, ESLint y
  compilación Vite: satisfactorios. Comparaciones de conteos y hashes de registros
  antes/después confirman conservación y retirada de fixtures; no se imprimen filas.
  Las secuencias pueden avanzar por pruebas con rollback; no se reinician.

La devolución de dinero es una declaración manual del operador: no se comprueba
con el banco, no se conecta pasarela ni se produce una transferencia. No hay
comprobante fiscal, anticipos, conciliación bancaria, reversión de reembolsos,
ni tratamiento nuevo de cierre/entrega/cancelación. La protección transaccional
se aplica a estas API; un rol con escritura SQL directa mantiene su capacidad de
alterar registros y exige control administrativo. Queda pendiente la validación
visual manual en móvil y simular una interrupción real de red en navegador;
se verificaron automatizadamente persistencia de solicitudes e idempotencia.
