# Legibilidad y flujo antes del despliegue

Cambios del 10 de noviembre de 2026 limitados al frontend. Se conservaron los
cambios existentes en el proyecto. No se modificaron backend, esquema,
configuración de conexión, permisos ni cálculos financieros/inventario.

## Lectura y colores compartidos

`index.css` define una escala común y `App.css` la reutiliza:

| Uso | Tamaño |
| --- | --- |
| Texto, formularios y navegación principal | 16 px |
| Tablas y sus acciones | 15 px |
| Ayuda, pies y etiquetas auxiliares | Al menos 14 px |
| Títulos de sección | 20–24 px o mayores según jerarquía |

Se eliminaron las reglas repetidas de 10–13 px. Interlineado base 1.6, controles
con interlineado 1.5 y zonas de pulsación de al menos 44 px. Más separación entre
campos y grupos. Gris oscuro `#252a34` para texto principal y `#4b5563` para texto
secundario. Se conserva el carmesí `#9e1b2a` y hover `#811623` para acciones
principales/estados activos; avisos generales y acciones secundarias quedan
neutros. Los controles deshabilitados no atenúan todo el contenido mediante
opacidad: usan texto gris legible sobre fondo claro.

Se calcularon **41 combinaciones** de primer plano/fondo de la paleta compartida,
con linealización sRGB y relación `(L_mayor + 0.05) / (L_menor + 0.05)`. Todas
superan 4.5:1; mínimo observado **5.11:1**. Blanco sobre carmesí: **7.94:1**;
blanco sobre hover: **10.13:1**. Se incluyen superficies claras, tablas, avisos,
controles inactivos, barra lateral y acceso. Esto comprueba los valores de color;
no sustituye revisar el estilo realmente compuesto en el navegador.

Las tablas conservan su propio desplazamiento horizontal y ancho máximo; no se
oculta el desbordamiento de toda la página. Formularios, leyendas y botones
admiten ajuste al ancho, líneas múltiples y una columna en móvil. Se mantienen
indicadores de foco. Las ayudas, fotos y avisos no dependen de texto diminuto.

## Acción principal de la orden

Se mantiene el aviso único **Entrega registrada**, con fecha y receptor, sin
reponer botones terminales en órdenes entregadas. Los accesos de consulta siguen
respetando permisos.

- Orden abierta sin mecánico y cuenta con permiso: **Asignar mecánico** destacado
  en la cabecera visible del Resumen.
- Saldo pendiente o saldo a favor y permiso de consulta financiero: **Ir a Cobros**
  destacado entre los accesos de revisión.
- Orden terminada/cancelada, saldos resueltos y entrega permitida por la API:
  **Registrar entrega** destacado en sus acciones.

La interfaz no concede permisos ni sustituye validaciones del servidor. En las
entregadas no se crea otra acción principal; se conserva la consulta e historial.

## Registrar vehículo y cliente desde recepción

**Órdenes → Recibir vehículo → Registrar vehículo → Registrar cliente**.
Se reutilizan los componentes de Vehículos y Clientes en modo de alta; no se
copiaron formularios ni validaciones de campos. Se puede abrir recepción aunque
aún no haya vehículos registrados.

1. La recepción mantiene montado su formulario al abrir el alta de vehículo:
   conserva área, motivo, kilometraje, combustible, observaciones y archivos
   seleccionados con sus vistas previas/descripciones.
2. El alta de vehículo mantiene montado su formulario al abrir Cliente, conservando
   placas, marca, modelo, año y motorización que ya se hubieran capturado.
3. Guardar Cliente vuelve a Vehículo con el cliente seleccionado. Guardar Vehículo
   vuelve a Recepción con el vehículo seleccionado y su cliente visible; también
   actualiza el catálogo local de Órdenes. El foco vuelve al selector correspondiente.
4. Los botones **Volver sin guardar** descartan el alta actual, sin perder los
   formularios anteriores. Si el cliente ya se guardó y se cancela después el
   vehículo, el cliente permanece registrado; se informa en pantalla.

Se evita anidar formularios HTML. La vista anterior usa `hidden` y permanece en
memoria; no se guarda el borrador de recepción o sus fotos en almacenamiento
público/localStorage. Cerrar toda la recepción o recargar la página descarta su
borrador sin enviar, como antes. Los errores de guardado mantienen el formulario
abierto para corregirlo.

## Verificaciones realizadas

- **18 pruebas frontend**: seis de selección de acción/formularios compartidos,
  seis del resumen entregado/bloqueado/permisos, cinco de estados de Clientes y
  una del contraste de las 41 combinaciones.
- ESLint, compilación Vite y `git diff --check`: satisfactorios.
- `scripts/check_integral_http.py`: **86 comprobaciones** reales por Vite, solo
  contra la base efectiva de `.env.pruebas`, con cuentas/cliente/vehículo ficticios.
  Confirma contratos de alta, recepción/fotos, presupuesto, ejecución, cobros,
  entrega y persistencia. Conserva registros/archivos anteriores y retira sus
  fixtures. No es una prueba de interacción de los formularios React anidados.
- Se verificó que los archivos de backend, SQL y configuración existentes no
  cambiaran durante esta tarea. No se instalaron dependencias.

Para repetir las verificaciones locales de interfaz sin conexión a datos:

```bash
node frontend/tests/legibilidad-flujo.test.mjs
node frontend/tests/resumen-entrega.test.mjs
node frontend/tests/clientes-lista.test.mjs
node frontend/tests/contraste-frontend.test.mjs
npm --prefix frontend run lint
npm --prefix frontend run build
```

## Revisión visual pendiente

No se encontró navegador ni Playwright/Puppeteer instalados. No se realizaron
capturas ni renderizado visual de escritorio o 390 px. La comprobación de JSX
no ejecuta eventos de navegador, mide geometría ni simula teclado/zoom.

Antes del despliegue, con `config.settings_test`, revisar en escritorio al 100 %
y viewport **390 px**:

- **Clientes:** tres grupos de campos, código postal, mensajes y botones. La tabla
  puede desplazarse sin ensanchar la página ni encubrir los controles del formulario.
- **Recepción:** completar campos y adjuntar fotos; ir a Vehículo, capturar placas,
  dar de alta Cliente y volver por ambos pasos. Comprobar selección automática,
  conservación de los campos/fotos, cancelación de cada alta, foco/teclado y que
  no se envíe la recepción antes de confirmarla.
- **Presupuesto:** descripciones largas, varias partidas y confirmaciones de
  compatibilidad. Comprobar botones de guardar/emitir/decidir y desplazamiento
  exclusivo de tablas. El teclado móvil no debe impedir alcanzar las acciones.
- **Cobros:** totales y saldos, referencias/motivos largos, pago y distribución de
  reembolsos. Revisar avisos, claves de reintento y botones con permisos distintos.
- **Resumen:** mecánico pendiente, saldo pendiente, entrega habilitada y entregada,
  con cuentas de Recepción/Cobros. Comprobar que solo el paso aplicable quede
  destacado y que el aviso de entrega no se duplique.

La revisión de medidas y contraste sobre los fondos realmente renderizados sigue
pendiente en esas pantallas; la compilación y el cálculo de colores no equivalen
a esa inspección visual.
