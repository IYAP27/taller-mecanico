# Recepción de vehículos y fotografías privadas

Implementación aplicada exclusivamente a la copia de `backend/.env.pruebas`:
`taller_pruebas_20261107t213623z_3491c3`. Punto de control previo:
`checkpoint/antes-recepcion-20261108`, sobre `f87a802`.

## Probar en pantalla

1. Iniciar el backend con `config.settings_test`, nunca con el módulo original:

   ```bash
   cd backend
   .venv/bin/python -B manage.py runserver 127.0.0.1:8000 --settings=config.settings_test
   ```

2. Desde `frontend/`, ejecutar `npm run dev` y abrir `http://localhost:5173`.
   Si los procesos de este proyecto ya están activos con esa configuración,
   basta recargar la página; no iniciar otro backend en el mismo puerto.
3. Iniciar sesión con un superusuario o con una cuenta del grupo **Recepción**.
   El SQL crea el grupo con permisos, pero no incorpora usuarios existentes.
   Recargar la página después de cambiar los grupos de una cuenta.
4. Entrar en **Órdenes de trabajo → Recibir vehículo**. Elegir un vehículo
   existente: el cliente se muestra sin capturarlo otra vez.
5. Escribir quién entrega, motivo, kilometraje y combustible; completar daños,
   observaciones y pertenencias si corresponde. Adjuntar hasta diez fotos,
   describirlas opcionalmente y quitar selecciones antes de guardar.
6. Pulsar **Registrar recepción y orden**. Solo se confirma cuando todos los
   datos y archivos se guardan. Se muestra el folio y se abre la recepción.
7. En la lista, usar **Ver recepción**. Para asignar mecánico después, editar la
   orden y elegirlo. Una orden anterior sin recepción muestra ese hecho, sin
   crear ni completar datos ficticios.

Si falta el grupo, un administrador puede asignarlo desde `/admin/`. También
puede hacerlo quien administra la copia mediante la consola local, verificando
primero el destino. Este procedimiento no muestra ni requiere contraseñas:

```bash
cd backend
.venv/bin/python -B manage.py shell --settings=config.settings_test
```

```python
from taller.recepcion_permissions import verify_test_database
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
verify_test_database()
nombre_usuario = input("Usuario de la copia de pruebas: ")
usuario = get_user_model().objects.get(username=nombre_usuario)
verify_test_database()
usuario.groups.add(Group.objects.get(name="Recepción"))
```

No se asignaron permisos automáticamente a cuentas reales. Registrar una cuenta
nueva no concede acceso a recepciones o fotografías.

## Datos y esquema

`database/changes/002_recepcion_vehiculos.sql` es transaccional, verifica la base
configurada, permite `id_mecanico=NULL` y crea `recepciones` y `fotosrecepcion`.
Ya se aplicó a la copia actual, después de `001`. No ejecuta migraciones Django.
No crea recepciones históricas. Comprueba dentro de la transacción que los valores
de las órdenes anteriores se mantienen. Todos los modelos nuevos tienen
`managed=False`.

La etapa de [áreas y ubicación](AREAS_Y_UBICACIONES.md) agrega un área opcional al
ingreso. Toda recepción nueva registra presencia e historial de ingreso en la
misma transacción, incluso sin área. Un vehículo ya presente debe registrar su
salida antes de recibirse en otra orden. Las recepciones anteriores no recibieron
áreas, presencias o movimientos inventados.

Para otra copia aún sin este cambio, usar una sola vez desde la raíz:

```bash
backend/.venv/bin/python -B scripts/apply_test_sql.py database/changes/002_recepcion_vehiculos.sql
```

El ejecutor rechaza el nombre original, diferencias respecto a `.env.pruebas` y
archivos fuera de `database/changes`. El SQL requiere sus variables de sesión;
ejecutado directamente sin ellas aborta antes de alterar tablas. Repetirlo sobre
un esquema ya actualizado también aborta sin reemplazar tablas.

La recepción tiene una relación única con la orden. El vehículo, cliente y
motivo se consultan a través de esa orden: no se duplican sus datos en recepción.
El folio `REC-...`, el ingreso y el usuario receptor se generan en el servidor.
La fecha/hora se conserva con zona horaria; la fecha de la orden y la presentación
de ingreso usan Ciudad de México. La orden nace en el estado existente
**Pendiente**, con mecánico por asignar.

Quien entrega es obligatorio y admite hasta 150 caracteres. El motivo admite
200; kilometraje es entero de 0 a 2147483647. Combustible admite `vacio`, `1/4`,
`1/2`, `3/4` o `lleno`. Daños, observaciones y pertenencias son opcionales, con
hasta 2000 caracteres cada uno.

