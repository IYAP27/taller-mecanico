# Buscador global

La barra superior permite buscar desde cualquier módulo por placa, número de
orden (`123`, `#123` u `Orden #123`) o folio de recepción. Las placas admiten
coincidencias parciales y se comparan ignorando mayúsculas, espacios y guiones.
Las coincidencias exactas aparecen primero; la API devuelve como máximo ocho
resultados combinados de órdenes y vehículos.

Una orden abre su detalle en Resumen, incluso si se vuelve a seleccionar después
de cerrarlo. Un vehículo abre Órdenes filtradas por su identificador, con acceso
al detalle de cada orden y una acción para volver a todas las órdenes. No se
duplican el detalle ni los formularios existentes.

## Acceso y datos

`GET /api/buscar/?q=...` exige sesión y verifica la base efectiva de
`backend/.env.pruebas`. No modifica registros. Reutiliza los permisos y querysets
de las APIs de destino. Actualmente Vehículos y Órdenes permiten consulta a
cuentas autenticadas sin restricción por propietario; este cambio conserva esa
política. No crea permisos ni asigna facultades adicionales.

Los folios de recepción se buscan y muestran únicamente si la cuenta puede
consultar recepciones (`taller.view_recepciones`). La búsqueda no devuelve datos
de contacto, nombres de clientes ni fotografías. El backend aplica las
restricciones independientemente de la interfaz. La respuesta no se almacena
en caché del navegador.

La consulta tiene un máximo de 64 caracteres. El frontend espera 250 ms al
escribir y cancela las solicitudes anteriores, evitando mostrar una respuesta
de otra consulta. Distingue carga, ausencia de resultados y error con reintento.

## Uso y validación

En el campo, ↑ y ↓ recorren los resultados, Enter abre y Esc cierra. También
se pueden seleccionar con ratón o toque. La barra pasa a una fila completa en
móvil y el panel tiene desplazamiento propio, texto legible y controles de al
menos 44 px.

Desde la raíz:

```bash
backend/.venv/bin/python -B scripts/check_buscador.py
cd frontend
npm run lint
npm run build
node --test tests/*.test.mjs
```

La prueba de API verifica el destino antes de crear fixtures ficticios y los
revierte en una transacción al terminar. Comprueba placas parciales, guiones y
espacios, prioridad exacta, folios, límite de ocho resultados, consulta del
detalle y órdenes del vehículo, filtros del recurso, acceso limitado y sin
sesión, entradas inválidas y rechazo de escritura.

No se necesita SQL, migraciones ni dependencias nuevas. La normalización se
calcula al consultar; para un catálogo grande conviene medir tiempos antes de
decidir si requiere índices específicos.

No hay navegador disponible en el entorno de implementación. Sigue pendiente
comprobar visualmente en escritorio y a 390 px el panel, el foco y el teclado,
la selección por toque y la apertura de resultados desde distintos módulos.
Las comprobaciones de API no sustituyen esa revisión visual.
