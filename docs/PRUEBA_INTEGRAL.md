# Prueba integral con una sola orden ficticia

Ejecutada el **10 de noviembre de 2026** contra la base efectiva de
`backend/.env.pruebas`: `taller_pruebas_20261107t213623z_3491c3`.
La base original no se modificó. Se verificaron conexión efectiva y configuración
del proceso Django que atiende al proxy de Vite antes de enviar escrituras.

Resultado: **86 comprobaciones satisfactorias** del recorrido HTTP real
`Vite:5173 → Django:8000 → PostgreSQL`, además del almacenamiento privado local.
Se usó **una sola orden** durante todo el caso. Las pruebas negativas no crearon
otras órdenes. No se usaron superusuarios ni se alteraron cuentas del taller.

## Caso recorrido y resultados

| Paso | Comprobación |
| --- | --- |
| Cliente y vehículo | Un cliente ficticio y un vehículo existente al recibir; se reutilizaron sus identificadores sin duplicarlos ni modificarlos durante el recorrido |
| Recepción | Una orden Pendiente, sin exigir mecánico; área ficticia con capacidad uno, ocupación uno y tres imágenes reales JPEG/PNG/WebP con descripciones |
| Fotografías | Lectura autenticada, contenido decodificable de 48 × 32 px, claves relativas únicas y cabeceras privadas; no disponibles por rutas públicas Django/Vite |
| Diagnóstico | Hallazgos y trabajo recomendado ligados a la misma orden, con usuario/fecha del servidor |
| Presupuesto | Una versión con un servicio de 250.35 y una refacción de 79.90; total Decimal de 330.25 generado por el servidor desde catálogos |
| Compatibilidad | Refacción específica con aplicación declarada; coincide marca/modelo normalizados, año y motorización del vehículo ficticio |
| Autorización | Decisión manual registrada; cotizar y autorizar conservaron stock tres y no crearon cargos |
| Asignación de mecánico | Recepción sin asignación; ejecución y cierre rechazados hasta asignar un mecánico desde la acción del detalle |
| Ejecución | Un servicio realizado y una pieza utilizada desde sus partidas; conservaron descripción, precio, versión y origen autorizados |
| Reintentos | Mismas claves devolvieron los resultados originales sin duplicar cargos, pago o salida; otra clave no permitió utilizar una segunda unidad de la partida ya agotada |
| Inventario | Stock inicial tres → final dos. Solo una pieza consumida; cierre, cobro y entrega no alteraron ese resultado |
| Cierre | Terminada con deuda de 330.25, sin pendientes autorizados; conservó la presencia y el área ocupada |
| Bloqueo de entrega | Rechazada antes de cobrar, con saldo pendiente |
| Cobro | Registrado por la cuenta de Cobros, por 330.25; un solo pago. Saldo pendiente y saldo a favor en 0.00 |
| Entrega | Registrada por Recepción; reparación sigue Terminada y entrega figura por separado. Liberó el área y dejó ocupación cero/cupo uno |
| Historial físico | Exactamente ingreso y una salida; repetir la entrega no duplicó la salida |
| Persistencia | Cerrar/iniciar sesiones nuevas y consultar de nuevo conservó recepción, hashes de imágenes, diagnóstico, contenido autorizado, dos ejecuciones, pago, saldos, cierre y entrega |

No se recapturaron cliente o vehículo en presupuesto/ejecución/cobro. Los POST de
ejecución contienen partida, cantidad y clave; no suministran descripción ni
precio. Los cargos sumaron el presupuesto una sola vez. El contenido emitido
permaneció igual; se excluyó de esa comparación solo la disponibilidad actual,
que correctamente pasó de tres a dos.

## Cuentas y permisos comprobados

Se crearon tres cuentas ficticias ordinarias y temporales, con contraseña aleatoria
en memoria; sus credenciales no se imprimieron ni versionaron:

- **Recepción:** miembro del grupo existente, que realmente tiene solo
  `taller.view_recepciones` y `taller.add_recepciones`. Pudo recibir, consultar
  fotos, diagnosticar, presupuestar, registrar decisión, ejecutar, cerrar y entregar.
  La API rechazó con 403 consulta financiera y POST de pago/anulación/reembolso.
- **Cobros:** no existe un grupo llamado Cobros en esta copia. Se asignaron
  directamente a la cuenta ficticia los permisos existentes `taller.view_pagos`
  y `taller.add_pagos`, sin modificar grupos ni concederlos a cuentas ordinarias
  existentes. Pudo consultar y cobrar. No pudo ver las fotos aun conociendo sus
  URLs, ni anular por el solo hecho de poder cobrar.
