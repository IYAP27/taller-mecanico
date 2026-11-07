import DetalleCompra from './DetalleCompra'
import { useEffect, useState } from 'react'

function datosIniciales() {
  const hoy = new Date()
  const fecha = [
    hoy.getFullYear(),
    String(hoy.getMonth() + 1).padStart(2, '0'),
    String(hoy.getDate()).padStart(2, '0'),
  ].join('-')

  return {
    id_proveedor: '',
    fecha,
    referencia: '',
  }
}

export default function Compras({ solicitar }) {
  const [compras, setCompras] = useState([])
  const [proveedores, setProveedores] = useState([])
  const [datos, setDatos] = useState(datosIniciales)
  const [idEdicion, setIdEdicion] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)
  const [compraDetalle, setCompraDetalle] = useState(null)  

  useEffect(() => {
    let activo = true

    Promise.all([
      solicitar('/api/compras/'),
      solicitar('/api/proveedores/'),
    ])
      .then(([listaCompras, listaProveedores]) => {
        if (!activo) return
        setCompras(listaCompras)
        setProveedores(listaProveedores)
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
  }, [solicitar, revision])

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

  function editar(compra) {
    setError('')
    setMensaje('')
    setIdEdicion(compra.id_compra)
    setDatos({
      id_proveedor: String(compra.id_proveedor),
      fecha: compra.fecha,
      referencia: compra.referencia,
    })
  }

  async function guardar(evento) {
    evento.preventDefault()
    if (ocupado || cargando) return

    setError('')
    setMensaje('')

    if (!datos.referencia.trim()) {
      setError('Escribe la referencia de la compra.')
      return
    }

    setOcupado(true)

    try {
      const sesion = await solicitar('/api/auth/sesion/')
      const editando = idEdicion !== null

      await solicitar(
        editando ? `/api/compras/${idEdicion}/` : '/api/compras/',
        {
          method: editando ? 'PUT' : 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': sesion.csrfToken,
          },
          body: JSON.stringify({
            id_proveedor: Number(datos.id_proveedor),
            fecha: datos.fecha,
            referencia: datos.referencia.trim(),
          }),
        },
      )

      limpiar()
      setMensaje(editando ? 'Compra actualizada.' : 'Compra registrada.')
      recargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupado(false)
    }
  }

  async function eliminar(compra) {
    if (ocupado || cargando) return

    const confirmado = window.confirm(
      `¿Eliminar la compra #${compra.id_compra}: ${compra.referencia}?`,
    )
    if (!confirmado) return

    setError('')
    setMensaje('')
    setOcupado(true)

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      await solicitar(`/api/compras/${compra.id_compra}/`, {
        method: 'DELETE',
        headers: {
          'X-CSRFToken': sesion.csrfToken,
        },
      })

      if (idEdicion === compra.id_compra) limpiar()
      setMensaje('Compra eliminada.')

      if (compraDetalle?.id_compra === compra.id_compra) {
        setCompraDetalle(null)
       }

      recargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupado(false)
    }
  }

  const bloqueado = ocupado || cargando

  return (
    <section>
      <h2>Compras a proveedores</h2>

      {error && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}
      {cargando && <p>Cargando compras…</p>}

      {!cargando && proveedores.length === 0 && (
        <p>Primero registra un proveedor para crear una compra.</p>
      )}

      <form onSubmit={guardar}>
        <fieldset disabled={bloqueado || proveedores.length === 0}>
          <legend>
            {idEdicion === null
              ? 'Nueva compra'
              : `Editar compra #${idEdicion}`}
          </legend>

          <p>
            <label htmlFor="compra-proveedor">Proveedor</label>
            <select
              id="compra-proveedor"
              name="id_proveedor"
              value={datos.id_proveedor}
              onChange={cambiar}
              required
            >
              <option value="">Selecciona un proveedor</option>

              {proveedores.map((proveedor) => (
                <option
                  key={proveedor.id_proveedor}
                  value={proveedor.id_proveedor}
                >
                  {proveedor.nombre} — ID {proveedor.id_proveedor}
                </option>
              ))}
            </select>
          </p>

          <p>
            <label htmlFor="compra-fecha">Fecha</label>
            <input
              id="compra-fecha"
              name="fecha"
              type="date"
              value={datos.fecha}
              onChange={cambiar}
              required
            />
          </p>

          <p>
            <label htmlFor="compra-referencia">Referencia</label>
            <input
              id="compra-referencia"
              name="referencia"
              value={datos.referencia}
              onChange={cambiar}
              maxLength={80}
              required
            />
          </p>

          <button type="submit">
            {ocupado
              ? 'Procesando…'
              : idEdicion === null
                ? 'Registrar'
                : 'Guardar cambios'}
          </button>

          {idEdicion !== null && (
            <button
              type="button"
              onClick={() => {
                limpiar()
                setError('')
                setMensaje('')
              }}
            >
              Cancelar edición
            </button>
          )}
        </fieldset>
      </form>

      {!cargando && compras.length === 0 && (
        <p>No hay compras registradas.</p>
      )}

      {compras.length > 0 && (
        <table>
          <thead>
            <tr>
              <th scope="col">ID</th>
              <th scope="col">Fecha</th>
              <th scope="col">Proveedor</th>
              <th scope="col">Referencia</th>
              <th scope="col">Acciones</th>
            </tr>
          </thead>

          <tbody>
            {compras.map((compra) => (
              <tr key={compra.id_compra}>
                <td>{compra.id_compra}</td>
                <td>{compra.fecha}</td>
                <td>{compra.proveedor_nombre}</td>
                <td>{compra.referencia}</td>
                <td>
                  <button
                    type="button"
                    disabled={bloqueado}
                    onClick={() => editar(compra)}
                  >
                    Editar
                  </button>{' '}
                  
                  <button
                    type="button"
                    disabled={bloqueado}
                    onClick={() => setCompraDetalle(compra)}
                  >
                    Ver refacciones
                  </button>{' '}

                  <button
                    type="button"
                    disabled={bloqueado}
                    onClick={() => eliminar(compra)}
                  >
                    Eliminar
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
        {compraDetalle && (
        <DetalleCompra
            key={compraDetalle.id_compra}
            compra={compraDetalle}
            solicitar={solicitar}
            onCerrar={() => setCompraDetalle(null)}
        />
        )}
    </section>
  )
}