# Verificación de la restauración

Este informe describe la copia inicial del 7 de noviembre de 2026. El 8 de
noviembre se aplicó a esa copia la [ampliación de clientes](CLIENTES.md), por lo
que su esquema actual incluye siete columnas y un CHECK adicionales. Los
resultados de abajo se conservan como evidencia histórica de la restauración.
Posteriormente se aplicó el cambio `002` de [recepciones y fotos privadas](RECEPCIONES.md)
solo a la copia; los conteos de este informe siguen correspondiendo al respaldo inicial.
Después se agregaron `003` de [áreas y movimientos](AREAS_Y_UBICACIONES.md) y
`004` de [clasificación/compatibilidad](CLASIFICACION_Y_COMPATIBILIDAD.md), solo en pruebas. La
referencia histórica original se conserva en `database/schema_baseline.sql`;
`database/schema.sql` refleja ahora la copia actualizada, siempre sin datos.
La copia también incluye `005` de [diagnóstico/presupuesto/autorización](DIAGNOSTICO_PRESUPUESTO_AUTORIZACION.md)
y `006` de [ejecución autorizada](EJECUCION_AUTORIZADA.md).
La copia incorpora `007` de [correcciones/devoluciones](CORRECCIONES_Y_DEVOLUCIONES.md).
La copia incluye además `008` de [cobros y reembolsos](COBROS_Y_REEMBOLSOS.md).
La copia incorpora `009` de [cierre/cancelación/entrega](CIERRE_CANCELACION_ENTREGA.md).
Los conteos de abajo siguen describiendo la restauración inicial.

Fecha de comprobación (UTC): `2026-11-07T21:40:51.313045+00:00`.
Base de pruebas: `taller_pruebas_20261107t213623z_3491c3`.
Respaldo: `/home/iyap/respaldos-taller-mecanico/20261107T213623Z_7bd9db/taller.dump`.
SHA-256 del respaldo: `6c2351a388036efc211b4f6f92906ccf4c07aecfd3950c973ac0b9733e241e66`.
Informe privado: `/home/iyap/respaldos-taller-mecanico/20261107T213623Z_7bd9db/verification_after_review.json`.
## Comprobaciones realizadas
- Respaldo custom completo leído por `pg_restore --list` y restaurado con éxito.
- SHA-256 del archivo verificado.
- Configuración original `.env` y `settings.py` conservada byte por byte.
- Catálogo original sin cambios respecto al capturado durante el respaldo.
- Coincidencia lógica de tablas, columnas, restricciones, índices, secuencias, vistas, funciones, triggers y extensiones.
- Cantidades de registros coincidentes en todas las tablas contra la misma instantánea de origen.
- Las 24 secuencias de la copia permiten una siguiente inserción sin colisionar con los identificadores existentes, sin invocar `nextval`.
| Objeto | Cantidad coincidente |
|---|---:|
| Tablas | 25 |
| Columnas | 113 |
| Restricciones | 78 |
| Índices | 52 |
| Secuencias | 24 |
| Vistas | 0 |
| Funciones | 0 |
| Triggers internos de integridad referencial | 92 |
| Extensiones | 1 |

Las 78 restricciones incluyen 25 PRIMARY KEY, 23 FOREIGN KEY, 14 UNIQUE y 16 CHECK; las del negocio son 15, 14, 7 y 15 respectivamente.

## Cantidades por tabla
No se exportan ni muestran valores de registros en este informe. Los conteos del origen corresponden a la instantánea usada por `pg_dump`, no a un recuento posterior.

| Tabla | Origen (instantánea) | Copia restaurada |
|---|---:|---:|
| `public.auth_group` | 0 | 0 |
| `public.auth_group_permissions` | 0 | 0 |
| `public.auth_permission` | 24 | 24 |
| `public.auth_user` | 2 | 2 |
| `public.auth_user_groups` | 0 | 0 |
| `public.auth_user_user_permissions` | 0 | 0 |
| `public.categoriasrefacciones` | 1 | 1 |
| `public.citas` | 2 | 2 |
| `public.clientes` | 2 | 2 |
| `public.compras` | 2 | 2 |
| `public.detallecompra` | 2 | 2 |
| `public.detalleorden` | 1 | 1 |
| `public.diagnosticos` | 0 | 0 |
| `public.django_admin_log` | 0 | 0 |
| `public.django_content_type` | 6 | 6 |
| `public.django_migrations` | 18 | 18 |
| `public.django_session` | 1 | 1 |
| `public.mecanicos` | 1 | 1 |
| `public.ordenestrabajo` | 4 | 4 |
| `public.pagos` | 0 | 0 |
| `public.proveedores` | 1 | 1 |
| `public.refacciones` | 2 | 2 |
| `public.refaccionesorden` | 3 | 3 |
| `public.servicios` | 1 | 1 |
| `public.vehiculos` | 2 | 2 |

## Diferencias de representación revisadas
- Columnas: ordinal lógico; se omiten huecos físicos de columnas eliminadas en django_content_type.
- CHECK: conversión varchar[] a text[] equivalente a convertir cada literal a text, en citas.estado, ordenestrabajo.estado y pagos.metodo.
- Triggers internos: nombres generados por PostgreSQL; se comparan definición, tabla, habilitación y cantidad.

El informe inicial se conserva con su resultado estricto; la revisión posterior confirma equivalencia lógica y no repitió la restauración. No se encontraron diferencias funcionales de esquema en estas comprobaciones.

## Pendiente
- Pruebas funcionales de la aplicación y concurrencia.
- Verificación criptográfica del contenido fila por fila.
- Copia cifrada fuera del servidor y política de retención.
- Respaldo de roles/globales y configuración del servidor para recuperación en otro servidor.
- Verificación de login y de todos los flujos autenticados; no se utilizaron cuentas reales para esas pruebas.
- Validar recuperación completa en otra máquina, propietarios, ACL y configuración del servidor. La copia local se restauró sin aplicar propietarios ni ACL originales.

## Comprobaciones adicionales

- `Django check --database=default` con `config.settings_test`: sin incidencias.
- La conexión efectiva de Django apunta a la copia y se forzó a solo lectura durante estas comprobaciones.
- `GET /api/auth/sesion/` sin autenticación: HTTP 200, sin usuario conectado.
- `GET /api/clientes/` sin autenticación: HTTP 403; no se consultaron ni mostraron clientes mediante esa solicitud.
- Cookies de sesión y CSRF distintas de las originales.
- La configuración rechaza un nombre de pruebas vacío o sin el prefijo requerido.
- `pip check`: sin dependencias rotas en el entorno existente.
- Sintaxis de los scripts y comprobaciones de normalización: correctas; se detectan cambios reales de valores permitidos e inhabilitación de triggers.

No se ejecutaron migraciones ni se instalaron paquetes. No se probaron login ni operaciones autenticadas del taller; no se iniciaron servidores.
