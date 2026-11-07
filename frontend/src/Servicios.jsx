import { useEffect, useState } from 'react'

const VACIO = { descripcion: '', costo_base: '' }

export default function Servicios({ solicitar }) {
  const [servicios, setServicios] = useState([])
  const [datos, setDatos] = useState({ ...VACIO })
  const [id, setId] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    let activo = true

    solicitar('/api/servicios/')
      .then((resultado) => {
        if (activo) setServicios(resultado)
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

  function editar(servicio) {
    setId(servicio.id_servicio)
    setDatos({
      descripcion: servicio.descripcion,
      costo_base: servicio.costo_base,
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
        id === null ? '/api/servicios/' : `/api/servicios/${id}/`,
        {
          method: id === null ? 'POST' : 'PUT',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': sesion.csrfToken,
          },
          body: JSON.stringify({
            descripcion: datos.descripcion.trim(),
            costo_base: datos.costo_base,
          }),
        }
      )

      setMensaje(id === null ? 'Servicio registrado.' : 'Servicio actualizado.')
      limpiar()
      setCargando(true)
      setRevision((valor) => valor + 1)
    } catch (error) {
      setError(error.message)
    } finally {
      setOcupado(false)
    }
  }

  async function eliminar(servicio) {
    if (ocupado || cargando) return

    if (!window.confirm(`¿Eliminar el servicio "${servicio.descripcion}"?`)) {
      return
    }

    setOcupado(true)
    setError('')
    setMensaje('')

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      await solicitar(`/api/servicios/${servicio.id_servicio}/`, {
        method: 'DELETE',
        headers: { 'X-CSRFToken': sesion.csrfToken },
      })

      if (id === servicio.id_servicio) limpiar()

      setMensaje('Servicio eliminado.')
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
      <h2>Servicios</h2>

      {error && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}

      <form onSubmit={guardar}>
        <fieldset disabled={ocupado || cargando}>
          <legend>
            {id === null ? 'Nuevo servicio' : `Editar servicio ${id}`}
          </legend>

          <p>
            <label htmlFor="servicio-descripcion">Descripción</label>
            <br />
            <input
              id="servicio-descripcion"
              name="descripcion"
              value={datos.descripcion}
              onChange={cambiar}
              maxLength={100}
              required
            />
          </p>

          <p>
            <label htmlFor="servicio-costo">Costo base (MXN)</label>
            <br />
            <input
              id="servicio-costo"
              name="costo_base"
              type="number"
              min="0"
              max="99999999.99"
              step="0.01"
              value={datos.costo_base}
              onChange={cambiar}
              required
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
        <p>Cargando servicios…</p>
      ) : servicios.length === 0 ? (
        <p>No hay servicios registrados.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Descripción</th>
              <th>Costo base</th>
              <th>Acciones</th>
            </tr>
          </thead>
          <tbody>
            {servicios.map((servicio) => (
              <tr key={servicio.id_servicio}>
                <td>{servicio.id_servicio}</td>
                <td>{servicio.descripcion}</td>
                <td>
                  {Number(servicio.costo_base).toLocaleString('es-MX', {
                    style: 'currency',
                    currency: 'MXN',
                  })}
                </td>
                <td>
                  <button disabled={ocupado} onClick={() => editar(servicio)}>
                    Editar
                  </button>
                  <button disabled={ocupado} onClick={() => eliminar(servicio)}>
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