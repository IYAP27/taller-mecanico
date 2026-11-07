import { useEffect, useState } from 'react'

function datosIniciales() {
  return {
    id_servicio: '',
    cantidad: '1',
    precio_unitario: '',
  }
}

const moneda = new Intl.NumberFormat('es-MX', {
  style: 'currency',
  currency: 'MXN',
})

export default function ServiciosOrden({ orden, solicitar, onCerrar }) {
  const [detalles, setDetalles] = useState([])
  const [servicios, setServicios] = useState([])
  const [datos, setDatos] = useState(datosIniciales)
  const [idEdicion, setIdEdicion] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    let activo = true

    Promise.all([
      solicitar(`/api/detalleorden/?id_orden=${orden.id_orden}`),
      solicitar('/api/servicios/'),
    ])
      .then(([listaDetalles, listaServicios]) => {
        if (!activo) return
        setDetalles(listaDetalles)
        setServicios(listaServicios)
      })
      .catch((err) => {
        if (activo) setError(err.message)
      })
      .finally(() => {
        if (activo) setCargando(false)
      })

    return () => {
      activo = false
    }
  }, [solicitar, orden.id_orden, revision])

  function limpiar() {
    setDatos(datosIniciales())
    setIdEdicion(null)
  }

  function recargar() {
    setCargando(true)
    setRevision((actual) => actual + 1)
  }

  function cambiar(evento) {
    const { name, value } = evento.target

    setDatos((actual) => {
      if (name === 'id_servicio') {
        const servicio = servicios.find(
          (item) => String(item.id_servicio) === value,
        )

        return {
          ...actual,
          id_servicio: value,
          precio_unitario: servicio?.costo_base ?? '',
        }
      }

      return { ...actual, [name]: value }
    })
  }

  function editar(detalle) {
    setError('')
    setMensaje('')
    setIdEdicion(detalle.id_detalle)
    setDatos({
      id_servicio: String(detalle.id_servicio),
      cantidad: String(detalle.cantidad),
      precio_unitario: detalle.precio_unitario,
    })
  }

  async function guardar(evento) {
    evento.preventDefault()
    if (ocupado || cargando) return

    setError('')
    setMensaje('')
    setOcupado(true)

    try {
      const sesion = await solicitar('/api/auth/sesion/')
      const editando = idEdicion !== null

      await solicitar(
        editando
          ? `/api/detalleorden/${idEdicion}/`
          : '/api/detalleorden/',
        {
          method: editando ? 'PUT' : 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': sesion.csrfToken,
          },
          body: JSON.stringify({
            id_orden: orden.id_orden,
            id_servicio: Number(datos.id_servicio),
            cantidad: Number(datos.cantidad),
            precio_unitario: datos.precio_unitario,
          }),
        },
      )

      limpiar()
      setMensaje(
        editando ? 'Servicio actualizado.' : 'Servicio agregado a la orden.',
      )
      recargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupado(false)
    }
  }

  async function eliminar(detalle) {
    if (ocupado || cargando) return

    if (!window.confirm(
      `¿Quitar "${detalle.servicio_descripcion}" de esta orden?`,
    )) return

    setError('')
    setMensaje('')
    setOcupado(true)

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      await solicitar(`/api/detalleorden/${detalle.id_detalle}/`, {
        method: 'DELETE',
        headers: {
          'X-CSRFToken': sesion.csrfToken,
        },
      })

      if (idEdicion === detalle.id_detalle) limpiar()
      setMensaje('Servicio retirado de la orden.')
      recargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupado(false)
    }
  }

  const bloqueado = ocupado || cargando

  return (
    <section aria-label={`Servicios de la orden ${orden.id_orden}`}>
      <header>
        <h3>
          Servicios de la orden #{orden.id_orden}
          {' — '}{orden.vehiculo_placas}
        </h3>
        <button type="button" onClick={onCerrar} disabled={ocupado}>
          Cerrar servicios
        </button>
      </header>

      {error && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}
      {cargando && <p>Cargando servicios…</p>}

      {!cargando && servicios.length === 0 && (
        <p>Primero registra un servicio en el catálogo de Servicios.</p>
      )}

      <form onSubmit={guardar}>
        <fieldset disabled={bloqueado || servicios.length === 0}>
          <legend>
            {idEdicion === null ? 'Agregar servicio' : 'Editar servicio'}
          </legend>

          <p>
            <label htmlFor="detalle-servicio">Servicio</label>
            <select
              id="detalle-servicio"
              name="id_servicio"
              value={datos.id_servicio}
              onChange={cambiar}
              required
            >
              <option value="">Selecciona un servicio</option>
              {servicios.map((servicio) => (
                <option
                  key={servicio.id_servicio}
                  value={servicio.id_servicio}
                >
                  {servicio.descripcion} — ID {servicio.id_servicio}
                </option>
              ))}
            </select>
          </p>

          <p>
            <label htmlFor="detalle-cantidad">Cantidad</label>
            <input
              id="detalle-cantidad"
              name="cantidad"
              type="number"
              min="1"
              max="2147483647"
              step="1"
              value={datos.cantidad}
              onChange={cambiar}
              required
            />
          </p>

          <p>
            <label htmlFor="detalle-precio">Precio unitario</label>
            <input
              id="detalle-precio"
              name="precio_unitario"
              type="number"
              min="0"
              max="99999999.99"
              step="0.01"
              value={datos.precio_unitario}
              onChange={cambiar}
              required
            />
          </p>

          <button type="submit">
            {ocupado
              ? 'Procesando…'
              : idEdicion === null
                ? 'Agregar'
                : 'Guardar cambios'}
          </button>

          {idEdicion !== null && (
            <button type="button" onClick={limpiar}>
              Cancelar edición
            </button>
          )}
        </fieldset>
      </form>

      {!cargando && detalles.length === 0 && (
        <p>Esta orden todavía no tiene servicios.</p>
      )}

      {detalles.length > 0 && (
        <table>
          <thead>
            <tr>
              <th scope="col">Servicio</th>
              <th scope="col">Cantidad</th>
              <th scope="col">Precio unitario</th>
              <th scope="col">Subtotal</th>
              <th scope="col">Acciones</th>
            </tr>
          </thead>
          <tbody>
            {detalles.map((detalle) => (
              <tr key={detalle.id_detalle}>
                <td>{detalle.servicio_descripcion}</td>
                <td>{detalle.cantidad}</td>
                <td>{moneda.format(detalle.precio_unitario)}</td>
                <td>{moneda.format(detalle.subtotal)}</td>
                <td>
                  <button
                    type="button"
                    disabled={bloqueado}
                    onClick={() => editar(detalle)}
                  >
                    Editar
                  </button>{' '}
                  <button
                    type="button"
                    disabled={bloqueado}
                    onClick={() => eliminar(detalle)}
                  >
                    Quitar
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