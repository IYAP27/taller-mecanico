import { useEffect, useState } from 'react'

const METODOS = ['Efectivo', 'Tarjeta', 'Transferencia']

const moneda = new Intl.NumberFormat('es-MX', {
  style: 'currency',
  currency: 'MXN',
})

function datosIniciales() {
  const hoy = new Date()
  const fecha = [
    hoy.getFullYear(),
    String(hoy.getMonth() + 1).padStart(2, '0'),
    String(hoy.getDate()).padStart(2, '0'),
  ].join('-')

  return {
    fecha,
    monto: '',
    metodo: 'Efectivo',
  }
}

export default function PagosOrden({ orden, solicitar, onCerrar }) {
  const [pagos, setPagos] = useState([])
  const [datos, setDatos] = useState(datosIniciales)
  const [idEdicion, setIdEdicion] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    let activo = true

    solicitar(`/api/pagos/?id_orden=${orden.id_orden}`)
      .then((lista) => {
        if (activo) setPagos(lista)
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

  function cambiar(evento) {
    const { name, value } = evento.target
    setDatos((actual) => ({ ...actual, [name]: value }))
  }

  function limpiar() {
    setDatos(datosIniciales())
    setIdEdicion(null)
  }

  function recargar() {
    setCargando(true)
    setRevision((actual) => actual + 1)
  }

  function editar(pago) {
    setError('')
    setMensaje('')
    setIdEdicion(pago.id_pago)
    setDatos({
      fecha: pago.fecha,
      monto: pago.monto,
      metodo: pago.metodo,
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
        editando ? `/api/pagos/${idEdicion}/` : '/api/pagos/',
        {
          method: editando ? 'PUT' : 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': sesion.csrfToken,
          },
          body: JSON.stringify({
            id_orden: orden.id_orden,
            fecha: datos.fecha,
            monto: datos.monto,
            metodo: datos.metodo,
          }),
        },
      )

      limpiar()
      setMensaje(editando ? 'Pago actualizado.' : 'Pago registrado.')
      recargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupado(false)
    }
  }

  async function eliminar(pago) {
    if (ocupado || cargando) return

    const confirmado = window.confirm(
      `¿Eliminar el pago #${pago.id_pago} de ${moneda.format(pago.monto)}?`,
    )
    if (!confirmado) return

    setError('')
    setMensaje('')
    setOcupado(true)

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      await solicitar(`/api/pagos/${pago.id_pago}/`, {
        method: 'DELETE',
        headers: {
          'X-CSRFToken': sesion.csrfToken,
        },
      })

      if (idEdicion === pago.id_pago) limpiar()
      setMensaje('Pago eliminado.')
      recargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupado(false)
    }
  }

  const bloqueado = ocupado || cargando

  return (
    <section aria-label={`Pagos de la orden ${orden.id_orden}`}>
      <header>
        <h3>
          Pagos de la orden #{orden.id_orden}
          {' — '}{orden.vehiculo_placas}
        </h3>

        <button type="button" onClick={onCerrar} disabled={ocupado}>
          Cerrar pagos
        </button>
      </header>

      {error && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}
      {cargando && <p>Cargando pagos…</p>}

      <form onSubmit={guardar}>
        <fieldset disabled={bloqueado}>
          <legend>
            {idEdicion === null ? 'Nuevo pago' : `Editar pago #${idEdicion}`}
          </legend>

          <p>
            <label htmlFor="pago-fecha">Fecha</label>
            <input
              id="pago-fecha"
              name="fecha"
              type="date"
              value={datos.fecha}
              onChange={cambiar}
              required
            />
          </p>

          <p>
            <label htmlFor="pago-monto">Monto</label>
            <input
              id="pago-monto"
              name="monto"
              type="number"
              min="0.01"
              max="99999999.99"
              step="0.01"
              value={datos.monto}
              onChange={cambiar}
              required
            />
          </p>

          <p>
            <label htmlFor="pago-metodo">Método de pago</label>
            <select
              id="pago-metodo"
              name="metodo"
              value={datos.metodo}
              onChange={cambiar}
              required
            >
              {METODOS.map((metodo) => (
                <option key={metodo} value={metodo}>
                  {metodo}
                </option>
              ))}
            </select>
          </p>

          <button type="submit">
            {ocupado
              ? 'Procesando…'
              : idEdicion === null
                ? 'Registrar pago'
                : 'Guardar cambios'}
          </button>

          {idEdicion !== null && (
            <button type="button" onClick={limpiar}>
              Cancelar edición
            </button>
          )}
        </fieldset>
      </form>

      {!cargando && pagos.length === 0 && (
        <p>Esta orden todavía no tiene pagos.</p>
      )}

      {pagos.length > 0 && (
        <table>
          <thead>
            <tr>
              <th scope="col">ID</th>
              <th scope="col">Fecha</th>
              <th scope="col">Monto</th>
              <th scope="col">Método</th>
              <th scope="col">Acciones</th>
            </tr>
          </thead>

          <tbody>
            {pagos.map((pago) => (
              <tr key={pago.id_pago}>
                <td>{pago.id_pago}</td>
                <td>{pago.fecha}</td>
                <td>{moneda.format(pago.monto)}</td>
                <td>{pago.metodo}</td>
                <td>
                  <button
                    type="button"
                    disabled={bloqueado}
                    onClick={() => editar(pago)}
                  >
                    Editar
                  </button>{' '}

                  <button
                    type="button"
                    disabled={bloqueado}
                    onClick={() => eliminar(pago)}
                  >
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