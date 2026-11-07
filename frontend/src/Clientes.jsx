import { useEffect, useState } from 'react'

const VACIO = { nombre: '', telefono: '', correo: '' }

export default function Clientes({ solicitar }) {
  const [clientes, setClientes] = useState([])
  const [datos, setDatos] = useState({ ...VACIO })
  const [id, setId] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    let activo = true

    solicitar('/api/clientes/')
      .then((resultado) => {
        if (activo) setClientes(resultado)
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

  function editar(cliente) {
    setId(cliente.id_cliente)
    setDatos({
      nombre: cliente.nombre,
      telefono: cliente.telefono,
      correo: cliente.correo || '',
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
        id === null ? '/api/clientes/' : `/api/clientes/${id}/`,
        {
          method: id === null ? 'POST' : 'PUT',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': sesion.csrfToken,
          },
          body: JSON.stringify({
            nombre: datos.nombre.trim(),
            telefono: datos.telefono.trim(),
            correo: datos.correo.trim() || null,
          }),
        }
      )

      setMensaje(id === null ? 'Cliente registrado.' : 'Cliente actualizado.')
      limpiar()
      setCargando(true)
      setRevision((valor) => valor + 1)
    } catch (error) {
      setError(error.message)
    } finally {
      setOcupado(false)
    }
  }

  async function eliminar(cliente) {
    if (ocupado || cargando) return

    if (!window.confirm(`¿Eliminar a ${cliente.nombre}?`)) return

    setOcupado(true)
    setError('')
    setMensaje('')

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      await solicitar(`/api/clientes/${cliente.id_cliente}/`, {
        method: 'DELETE',
        headers: { 'X-CSRFToken': sesion.csrfToken },
      })

      if (id === cliente.id_cliente) limpiar()

      setMensaje('Cliente eliminado.')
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
      <h2>Clientes</h2>

      {error && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}

      <form onSubmit={guardar}>
        <fieldset disabled={ocupado || cargando}>
          <legend>{id === null ? 'Nuevo cliente' : `Editar cliente ${id}`}</legend>

          <p>
            <label htmlFor="cliente-nombre">Nombre</label>
            <br />
            <input
              id="cliente-nombre"
              name="nombre"
              value={datos.nombre}
              onChange={cambiar}
              maxLength={100}
              required
            />
          </p>

          <p>
            <label htmlFor="cliente-telefono">Teléfono</label>
            <br />
            <input
              id="cliente-telefono"
              name="telefono"
              type="tel"
              value={datos.telefono}
              onChange={cambiar}
              maxLength={20}
              required
            />
          </p>

          <p>
            <label htmlFor="cliente-correo">Correo (opcional)</label>
            <br />
            <input
              id="cliente-correo"
              name="correo"
              type="email"
              value={datos.correo}
              onChange={cambiar}
              maxLength={120}
            />
          </p>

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
        <p>Cargando clientes…</p>
      ) : clientes.length === 0 ? (
        <p>No hay clientes registrados.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Nombre</th>
              <th>Teléfono</th>
              <th>Correo</th>
              <th>Acciones</th>
            </tr>
          </thead>
          <tbody>
            {clientes.map((cliente) => (
              <tr key={cliente.id_cliente}>
                <td>{cliente.id_cliente}</td>
                <td>{cliente.nombre}</td>
                <td>{cliente.telefono}</td>
                <td>{cliente.correo || 'Sin correo'}</td>
                <td>
                  <button disabled={ocupado} onClick={() => editar(cliente)}>
                    Editar
                  </button>
                  <button disabled={ocupado} onClick={() => eliminar(cliente)}>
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