Las recepciones confirmadas son de consulta: no se editaron ni agregaron APIs de
borrado o de carga posterior de fotos. El vehículo y motivo de su orden quedan
protegidos frente a cambios mediante la API para conservar la información de
ingreso. Se puede asignar el mecánico y usar los estados existentes. No se
modificaron las fórmulas de inventario, pagos ni las opciones de estado.

## API y permisos

| Ruta | Operación y permiso |
|---|---|
| `POST /api/recepciones/` | Crear orden, recepción y lote de fotos; sesión, CSRF, `add_recepciones` y `view_recepciones` |
| `GET /api/recepciones/{id}/` | Consultar recepción; sesión y `view_recepciones` |
| `GET /api/ordenestrabajo/{id}/recepcion/` | Consultar desde la orden; sesión y `view_recepciones`; devuelve `recepcion:null` en órdenes sin registro |
| `GET /api/recepciones/{id}/fotos/{foto_id}/contenido/` | Leer bytes privados; sesión y `view_recepciones` |

El grupo **Recepción** reúne ambos permisos de `taller`. Una cuenta que tenga
solo consulta puede ver las fotos, pero no registrar recepciones. El permiso es
del taller completo; el proyecto no tiene separación por sucursal o empresa.
La fotografía se busca por su identificador y su recepción, nunca por una ruta
suministrada en la petición.

El formulario envía `multipart/form-data` con los campos y archivos repetidos en
`fotos`. `fotos_descripciones` es una lista JSON en el mismo orden. También se
pueden crear recepciones sin fotos mediante JSON. Los campos generados por el
servidor no se toman del cuerpo de la petición.

## Validación y almacenamiento

Se instaló **Pillow 13.0.0** exclusivamente en `backend/.venv`, sin actualizar
otras dependencias, y se fijó su versión en `requirements.txt`.

- Máximo diez fotos; cada archivo tiene un límite de 5 MiB (5242880 bytes).
- JPEG, PNG o WebP reales; se verifican estructura y decodificación completa.
  La extensión y MIME proporcionados por el cliente no deciden el formato.
- Máximo 8192 píxeles por lado y 24 millones de píxeles. Se rechazan imágenes
  animadas y cabeceras con dimensiones excesivas antes de decodificar.
- Se vuelve a codificar la imagen en su formato, respetando orientación y
  eliminando EXIF/GPS, comentarios y contenido ajeno anexado. El resultado
  también debe ocupar como máximo 5 MiB.
- Descripción opcional de hasta 300 caracteres por foto.

Un manejador de subida limita tamaño y cantidad mientras se recibe el cuerpo;
una carga detenida se rechaza completa, aunque hayan llegado archivos anteriores.
Después se valida todo el lote antes de crear datos o guardar archivos privados.

Las fotos se manejan mediante `storages["recepciones"]`, usando la API Storage de
Django. En PostgreSQL se guarda una clave relativa estable del tipo
`recepciones/ID/UUID.ext`, tamaño, formato, dimensiones y descripción. No se
guardan rutas absolutas, nombres originales ni enlaces temporales.

El backend local `PrivateReceptionStorage` usa `backend/private_media/` con
directorios `0700` y archivos `0600`. Genera nombres UUID del servidor, rechaza
rutas no autorizadas, escapes por enlaces simbólicos y sobrescrituras. Su método
`url()` no entrega URLs públicas. Ninguna ruta estática Django sirve esa carpeta
y Vite la excluye expresamente incluso de `/@fs`.

La API responde con `FileResponse`, tipo MIME real, `nosniff`,
`Cache-Control: private, no-store` y política de origen. Conocer el identificador
o ruta no concede acceso sin sesión y permiso.

## Fallos, compensación y recuperación

PostgreSQL engloba la creación de orden, recepción y referencias en una
transacción. El filesystem es otro recurso: no existe una transacción distribuida
entre ambos. Antes de guardar fotos se escribe un diario privado durable con sus
claves y se mantiene un bloqueo de operación en PostgreSQL.

Si falla un archivo o una escritura de datos, se revierten todas las filas y se
eliminan los archivos de la operación, incluidos los que quedaron escritos antes
de una excepción del almacenamiento. La respuesta es error `503`, nunca éxito
parcial. El formulario conserva sus datos y selecciones para revisión.

Si también falla la eliminación, el diario queda en
`backend/private_media/operations/`: las referencias de limpieza no se pierden.
Tras resolver el problema de disco/almacenamiento, ejecutar:

```bash
cd backend
.venv/bin/python -B manage.py cleanup_recepcion_files --settings=config.settings_test
```

Cada diario está ligado al nombre de su base. La recuperación verifica esa
coincidencia, omite operaciones con bloqueo activo y elimina
solo claves sin referencia en PostgreSQL. Conserva las fotos de recepciones
confirmadas aunque haya quedado su diario por una interrupción posterior al
commit. La eliminación permanente sigue dependiendo de que el almacenamiento
esté disponible; las operaciones pendientes se informan y no se marcan como una
carga completa. Este mecanismo también permite recuperar una caída del proceso.

