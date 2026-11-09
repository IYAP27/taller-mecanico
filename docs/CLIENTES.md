# Ampliación de clientes

Implementada y comprobada el **8 de noviembre de 2026**, únicamente en
`taller_pruebas_20261107t213623z_3491c3`, seleccionada desde
`backend/.env.pruebas`. No se abrió una conexión a la base original para aplicar
o probar esta mejora; su configuración local se consulta solo para rechazar ese
destino.

## Datos y compatibilidad

Se mantienen `nombre`, `telefono` y `correo`, con sus tipos y condiciones
anteriores. Los nombres ya registrados se conservan completos, sin dividirlos
ni copiar partes a `apellidos`.

| Campo nuevo | PostgreSQL | Opcional |
|---|---|---|
| `apellidos` | `varchar(100)` | Sí |
| `telefono_alternativo` | `varchar(20)` | Sí |
| `calle_numero` | `varchar(200)` | Sí |
| `colonia` | `varchar(100)` | Sí |
| `municipio` | `varchar(100)` | Sí |
| `estado` | `varchar(100)` | Sí |
| `codigo_postal` | `varchar(5)` | Sí |

Los siete campos admiten `NULL` y no tienen un valor por defecto explícito. Los
registros anteriores recibieron `NULL`; no hubo actualizaciones de sus campos
previos. La API también acepta cadenas vacías. El formulario envía `null` cuando
un campo opcional queda vacío.

Un código postal proporcionado debe contener exactamente cinco dígitos ASCII.
Se conserva como texto, incluidos ceros iniciales como `01234`. Se valida en el
formulario, el serializador DRF, la validación del modelo y la restricción
`clientes_codigo_postal_check` de PostgreSQL. El serializador recorta espacios
externos como el resto de los campos de texto.

Los clientes del API anterior siguen pudiendo enviar solo los campos previos.
Al editar, omitir un campo nuevo conserva su valor existente; enviar `null` o
`""` lo vacía. `Clientes` continúa con `managed=False`.

## Script de esquema y protección del destino

El cambio versionado es
`database/changes/001_clientes_contacto_domicilio.sql`. El archivo
`database/schema_baseline.sql` conserva el esquema inicial del respaldo; para reproducir
esta revisión en otra copia de pruebas se requiere también el cambio `001`.

Desde la raíz del proyecto, para una copia que todavía no tenga el cambio:

```bash
backend/.venv/bin/python -B scripts/apply_test_sql.py \
  database/changes/001_clientes_contacto_domicilio.sql
```

**Ya se aplicó a la copia actual; no es necesario ejecutarlo de nuevo.** El
script es de una sola aplicación: si las columnas ya existen, PostgreSQL aborta
la transacción sin reemplazarlas ni borrar datos.

El ejecutor lee el nombre exacto de `backend/.env.pruebas`, exige el prefijo
`taller_pruebas_`, rechaza la base original y una variable `DB_TEST_NAME` que
contradiga el archivo. Conecta directamente a la copia y consulta
`current_database()` antes de preparar cualquier escritura.

El SQL incluye `BEGIN`/`COMMIT`, tiempos máximos de espera y una segunda guarda
de destino dentro de la transacción. Las variables de sesión necesarias las
establece el ejecutor; una ejecución directa sin ellas falla antes de `ALTER
TABLE`. Bajo un bloqueo exclusivo de clientes, compara cantidad y un resumen
de los campos anteriores antes y después del cambio, sin mostrar registros ni
el resumen calculado. Cualquier diferencia aborta toda la transacción.

No se usan migraciones Django. No hay `DROP`, `DELETE`, división de nombres ni
backfill. Los permisos necesarios son conexión a la copia y capacidad de
alterar su tabla `public.clientes`.

## Formulario y API

La ruta sigue siendo `/api/clientes/`. El formulario conserva los estilos,
controles y distribución adaptable existentes, con grupos semánticos:

- Datos personales: nombre y apellidos.
- Contacto: teléfono, teléfono alternativo y correo.
- Domicilio: calle y número, colonia, municipio, estado y código postal.

