# Respaldo y entorno de pruebas

## Alcance y conservación

La base original se abrió exclusivamente con transacciones `READ ONLY` y
`REPEATABLE READ`. Se exportó una instantánea con `pg_export_snapshot()` y se
usó para `pg_dump` y para contar las filas de todas las tablas. La comparación
corresponde a ese momento, aunque después continúe la actividad del taller.

El respaldo custom contiene la base completa: esquema, registros, índices,
restricciones, secuencias y permisos contenidos en la base. No se excluyeron
tablas de autenticación ni datos del negocio. No se mostraron registros ni
credenciales. Los roles/globales del clúster y la configuración del servidor no
forman parte de un `pg_dump` de una base.

Se creó una base nueva con un nombre único `taller_pruebas_...`, preservando
encoding y locale. Se retiró `CONNECT` de `PUBLIC` únicamente en esa nueva base.
La restauración se hizo con `--exit-on-error --single-transaction --no-owner
--no-privileges`, sin `--create`, `--clean` ni eliminaciones de bases. La copia
pertenece al rol usado para restaurar; los ACL originales permanecen en el
respaldo y no se aplicaron a la copia.

## Archivos privados

El directorio raíz y el directorio de cada ejecución tienen permisos `0700`;
los respaldos, SQL privado, checksums e informes tienen `0600`. Están fuera del
repositorio. El respaldo contiene datos personales y hashes de autenticación:
no se debe adjuntar a Git, tickets ni documentación pública.

En el directorio de la ejecución:

- `taller.dump`: respaldo completo en formato custom.
- `SHA256SUMS`: checksum del archivo custom.
- `schema_original.sql`: exportación de solo esquema sin propietarios ni ACL.
- `verification.json`: resultados de la comparación inicial.
- `verification_after_review.json`: verificación final de equivalencia lógica.

El respaldo aún no está cifrado ni copiado fuera del servidor. Deben acordarse
una ubicación protegida externa, cifrado, retención y responsables. La copia
restaurada tiene los mismos datos sensibles que el origen y debe usarse con
acceso restringido.

## Herramientas incluidas

`scripts/prepare_test_database.py` permite preparar una copia desde un entorno
sin los archivos de salida previos:

```bash
backend/.venv/bin/python -B scripts/prepare_test_database.py \
  --backup-root /ruta/privada/fuera/del/repositorio
```

Exige un directorio privado, comprueba clientes PostgreSQL 16, elige un nombre
único y rechaza el nombre original. Nunca restaura sobre una base existente.
Si ya hay un SQL de salida o `.env.pruebas`, se detiene para conservarlos. Para
otra ejecución se debe revisar explícitamente la configuración local y elegir
otro archivo nuevo con `--schema-output`; no automatiza su sustitución. Si un
paso falla, conserva el respaldo y cualquier base nueva ya creada, junto con el
informe; no ejecuta `DROP DATABASE` ni limpia automáticamente los artefactos.

Requiere acceso de lectura a la base original, espacio para el respaldo y
permiso `CREATEDB` para el rol configurado en el mismo servidor. Una restricción
de red del entorno de ejecución también puede requerir autorización externa.
Los errores se resumen para evitar imprimir conexiones o registros.

`scripts/verify_test_restore.py RUTA/verification.json` verifica una copia ya
restaurada sin repetir la restauración. Sus conexiones son de solo lectura.
Comprueba el SHA-256 del respaldo, compara el catálogo original con el capturado,
las definiciones lógicas, los conteos de la instantánea y las secuencias de la
copia. Crea un informe nuevo; conserva cualquier informe final existente.

La comparación conserva nombres y definiciones del usuario. Normaliza únicamente
ordinales físicos de columnas eliminadas, nombres automáticos de triggers
internos y conversiones equivalentes de listas literales varchar a text en
CHECK de pertenencia. No ignora cambios de reglas, tablas o habilitación de
triggers. Las comparaciones no prueban igualdad criptográfica fila por fila.

El respaldo y los informes de la ejecución inicial corresponden al esquema
previo a las mejoras. Después de aplicar `database/changes/001_clientes_contacto_domicilio.sql`
solo a la copia, es esperable que el catálogo de clientes difiera del original.
Para verificar esta mejora usar `scripts/check_clientes.py`, siguiendo
[la documentación de clientes](CLIENTES.md). No volver a restaurar sobre la
copia existente para intentar eliminar esa diferencia esperada.

