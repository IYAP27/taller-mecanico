import { useEffect, useState } from 'react'
import useEnfocarPanel from './useEnfocarPanel.js'

function datosIniciales() {
  return {
    id_refaccion: '',
    cantidad: '1',
    costo_unitario: '',
  }
}

const moneda = new Intl.NumberFormat('es-MX', {
  style: 'currency',
  currency: 'MXN',
})

export default function DetalleCompra({ compra, apertura = 0, solicitar, onCerrar }) {
  const [detalles, setDetalles] = useState([])
  const [refacciones, setRefacciones] = useState([])
  const [datos, setDatos] = useState(datosIniciales)
  const [idEdicion, setIdEdicion] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)
  const encabezado = useEnfocarPanel(`${compra.id_compra}-${apertura}`, !cargando)
  const editor = useEnfocarPanel(idEdicion, idEdicion !== null && !cargando)

  useEffect(() => {
    let activo = true

    Promise.all([
      solicitar(`/api/detallecompra/?id_compra=${compra.id_compra}`),
      solicitar('/api/refacciones/'),
    ])
      .then(([listaDetalles, listaRefacciones]) => {
        if (!activo) return
        setDetalles(listaDetalles)
        setRefacciones(listaRefacciones)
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
  }, [solicitar, compra.id_compra, revision])

  function cambiar(evento) {
    const { name, value } = evento.target

    setDatos((actual) => ({
      ...actual,
      [name]: value,
      ...(name === 'id_refaccion' ? { costo_unitario: '' } : {}),
    }))
  }

  function limpiar() {
    setDatos(datosIniciales())
    setIdEdicion(null)
  }

  function recargar() {
    setCargando(true)
    setRevision((actual) => actual + 1)
  }

  function editar(detalle) {
    setError('')
    setMensaje('')
    setIdEdicion(detalle.id_detalle_compra)
    setDatos({
      id_refaccion: String(detalle.id_refaccion),
      cantidad: String(detalle.cantidad),
      costo_unitario: detalle.costo_unitario,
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
          ? `/api/detallecompra/${idEdicion}/`
          : '/api/detallecompra/',
        {
          method: editando ? 'PUT' : 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': sesion.csrfToken,
          },
          body: JSON.stringify({
            id_compra: compra.id_compra,
            id_refaccion: Number(datos.id_refaccion),
            cantidad: Number(datos.cantidad),
            costo_unitario: datos.costo_unitario,
          }),
        },
      )

      limpiar()
      setMensaje(
        editando
          ? 'Detalle actualizado.'
          : 'Refacción agregada a la compra.',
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

    const confirmado = window.confirm(
      `¿Quitar "${detalle.refaccion_nombre}" de esta compra?`,
    )
    if (!confirmado) return

    setError('')
    setMensaje('')
    setOcupado(true)

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      await solicitar(
        `/api/detallecompra/${detalle.id_detalle_compra}/`,
        {
          method: 'DELETE',
          headers: {
            'X-CSRFToken': sesion.csrfToken,
          },
        },
      )

      if (idEdicion === detalle.id_detalle_compra) limpiar()
      setMensaje('Refacción retirada de la compra.')
      recargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupado(false)
    }
  }

  const bloqueado = ocupado || cargando

  return (
    <section aria-label={`Detalle de la compra ${compra.id_compra}`}>
      <header>
        <h3 ref={encabezado} tabIndex={-1} className="destino-panel">
          Refacciones de la compra #{compra.id_compra}
        </h3>

        <button type="button" onClick={onCerrar} disabled={ocupado}>
          Cerrar detalle
        </button>
      </header>

      {error && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}
      {cargando && <p>Cargando detalle…</p>}

      {!cargando && refacciones.length === 0 && (
        <p>Primero registra una refacción en el catálogo.</p>
      )}

      <form onSubmit={guardar}>
        <fieldset disabled={bloqueado || refacciones.length === 0}>
          <legend ref={editor} tabIndex={-1} className="destino-panel">
            {idEdicion === null ? 'Agregar refacción' : 'Editar detalle'}
          </legend>

          <p>
            <label htmlFor="compra-refaccion">Refacción</label>
            <select
              id="compra-refaccion"
              name="id_refaccion"
              value={datos.id_refaccion}
              onChange={cambiar}
              required
            >
              <option value="">Selecciona una refacción</option>

              {refacciones.map((refaccion) => (
                <option
                  key={refaccion.id_refaccion}
                  value={refaccion.id_refaccion}
                >
                  {refaccion.codigo} — {refaccion.nombre}
                </option>
              ))}
            </select>
          </p>

          <p>
            <label htmlFor="compra-cantidad">Cantidad</label>
            <input
              id="compra-cantidad"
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
            <label htmlFor="compra-costo">Costo unitario</label>
            <input
              id="compra-costo"
              name="costo_unitario"
              type="number"
              min="0"
              max="99999999.99"
              step="0.01"
              value={datos.costo_unitario}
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
        <p>Esta compra todavía no tiene refacciones.</p>
      )}

      {detalles.length > 0 && (
        <table>
          <thead>
            <tr>
              <th scope="col">Código</th>
              <th scope="col">Refacción</th>
              <th scope="col">Cantidad</th>
              <th scope="col">Costo unitario</th>
              <th scope="col">Subtotal</th>
              <th scope="col">Acciones</th>
            </tr>
          </thead>

          <tbody>
            {detalles.map((detalle) => (
              <tr key={detalle.id_detalle_compra}>
                <td>{detalle.refaccion_codigo}</td>
                <td>{detalle.refaccion_nombre}</td>
                <td>{detalle.cantidad}</td>
                <td>{moneda.format(detalle.costo_unitario)}</td>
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