La tabla muestra apellidos, contacto alternativo y domicilio cuando existen.
Al abrir registros anteriores en edición, los valores nulos aparecen como
campos vacíos, sin avisos por controles React sin valor. El código postal usa
un input de texto con teclado numérico; no se convierte a número.

## Verificación realizada

El cambio se confirmó en una transacción sobre la base de pruebas. Se verificó:

- Los **dos clientes anteriores** conservaron nombre, teléfono y correo.
- Los siete campos nuevos son anulables, tienen los tipos previstos y quedaron
  nulos en ambos registros anteriores.
- La tabla tiene 11 columnas; el CHECK de código postal está validado.
- El SQL rechaza un contexto de destino ausente o diferente antes de alterar
  el esquema. La configuración rechaza una variable de entorno que contradice
  `.env.pruebas`.

Las **ocho pruebas de integración** de `scripts/check_clientes.py` pasaron:

1. Crear, consultar y editar un cliente con todos los datos nuevos.
2. Crear y editar enviando solo el formato previo, sin dividir nombres completos.
3. Consultar y enriquecer una fila ficticia insertada con las columnas anteriores;
   una edición posterior en formato previo conserva los datos añadidos.
4. Guardar, consultar y vaciar campos opcionales con `null` y `""`.
5. Rechazar códigos postales de longitud incorrecta, letras, espacios internos
   y dígitos Unicode; conservar ceros iniciales en los válidos.
6. Validar límites de longitud, nombre/teléfono requeridos y correo.
7. Rechazar códigos inválidos mediante PostgreSQL aun al escribir sin la API.
8. Mantener `managed=False` y comprobar la validación del modelo.

Se usaron exclusivamente registros ficticios para las operaciones CRUD y un
usuario autenticado solo en memoria mediante `APIClient`; no se crearon cuentas
ni se usaron credenciales de usuarios reales. Cada prueba verifica el destino
antes de sus escrituras y hace rollback. La comparación completa de clientes
antes/después confirmó que no quedaron fixtures ni cambiaron registros previos.
La secuencia de identificadores de la copia puede avanzar, porque las secuencias
de PostgreSQL no retroceden al revertir una inserción.

También pasaron las comprobaciones de Django con `config.settings_test`, ESLint
del componente de clientes y la compilación del frontend. No se instalaron ni
actualizaron dependencias.

Para repetir las pruebas sobre la misma copia, desde la raíz:

```bash
backend/.venv/bin/python -B scripts/check_clientes.py
backend/.venv/bin/python -B backend/manage.py check \
  --settings=config.settings_test --database=default
```

Desde `frontend/`:

```bash
./node_modules/.bin/eslint src/Clientes.jsx
npm run test:clientes
npm run build
```

Además de las ocho pruebas DRF, se verificó por HTTP real, a través de Vite, el
login con una cuenta ficticia, la lista y el alta/consulta/edición de un cliente
ficticio. Se eliminaron la cuenta, el cliente y su sesión. El
[informe del incidente HTTP 500](INCIDENTE_CLIENTES_500.md) registra el diagnóstico
y los resultados, incluidas cinco pruebas de renderizado de los estados de carga.

Quedan pendientes una prueba interactiva del formulario en navegador y pruebas
de concurrencia. Las ocho pruebas DRF usan autenticación en memoria; la
verificación HTTP adicional sí utiliza cookies y CSRF contra el servidor. No se
usaron credenciales de personas reales. La etapa posterior de recepción y
fotografías se documenta en [Recepciones](RECEPCIONES.md).

## Iniciar contra pruebas

Desde `backend/`, conservar `.env` y `.env.pruebas` tal como están:

```bash
.venv/bin/python -B manage.py runserver 127.0.0.1:8000 --settings=config.settings_test
```

En otra terminal, desde `frontend/`:

```bash
npm run dev
```

Abrir `http://localhost:5173`. Vite reenvía `/api` a `127.0.0.1:8000`.
La revisión actual debe iniciarse con `config.settings_test`: el esquema nuevo
solo está aplicado a esa copia. El arranque no vuelve a ejecutar el SQL.