## Recuperación en otro servidor

1. Verificar `SHA256SUMS` y que `pg_restore --list` pueda leer el archivo.
2. Disponer de PostgreSQL 16, encoding/locale compatibles y la extensión
   `plpgsql` registrada en el informe. Preparar roles y credenciales de forma
   segura si se necesitan propietarios y permisos originales.
3. Crear una base nueva y vacía con un nombre revisado. Restaurar únicamente
   sobre ese destino, sin `--create` ni `--clean`. Puede usarse `pg_restore
   --exit-on-error --single-transaction --no-owner --no-privileges` cuando se
   quiera asignar la copia a otro propietario.
4. Repetir la comparación de estructura, cantidades y seguridad de secuencias;
   después probar la aplicación contra la copia.

Para una recuperación completa del clúster faltaría un respaldo autorizado de
roles/globales, por ejemplo con `pg_dumpall --globals-only --no-role-passwords`,
y conservar de forma segura la configuración del servidor y de la aplicación.
Las contraseñas de los roles se reaprovisionarían mediante el gestor de secretos.
No se creó ese respaldo global en esta preparación.

Antes de aplicar mejoras debe definirse una ventana de cambios y el punto de
recuperación aceptable. Este respaldo recupera la instantánea capturada; no
incluye escrituras posteriores ni proporciona recuperación continua mediante WAL.

## Fotografías de recepción

La etapa de recepción agrega archivos privados en `backend/private_media/`.
`pg_dump` guarda sus referencias, pero no los archivos. Respaldar esa carpeta,
incluidos sus diarios de operaciones, por separado y con acceso restringido.
El procedimiento de consistencia y recuperación está en
[Recepciones: respaldo de fotos](RECEPCIONES.md#respaldo-de-fotos-por-separado).
El respaldo inicial existente es anterior a las recepciones y no contiene fotos.

## Referencia actual y cambios incrementales

La etapa de áreas conserva la referencia original en `database/schema_baseline.sql`
y actualiza `database/schema.sql` con una exportación sin datos de la copia de
pruebas. `scripts/export_test_schema.py` comprueba el destino, usa solo lectura,
omite propietarios/ACL/comentarios y revisa el SQL contra secretos e instrucciones
de datos antes de sustituir la referencia de forma atómica. La base original no
se consulta para esta exportación.

El esquema actual incluye `001`, `002`, `003`, `004`
([clasificación/compatibilidad](CLASIFICACION_Y_COMPATIBILIDAD.md)), `005`
([diagnóstico/presupuesto/autorización](DIAGNOSTICO_PRESUPUESTO_AUTORIZACION.md)), `006`
([ejecución autorizada](EJECUCION_AUTORIZADA.md)), `007`
([correcciones/devoluciones](CORRECCIONES_Y_DEVOLUCIONES.md)) y `008`
([cobros/reembolsos](COBROS_Y_REEMBOLSOS.md)) y `009`
([cierre/cancelación/entrega](CIERRE_CANCELACION_ENTREGA.md)). No ejecutar otra vez esos
incrementales sobre la referencia actual ya cargada. Para recuperar una base con
datos, restaurar un respaldo en una base nueva y aplicar únicamente los cambios
que falten, siguiendo las guardas de `.env.pruebas`; luego verificar estructura,
registros y fotografías. El SQL de referencia es para revisión y no reemplaza un
respaldo de datos, permisos y archivos.


El esquema de pruebas incluye también `008` de [Cobros y reembolsos](COBROS_Y_REEMBOLSOS.md).
El respaldo inicial no contiene las mejoras ni los cobros/ajustes posteriores.
No se creó otro respaldo en esta etapa. Un respaldo recuperable del estado actual
requiere dump custom nuevo y restauración de verificación en una base distinta,
además de las fotografías privadas; nunca sobrescribir la base original o la copia activa.


La referencia incluye `009` de [Cierre, cancelación y entrega](CIERRE_CANCELACION_ENTREGA.md).
Sus eventos auditados no existen en el respaldo inicial. Debe incluirse el estado
actual completo al preparar una nueva instantánea recuperable.