No se implementó idempotencia para reenvíos de una petición cuyo resultado se
pierda en la red. Ante un timeout después de guardar, consultar primero las
órdenes/recepciones para evitar volver a registrar el mismo ingreso.

## Preparación para Supabase privado

El alias se configura en `config.settings_test` mediante
`RECEPCIONES_STORAGE_BACKEND` y `RECEPCIONES_STORAGE_OPTIONS` (objeto JSON local).
No se añadió un cliente Supabase, conexión, bucket, claves ni servicio contratado.

Un futuro backend deberá implementar `save/open/delete/exists`, conservar las
claves generadas sin renombrarlas y no sobrescribir archivos existentes. Debe
usar un bucket privado y credenciales solo del servidor. Las vistas seguirán
aplicando permisos y transmitiendo bytes; no necesitan almacenar ni publicar
URLs firmadas. El diario debe residir en un volumen durable incluso si las fotos
pasan a un proveedor remoto. La integración real y sus pruebas quedan pendientes.

## Respaldo de fotos por separado

El respaldo PostgreSQL inicial permanece fuera del repositorio y es anterior
a esta etapa. `pg_dump` por sí solo no respalda los bytes de fotografías.

Para un respaldo recuperable de esta etapa:

1. Suspender temporalmente las nuevas recepciones y esperar a que terminen las
   cargas. Revisar/recuperar los diarios pendientes; conservar los que requieren
   intervención.
2. Obtener un respaldo custom de la copia y una copia consistente completa de
   `backend/private_media/`, incluidos `recepciones/` y `operations/`. Mantener
   las mismas claves relativas; no publicar esa carpeta ni incorporarla a Git.
3. Guardar ambas piezas juntas, con fecha, checksum, acceso restringido, cifrado
   y copia externa según la política acordada. Conservar la configuración segura
   del backend de almacenamiento por separado.
4. Restaurar ambas en otro entorno de pruebas, con directorios `0700` y archivos
   `0600`. Comparar claves de PostgreSQL con existencia en storage, ejecutar la
   recuperación de diarios y comprobar fotos con sesión y sin sesión. Si cambió
   el nombre de la base, revisar expresamente los diarios antes de adaptarlos:
   el comando rechaza diarios de otra base para evitar borrar fotos equivocadas.

No se creó un nuevo respaldo externo/cifrado ni una tarea programada de backup
en esta etapa. Los archivos de las pruebas se eliminaron al terminar.

## Pruebas realizadas y límites

`scripts/check_recepciones.py` pasó sus **18 pruebas** de integración contra la copia exacta de
`.env.pruebas`, con rollback de fixtures y almacenamiento temporal privado.
Cubre creación, consulta, folio/fecha/usuario del servidor, mecánico posterior,
compatibilidad histórica, campos inválidos, tipos reales, metadatos eliminados,
límite de diez fotos, exceso de tamaño/dimensiones, animación, permisos, rutas
fuera del directorio y fallos parciales de archivos/datos/limpieza. También
comprueba que otra conexión no adquiere el bloqueo de una carga activa y que un
diario ligado a otra base no elimina archivos.

`scripts/check_recepciones_http.py` requiere Django y Vite activos en 8000/5173.
Usa una cuenta ficticia con permisos, cookies y CSRF reales, registra fotos y
consulta la recepción desde la orden. Verifica mecánico posterior, ausencia de
recepción histórica, foto autenticada `200`, acceso sin sesión `403`, acceso
directo Vite `403`/`404`, ruta directa Django `404` y archivo falso `400` sin filas
parciales. Al terminar elimina sus cuentas, sesiones, órdenes, recepción y fotos.
Confirma que los registros previos se conservaron. Las secuencias de pruebas
pueden avanzar aunque se limpien las fixtures.

```bash
# Desde la raíz. No se crean otras bases ni se ejecutan migraciones.
backend/.venv/bin/python -B scripts/check_recepciones.py
backend/.venv/bin/python -B scripts/check_recepciones_http.py
backend/.venv/bin/python -B backend/manage.py check --settings=config.settings_test --database=default
```

El script HTTP es específico del entorno de desarrollo Linux y comprueba el
proceso real mediante `/proc` y `ss` antes de escribir. No registra contraseñas,
cookies ni contenido de registros. Django check, ESLint y la compilación React
forman parte de la verificación. Sigue pendiente una prueba interactiva en móvil,
pruebas de carga a escala y validación contra un proveedor remoto real.

Referencias técnicas: [Storage de Django](https://docs.djangoproject.com/en/5.2/ref/files/storage/),
[FileResponse](https://docs.djangoproject.com/en/5.2/ref/request-response/#fileresponse-objects)
y [validación de imágenes de Pillow](https://pillow.readthedocs.io/en/stable/reference/Image.html).
