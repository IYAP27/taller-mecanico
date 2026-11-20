import ControlesListado from './ControlesListado'
import useListado from './useListado.js'
import FormularioRegistro from './FormularioRegistro'
import usePanelRegistro from './usePanelRegistro.js'
import { useEffect, useState } from 'react'
import CompatibilidadRefaccion from './CompatibilidadRefaccion'
import { CLASIFICACIONES, NOTA_UNIVERSAL } from './compatibilidad'

const VACIO = {
  id_categoria: '',
  nombre: '',
  codigo: '',
  precio_venta: '',
  stock_minimo: '',
  clasificacion: 'sin_clasificar',
  aplicaciones: [],
}

const CAMPOS = [
  { nombre: 'nombre', etiqueta: 'Nombre', tipo: 'text', maxLength: 100 },
  { nombre: 'codigo', etiqueta: 'Código', tipo: 'text', maxLength: 30 },
  {
    nombre: 'precio_venta',
    etiqueta: 'Precio de venta (MXN)',
    tipo: 'number',
    min: 0,
    max: 99999999.99,
    step: '0.01',
  },
  {
    nombre: 'stock_minimo',
    etiqueta: 'Stock mínimo',
    tipo: 'number',
    min: 0,
    max: 2147483647,
    step: '1',
  },
]

