import { useEffect, useState } from 'react'
import CompatibilidadRefaccion from './CompatibilidadRefaccion'
import { ESTADOS_COMPATIBILIDAD } from './compatibilidad'

function datosIniciales() {
  return {
    id_refaccion: '',
    cantidad: '1',
    precio_unitario: '',
    confirmar_compatibilidad: false,
    observacion_compatibilidad: '',
  }
}

const moneda = new Intl.NumberFormat('es-MX', {
  style: 'currency',
  currency: 'MXN',
})

export default function RefaccionesOrden({ orden, solicitar, onCerrar }) {
  const [detalles, setDetalles] = useState([])
  const [refacciones, setRefacciones] = useState([])
  const [vehiculo, setVehiculo] = useState(null)
  const [filtro, setFiltro] = useState('todas')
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
      solicitar(`/api/refaccionesorden/?id_orden=${orden.id_orden}`),
      solicitar(`/api/refacciones/para-orden/?id_orden=${orden.id_orden}`),
    ])
      .then(([listaDetalles, listaRefacciones]) => {
        if (!activo) return
        setDetalles(listaDetalles)
        setRefacciones(listaRefacciones.refacciones)
        setVehiculo(listaRefacciones.vehiculo)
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
    const { name, value, type, checked } = evento.target

    setDatos((actual) => {
      if (name === 'id_refaccion') {
        const refaccion = refacciones.find(
          (item) => String(item.id_refaccion) === value,
        )

        return {
          ...actual,
          id_refaccion: value,
          precio_unitario: refaccion?.precio_venta ?? '',
          confirmar_compatibilidad: false,
          observacion_compatibilidad: '',
        }
      }

      return { ...actual, [name]: type === 'checkbox' ? checked : value }
    })
  }

  function editar(detalle) {
    setError('')
    setMensaje('')
    setIdEdicion(detalle.id_refaccion_orden)
    setDatos({
      id_refaccion: String(detalle.id_refaccion),
      cantidad: String(detalle.cantidad),
      precio_unitario: detalle.precio_unitario,
      confirmar_compatibilidad: false,
      observacion_compatibilidad: '',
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
          ? `/api/refaccionesorden/${idEdicion}/`
          : '/api/refaccionesorden/',
        {
          method: editando ? 'PUT' : 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': sesion.csrfToken,
          },
          body: JSON.stringify({
            id_orden: orden.id_orden,
            id_refaccion: Number(datos.id_refaccion),
            cantidad: Number(datos.cantidad),
            precio_unitario: datos.precio_unitario,
            confirmar_compatibilidad: datos.confirmar_compatibilidad,
            observacion_compatibilidad: datos.observacion_compatibilidad,
          }),
        },
      )

      limpiar()
      setMensaje(
        editando
          ? 'Refacción actualizada.'
          : 'Refacción agregada a la orden.',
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
      `¿Quitar "${detalle.refaccion_nombre}" de esta orden?`,
    )
    if (!confirmado) return

    setError('')
    setMensaje('')
    setOcupado(true)

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      await solicitar(
        `/api/refaccionesorden/${detalle.id_refaccion_orden}/`,
        {
          method: 'DELETE',
          headers: {
            'X-CSRFToken': sesion.csrfToken,
          },
        },
      )

      if (idEdicion === detalle.id_refaccion_orden) limpiar()
      setMensaje('Refacción retirada de la orden.')
      recargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupado(false)
    }
  }

  const bloqueado = ocupado || cargando || Boolean(error && !vehiculo)
  const seleccion = refacciones.find((part) => String(part.id_refaccion) === datos.id_refaccion)
  const resultado = seleccion?.compatibilidad
  const opciones = refacciones.filter((part) => String(part.id_refaccion) === datos.id_refaccion || filtro === 'todas'
    || (filtro === 'compatibles' && part.compatibilidad.estado === 'compatible')
    || (filtro === 'universales' && part.clasificacion === 'universal'))
  const pendienteConfirmar = resultado?.estado === 'por_verificar'
    && (!datos.confirmar_compatibilidad || !datos.observacion_compatibilidad.trim())

  return (
    <section aria-label={`Refacciones de la orden ${orden.id_orden}`}>
      <header>
        <h3>
          Refacciones de la orden #{orden.id_orden}
          {' — '}{orden.vehiculo_placas}
        </h3>

        <button type="button" onClick={onCerrar} disabled={ocupado}>
          Cerrar refacciones
        </button>
      </header>

      {vehiculo && <p><strong>Vehículo:</strong> {vehiculo.placas} · {vehiculo.marca} {vehiculo.modelo}
        {' · '}{vehiculo.anio} · Motorización: {vehiculo.motorizacion || 'Por verificar'}</p>}
      <p>La compatibilidad se compara con aplicaciones declaradas por el taller. La selección se revalida al guardar.</p>
      <button type="button" disabled={ocupado || cargando} onClick={() => {
        setError(''); setDatos((actual) => ({ ...actual, confirmar_compatibilidad: false })); recargar()
      }}>Actualizar compatibilidad</button>

      {error && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}
      {cargando && <p>Cargando refacciones…</p>}

      {!cargando && !error && refacciones.length === 0 && (
        <p>Primero registra una refacción en el catálogo de Refacciones.</p>
      )}

      <form onSubmit={guardar}>
        <fieldset disabled={bloqueado || refacciones.length === 0}>
          <legend>
            {idEdicion === null ? 'Agregar refacción' : 'Editar refacción'}
          </legend>

          <p>
            <label htmlFor="filtro-compatibilidad">Mostrar refacciones</label>
            <select id="filtro-compatibilidad" value={filtro} onChange={(e) => setFiltro(e.target.value)}>
              <option value="compatibles">Compatibles (incluye universales)</option>
              <option value="universales">Universales</option>
              <option value="todas">Todas</option>
            </select>
          </p>
          <p>
            <label htmlFor="orden-refaccion">Refacción</label>
            <select
              id="orden-refaccion"
              name="id_refaccion"
              value={datos.id_refaccion}
              onChange={cambiar}
              required
            >
              <option value="">Selecciona una refacción</option>

              {opciones.map((refaccion) => (
                <option
                  key={refaccion.id_refaccion}
                  value={refaccion.id_refaccion}
                >
                  {refaccion.codigo} — {refaccion.nombre} · {ESTADOS_COMPATIBILIDAD[refaccion.compatibilidad.estado]}
                </option>
              ))}
            </select>
          </p>

          {seleccion && <div className="compatibilidad-seleccion">
            <p role="status"><strong>{ESTADOS_COMPATIBILIDAD[resultado.estado]}</strong>: {resultado.motivo}</p>
            <CompatibilidadRefaccion refaccion={seleccion} />
          </div>}
          {resultado?.estado === 'por_verificar' && <div className="compatibilidad-confirmacion">
            <label htmlFor="confirmar-compatibilidad">
              <input id="confirmar-compatibilidad" type="checkbox" name="confirmar_compatibilidad"
                checked={datos.confirmar_compatibilidad} onChange={cambiar} required />
              Confirmo que revisé la compatibilidad pendiente y autorizo usar esta pieza.
            </label>
            <label htmlFor="observacion-compatibilidad">Observación de la verificación (obligatoria)</label>
            <textarea id="observacion-compatibilidad" name="observacion_compatibilidad" maxLength={1000}
              value={datos.observacion_compatibilidad} onChange={cambiar} required />
          </div>}

          <p>
            <label htmlFor="refaccion-orden-cantidad">Cantidad</label>
            <input
              id="refaccion-orden-cantidad"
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
            <label htmlFor="refaccion-orden-precio">Precio unitario</label>
            <input
              id="refaccion-orden-precio"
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

          <button type="submit" disabled={resultado?.estado === 'incompatible' || pendienteConfirmar}>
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

      {!cargando && !error && detalles.length === 0 && (
        <p>Esta orden todavía no tiene refacciones.</p>
      )}

      {detalles.length > 0 && (
        <table>
          <thead>
            <tr>
              <th scope="col">Código</th>
              <th scope="col">Refacción</th>
              <th scope="col">Validación registrada</th>
              <th scope="col">Cantidad</th>
              <th scope="col">Precio unitario</th>
              <th scope="col">Subtotal</th>
              <th scope="col">Acciones</th>
            </tr>
          </thead>

          <tbody>
            {detalles.map((detalle) => (
              <tr key={detalle.id_refaccion_orden}>
                <td>{detalle.refaccion_codigo}</td>
                <td>{detalle.refaccion_nombre}</td>
                <td>
                  {!detalle.historial_compatibilidad?.length ? <p>Sin evaluación histórica. Compatibilidad por verificar.</p>
                    : <details><summary>{ESTADOS_COMPATIBILIDAD[detalle.historial_compatibilidad[0].estado]} al guardar</summary>
                      <p>Este historial conserva la evaluación registrada; el catálogo actual puede haber cambiado.</p>
                      {detalle.historial_compatibilidad.map((item) => <div key={item.id_validacion} className="validacion-historica">
                        <p>{new Date(item.fecha).toLocaleString('es-MX')} · Usuario #{item.usuario} · {ESTADOS_COMPATIBILIDAD[item.estado]}</p>
                        <p>{item.evidencia.refaccion.codigo} · {item.evidencia.vehiculo.marca} {item.evidencia.vehiculo.modelo}
                          {' '}{item.evidencia.vehiculo.anio} · {item.evidencia.vehiculo.motorizacion || 'Motorización por verificar'}</p>
                        <p>{item.evidencia.resultado.motivo}</p>
                        <CompatibilidadRefaccion refaccion={{
                          ...item.evidencia.refaccion, aplicaciones: item.evidencia.aplicaciones,
                        }} />
                        {item.observacion && <p>Observación: {item.observacion}</p>}
                      </div>)}
                    </details>}
                </td>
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
