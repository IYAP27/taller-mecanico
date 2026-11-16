# Inicio

Después de iniciar sesión y al recuperar una sesión existente se abre Inicio.
La navegación incluye un acceso a esta vista; el buscador sigue en la barra
superior en todos los módulos. El único título de la pantalla lo genera la
cabecera compartida.

**Recibir vehículo** abre directamente el formulario existente en Órdenes.
Requiere los permisos actuales de consulta y registro de Recepción. Si faltan,
el botón se deshabilita y explica el requisito. La API de recepción conserva
sus comprobaciones; no se asignan permisos nuevos.

Las dos tarjetas son botones accesibles por teclado y muestran conteos del
servidor, con accesos a los mismos filtros en Órdenes:

- **Órdenes en curso**: Pendiente o En proceso, sin entrega registrada.
- **Vehículos listos para entregar**: órdenes Terminadas o Canceladas sin
  entrega registrada, con saldo pendiente y saldo a favor en cero y sin bloqueo
  físico. Se reutilizan `blockers`, `physical` y `totals` de la entrega existente.
  Incluye vehículos con salida física previa y órdenes históricas sin presencia
  registrada, conforme a las reglas actuales; no inventa ingresos ni salidas.

Cada conteo corresponde al número de órdenes del listado, sin deduplicar órdenes
históricas por vehículo ni inventar restricciones nuevas. Consultar la tarjeta
de entrega requiere permiso de consulta de Recepción. Tener solamente consulta
permite revisar el listado, pero no recibir ni registrar una entrega. Las
cuentas sin ese permiso ven el motivo y un guion en lugar de un cero ficticio.
En curso conserva el permiso actual de consulta de Órdenes (autenticación).

La vista usa `GET /api/inicio/`. Los listados usan
`GET /api/ordenestrabajo/?vista=en_curso` y `?vista=listos_entrega`, con criterios
compartidos. También se conserva el filtro `id_vehiculo` del buscador. La API
rechaza filtros desconocidos y aplica permisos aunque se construya la URL a mano.
Los conteos son una instantánea: al volver a Inicio o usar Actualizar conteos se
consultan otra vez; si otra cuenta opera entre consultas, el listado reflejará
la situación más reciente. La entrega siempre revalida al confirmar.

Las consultas de disponibilidad usan la misma precedencia de bloqueos que
ejecución, cobros y ubicación para leer saldos y presencia consistentes. No
modifican registros y no requieren SQL, migraciones ni paquetes nuevos. Para
catálogos grandes deberá medirse el costo de revisar saldos de cada candidata.

## Comprobaciones

Desde la raíz, con `.env.pruebas`:

```bash
backend/.venv/bin/python -B scripts/check_inicio.py
backend/.venv/bin/python -B backend/manage.py check --settings=config.settings_test
cd frontend
node --test tests/*.test.mjs
npm run lint
npm run build
```

El script verifica el destino antes de escribir, crea fixtures ficticios y
revierte la transacción al terminar. Sus nueve pruebas comprueban conteos contra
listados, estados abiertos, saldos de ambos signos, entrega previa, salida previa,
bloqueos de ubicación, actualización al entregar, filtros del recurso y cuentas
de Recepción, consulta, limitada, superusuario y sin sesión.

Las cinco pruebas de frontend comprueban accesos a los filtros correctos,
permisos y mensajes, conteos cero reales y carga sin inventar resultados ni
duplicar el título. El diseño pasa de dos columnas a una por debajo de 600 px,
manteniendo el tamaño de texto y la paleta existentes.

No hay navegador disponible: queda pendiente la revisión visual a 390 px y en
escritorio, incluyendo sesión → Inicio, botón de recepción, tarjetas → listados,
volver a Inicio y uso simultáneo del buscador. La compilación y las pruebas de
componentes no verifican geometría, toque ni foco real en un navegador.