export default function Refacciones({ solicitar }) {
  const panel = usePanelRegistro()
  const { referenciarDisparador } = panel
  const [refacciones, setRefacciones] = useState([])
  const [categorias, setCategorias] = useState([])
  const [datos, setDatos] = useState({ ...VACIO })
  const [id, setId] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)

  const listado = useListado(refacciones, 'refacciones')
  const [errorListado, setErrorListado] = useState('')

  useEffect(() => {
    let activo = true

    Promise.all([
      solicitar('/api/refacciones/'),
      solicitar('/api/categoriasrefacciones/'),
    ])
      .then(([listaRefacciones, listaCategorias]) => {
        if (activo) setErrorListado('')
        if (activo) {
          setRefacciones(listaRefacciones)
          setCategorias(listaCategorias)
        }
      })
      .catch((error) => {
        if (activo) setErrorListado(error.message)
      })
      .finally(() => {
        if (activo) setCargando(false)
      })

    return () => {
      activo = false
    }
  }, [solicitar, revision])

  function recargarListado() {
    setErrorListado('')
    setErrorListado('')
    setCargando(true)
    setRevision((actual) => actual + 1)
  }

  function limpiar() {
    panel.cerrar()
    setId(null)
    setDatos({ ...VACIO })
  }

  function cambiar(evento) {
    const { name, value } = evento.target
    setDatos((anteriores) => ({ ...anteriores, [name]: value }))
  }

  function editar(refaccion) {
    panel.abrir()
    setId(refaccion.id_refaccion)
    setDatos({
      id_categoria: String(refaccion.id_categoria),
      nombre: refaccion.nombre,
      codigo: refaccion.codigo,
      precio_venta: refaccion.precio_venta,
      stock_minimo: String(refaccion.stock_minimo),
      clasificacion: refaccion.clasificacion,
      aplicaciones: refaccion.aplicaciones.map((app) => ({ ...app, clave: crypto.randomUUID() })),
    })
    setError('')
    setMensaje('')
  }

  function agregarAplicacion() {
    setDatos((actual) => ({ ...actual, aplicaciones: [...actual.aplicaciones, {
      clave: crypto.randomUUID(), marca: '', modelo: '', anio_inicial: '', anio_final: '', motorizacion: '',
    }] }))
  }

  function cambiarAplicacion(clave, campo, valor) {
    setDatos((actual) => ({ ...actual, aplicaciones: actual.aplicaciones.map((app) =>
      app.clave === clave ? { ...app, [campo]: valor } : app) }))
  }

  function quitarAplicacion(clave) {
    setDatos((actual) => ({ ...actual, aplicaciones: actual.aplicaciones.filter((app) => app.clave !== clave) }))
  }

  function nuevo() {
    limpiar()
    setError('')
    setMensaje('')
    panel.abrir()
  }

  function cancelar() {
    limpiar()
    setError('')
    setMensaje('')
  }

  async function guardar(evento) {
    evento.preventDefault()
    if (ocupado || cargando) return

    setOcupado(true)
    setError('')
    setMensaje('')

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      await solicitar(
        id === null ? '/api/refacciones/' : `/api/refacciones/${id}/`,
        {
          method: id === null ? 'POST' : 'PUT',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': sesion.csrfToken,
          },
          body: JSON.stringify({
            id_categoria: Number(datos.id_categoria),
            nombre: datos.nombre.trim(),
            codigo: datos.codigo.trim(),
            precio_venta: datos.precio_venta,
            stock_minimo: Number(datos.stock_minimo),
            clasificacion: datos.clasificacion,
            aplicaciones: datos.clasificacion === 'especifica' ? datos.aplicaciones.map((app) => ({
              marca: app.marca, modelo: app.modelo, anio_inicial: Number(app.anio_inicial),
              anio_final: Number(app.anio_final), motorizacion: app.motorizacion,
            })) : [],
          }),
        }
      )

      setMensaje(id === null ? 'Refacción registrada.' : 'Refacción actualizada.')
      limpiar()
      setCargando(true)
      setRevision((valor) => valor + 1)
    } catch (error) {
      setError(error.message)
    } finally {
      setOcupado(false)
    }
  }

  async function eliminar(refaccion) {
    if (ocupado || cargando) return
    if (!window.confirm(`¿Eliminar la refacción "${refaccion.nombre}"?`)) return

    setOcupado(true)
    setError('')
    setMensaje('')

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      await solicitar(`/api/refacciones/${refaccion.id_refaccion}/`, {
        method: 'DELETE',
        headers: { 'X-CSRFToken': sesion.csrfToken },
      })

      if (id === refaccion.id_refaccion) limpiar()

      setMensaje('Refacción eliminada.')
      setCargando(true)
      setRevision((valor) => valor + 1)
    } catch (error) {
      setError(error.message)
    } finally {
      setOcupado(false)
    }
  }

  return (
    <section>
      {error && !panel.abierto && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}

      {!cargando && !errorListado && categorias.length === 0 && (
        <p>Registra una categoría antes de agregar refacciones.</p>
      )}

      <div className="acciones-formulario"><button type="button" ref={referenciarDisparador} aria-expanded={panel.abierto} aria-controls={panel.id}
        disabled={ocupado || cargando} onClick={nuevo}>Nueva refacción</button></div>
      <FormularioRegistro panel={panel} titulo={id === null ? 'Nueva refacción' : `Editar refacción ${id}`}>
        {error && <p role="alert">{error}</p>}
        <form onSubmit={guardar}>
          <fieldset disabled={ocupado || cargando || categorias.length === 0}>
            <legend className="solo-lectores">
              {id === null ? 'Nueva refacción' : `Editar refacción ${id}`}
            </legend>

            <p>
              <label htmlFor="refaccion-categoria">Categoría</label>
              <br />
              <select
                id="refaccion-categoria"
                name="id_categoria"
                value={datos.id_categoria}
                onChange={cambiar}
                required
              >
                <option value="">Selecciona una categoría</option>
                {categorias.map((categoria) => (
                  <option key={categoria.id_categoria} value={categoria.id_categoria}>
                    {categoria.nombre}
                  </option>
                ))}
              </select>
            </p>

            {CAMPOS.map((campo) => (
              <p key={campo.nombre}>
                <label htmlFor={`refaccion-${campo.nombre}`}>
                  {campo.etiqueta}
                </label>
                <br />
                <input
                  id={`refaccion-${campo.nombre}`}
                  name={campo.nombre}
                  type={campo.tipo}
                  maxLength={campo.maxLength}
                  min={campo.min}
                  max={campo.max}
                  step={campo.step}
                  value={datos[campo.nombre]}
                  onChange={cambiar}
                  required
                />
              </p>
            ))}

            <p>
              <label htmlFor="refaccion-clasificacion">Clasificación</label>
              <select id="refaccion-clasificacion" name="clasificacion" value={datos.clasificacion} onChange={cambiar}>
                {Object.entries(CLASIFICACIONES).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </p>
            {datos.clasificacion === 'universal' && <p>{NOTA_UNIVERSAL}</p>}
            {datos.clasificacion === 'sin_clasificar' && <p>Compatibilidad por verificar. No se deduce por el nombre de la pieza.</p>}
            {datos.clasificacion !== 'especifica' && datos.aplicaciones.length > 0 && <p role="status">
              Al guardar se retirarán las aplicaciones del catálogo. Las validaciones históricas de órdenes se conservan.
            </p>}
            {datos.clasificacion === 'especifica' && <div className="aplicaciones-editor">
              <h3>Aplicaciones declaradas por el taller</h3>
              <p>Motorización vacía declara una aplicación sin esa restricción. Sin aplicaciones, la compatibilidad queda por verificar.</p>
              {datos.aplicaciones.map((app, index) => <fieldset key={app.clave}>
                <legend>Aplicación {index + 1}</legend>
                {[
                  ['marca', 'Marca', 'text', 50], ['modelo', 'Modelo', 'text', 50],
                  ['anio_inicial', 'Año inicial', 'number'], ['anio_final', 'Año final', 'number'],
                  ['motorizacion', 'Motorización (opcional)', 'text', 100],
                ].map(([campo, etiqueta, tipo, maximo]) => <p key={campo}>
                  <label htmlFor={`app-${app.clave}-${campo}`}>{etiqueta}</label>
                  <input id={`app-${app.clave}-${campo}`} type={tipo} value={app[campo]} maxLength={maximo}
                    min={tipo === 'number' ? (campo === 'anio_final' ? app.anio_inicial || 1900 : 1900) : undefined}
                    max={tipo === 'number' ? 2100 : undefined} step={tipo === 'number' ? 1 : undefined}
                    required={campo !== 'motorizacion'} onChange={(e) => cambiarAplicacion(app.clave, campo, e.target.value)} />
                </p>)}
                <button type="button" onClick={() => quitarAplicacion(app.clave)}>Quitar aplicación {index + 1}</button>
              </fieldset>)}
              <button type="button" onClick={agregarAplicacion}>Agregar aplicación</button>
            </div>}

            <button type="submit">
              {ocupado ? 'Procesando…' : id === null ? 'Registrar' : 'Guardar cambios'}
            </button>

            <button type="button" onClick={cancelar} disabled={ocupado}>
              {id === null ? 'Cancelar' : 'Cancelar edición'}
            </button>
          </fieldset>
        </form>
      </FormularioRegistro>

      <ControlesListado listado={listado} cargando={cargando} ocupado={ocupado} error={errorListado} onActualizar={recargarListado} />

      {cargando ? (
        <p>Cargando refacciones…</p>
      ) : errorListado ? null : refacciones.length === 0 ? (
        <p>No hay refacciones registradas.</p>
      ) : (
        <table className="tabla-listado">
          <thead>
            <tr>
              <th>ID</th>
              <th>Categoría</th>
              <th>Nombre</th>
              <th>Código</th>
              <th>Clasificación y aplicaciones</th>
              <th>Precio</th>
              <th>Stock mínimo</th>
              <th>Acciones</th>
            </tr>
          </thead>
          <tbody>
            {listado.registros.map((refaccion) => (
              <tr key={refaccion.id_refaccion}>
                <td>{refaccion.id_refaccion}</td>
                <td>{refaccion.categoria_nombre}</td>
                <td>{refaccion.nombre}</td>
                <td>{refaccion.codigo}</td>
                <td><CompatibilidadRefaccion refaccion={refaccion} /></td>
                <td>
                  {Number(refaccion.precio_venta).toLocaleString('es-MX', {
                    style: 'currency',
                    currency: 'MXN',
                  })}
                </td>
                <td>{refaccion.stock_minimo}</td>
                <td>
                  <button disabled={ocupado} onClick={() => editar(refaccion)}>
                    Editar
                  </button>
                  <button disabled={ocupado} onClick={() => eliminar(refaccion)}>
                    Eliminar
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}