- **Sin permisos:** sesión válida sin permisos de recepción o finanzas; 403 al
  consultar fotos y metadatos privados, o consultar/registrar operaciones financieras.
  También se rechazó el acceso sin sesión. Las peticiones autenticadas de estas
  pruebas negativas llevaban su CSRF válido: el rechazo comprobado fue de permisos.

La carga sin CSRF se rechazó antes de crear la única orden. No se ampliaron accesos
ni se dejaron permisos de prueba asignados a usuarios existentes.

## Correcciones y conservación

La primera versión de esta prueba omitió exigir mecánico antes de reparar:
el caso pasó con 82 comprobaciones, pero esa omisión fue detectada en la demo.
Se corrigió la API/interfaz y se amplió el caso a 86 comprobaciones para rechazar
ejecución y cierre antes de asignarlo. Ver [Mecánico en la orden](MECANICO_EN_LA_ORDEN.md). En el primer
ensayo, el último GET de inventario del **script** conservaba como argumento por
defecto la sesión que acababa de cerrar. Respondió 403 correctamente. Se corrigió
el script para resolver la sesión nueva al consultar y se repitió el caso completo
con éxito. Esa corrección del script fue independiente de la regla de mecánico
incorporada después; el esquema, paquetes y configuración permanecen sin cambios.

Después de comprobar persistencia, se retiraron la orden ficticia, catálogos y
compra propios, cuentas, permisos temporales, sesiones y fotografías del caso.
La retirada de fotos usa el almacenamiento de Django y el diario durable existente;
no se borran archivos de otras recepciones. Los hashes/conteos de todas las tablas
y los metadatos de archivos privados previos coincidieron antes/después. No queda
esta orden disponible en la interfaz al terminar. Las secuencias pueden avanzar
por las pruebas; no se reiniciaron.

Django check, ESLint, compilación Vite y `git diff --check`: satisfactorios.

## Repetir la prueba

Con el backend iniciado mediante `config.settings_test` en 8000 y Vite en 5173:

```bash
backend/.venv/bin/python -B scripts/check_integral_http.py
```

El script verifica el destino y el proceso activo; solo crea datos propios de la
prueba, y los retira también ante fallos. No muestra cuerpos de error, secretos
ni registros del taller. Si faltan permisos reales de los roles, lo reporta como
fallo de comprobación; no amplía automáticamente permisos del grupo existente.

## Pendiente antes de preparar la demo

No hay herramienta de navegador disponible ni Chromium/Chrome/Firefox,
Playwright o Puppeteer instalados. No se instalaron paquetes. Esta ejecución
**no renderizó React**, no tomó capturas y no probó interacciones visuales. Las
nuevas sesiones HTTP comprueban persistencia, no equivalen a una recarga visual.

Comprobar manualmente en escritorio y a **390 px**:

1. Recepción: seleccionar vehículo y comprobar cliente visible, área/cupo,
   seleccionar varias fotos, revisar vistas previas, descripciones y quitar una
   selección antes de enviar. Confirmar que el teclado no tape los controles.
2. Recorrer las secciones de una sola orden: diagnóstico, presupuesto, decisión
   y ejecución, asignando antes un mecánico desde la cabecera. Verificar que se lean importes/compatibilidad y que no se pidan
   de nuevo cliente, vehículo, descripción o precio autorizados.
3. Leer los motivos de bloqueo de Cobros para Recepción y de entrega mientras
   haya deuda. Verificar botones deshabilitados, textos de confirmación y
   accesibilidad de las pestañas/tablas con desplazamiento a 390 px.
4. Iniciar sesión con una cuenta autorizada de Cobros, liquidar, volver a Recepción,
   entregar y confirmar el área libre y una sola salida. Revisar cambio de cuenta
   y que no permanezca visible contenido privado de una sesión anterior.
5. Recargar la página y reabrir el detalle: recepción/fotos, diagnóstico, versión,
   ejecución, pago y entrega siguen visibles con sus permisos. Verificar también
   sesión expirada, doble clic y una interrupción real de red con reintento de la
   misma clave, sin sustituir una operación incierta.

Antes de la demo deben seleccionarse deliberadamente sus cuentas y permisos de
Cobros; este ensayo no dejó una cuenta permanente ni creó ese grupo. Preparar
sus datos ficticios visibles después de esa validación. No usar la base original.
