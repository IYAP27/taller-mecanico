import { useEffect, useState } from 'react'

const VACIO = {
  id_categoria: '',
  nombre: '',
  codigo: '',
  precio_venta: '',
  stock_minimo: '',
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
  const [refacciones, setRefacciones] = useState([])
  const [categorias, setCategorias] = useState([])
  const [datos, setDatos] = useState({ ...VACIO })
  const [id, setId] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    let activo = true

    Promise.all([
      solicitar('/api/refacciones/'),
      solicitar('/api/categoriasrefacciones/'),
    ])
      .then(([listaRefacciones, listaCategorias]) => {
        if (activo) {
          setRefacciones(listaRefacciones)
          setCategorias(listaCategorias)
        }
      })
      .catch((error) => {
        if (activo) setError(error.message)
      })
      .finally(() => {
        if (activo) setCargando(false)
      })

    return () => {
      activo = false
    }
  }, [solicitar, revision])

  function limpiar() {
    setId(null)
    setDatos({ ...VACIO })
  }

  function cambiar(evento) {
    const { name, value } = evento.target
    setDatos((anteriores) => ({ ...anteriores, [name]: value }))
  }

  function editar(refaccion) {
    setId(refaccion.id_refaccion)
    setDatos({
      id_categoria: String(refaccion.id_categoria),
      nombre: refaccion.nombre,
      codigo: refaccion.codigo,
      precio_venta: refaccion.precio_venta,
      stock_minimo: String(refaccion.stock_minimo),
    })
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
      <h2>Refacciones</h2>

      {error && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}

      {!cargando && categorias.length === 0 && (
        <p>Registra una categoría antes de agregar refacciones.</p>
      )}

      <form onSubmit={guardar}>
        <fieldset disabled={ocupado || cargando || categorias.length === 0}>
          <legend>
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

          <button type="submit">
            {ocupado ? 'Procesando…' : id === null ? 'Registrar' : 'Guardar cambios'}
          </button>

          {id !== null && (
            <button type="button" onClick={limpiar}>
              Cancelar edición
            </button>
          )}
        </fieldset>
      </form>

      {cargando ? (
        <p>Cargando refacciones…</p>
      ) : refacciones.length === 0 ? (
        <p>No hay refacciones registradas.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Categoría</th>
              <th>Nombre</th>
              <th>Código</th>
              <th>Precio</th>
              <th>Stock mínimo</th>
              <th>Acciones</th>
            </tr>
          </thead>
          <tbody>
            {refacciones.map((refaccion) => (
              <tr key={refaccion.id_refaccion}>
                <td>{refaccion.id_refaccion}</td>
                <td>{refaccion.categoria_nombre}</td>
                <td>{refaccion.nombre}</td>
                <td>{refaccion.codigo}</td>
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