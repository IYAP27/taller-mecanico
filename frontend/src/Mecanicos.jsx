import { useEffect, useState } from 'react'

const VACIO = { nombre: '', especialidad: '', telefono: '' }

const CAMPOS = [
  { nombre: 'nombre', etiqueta: 'Nombre', maximo: 100 },
  { nombre: 'especialidad', etiqueta: 'Especialidad', maximo: 80 },
  { nombre: 'telefono', etiqueta: 'Teléfono', maximo: 20, tipo: 'tel' },
]

export default function Mecanicos({ solicitar }) {
  const [mecanicos, setMecanicos] = useState([])
  const [datos, setDatos] = useState({ ...VACIO })
  const [id, setId] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    let activo = true

    solicitar('/api/mecanicos/')
      .then((resultado) => {
        if (activo) setMecanicos(resultado)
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

  function editar(mecanico) {
    setId(mecanico.id_mecanico)
    setDatos({
      nombre: mecanico.nombre,
      especialidad: mecanico.especialidad,
      telefono: mecanico.telefono,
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
        id === null ? '/api/mecanicos/' : `/api/mecanicos/${id}/`,
        {
          method: id === null ? 'POST' : 'PUT',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': sesion.csrfToken,
          },
          body: JSON.stringify({
            nombre: datos.nombre.trim(),
            especialidad: datos.especialidad.trim(),
            telefono: datos.telefono.trim(),
          }),
        }
      )

      setMensaje(id === null ? 'Mecánico registrado.' : 'Mecánico actualizado.')
      limpiar()
      setCargando(true)
      setRevision((valor) => valor + 1)
    } catch (error) {
      setError(error.message)
    } finally {
      setOcupado(false)
    }
  }

  async function eliminar(mecanico) {
    if (ocupado || cargando) return
    if (!window.confirm(`¿Eliminar a ${mecanico.nombre}?`)) return

    setOcupado(true)
    setError('')
    setMensaje('')

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      await solicitar(`/api/mecanicos/${mecanico.id_mecanico}/`, {
        method: 'DELETE',
        headers: { 'X-CSRFToken': sesion.csrfToken },
      })

      if (id === mecanico.id_mecanico) limpiar()

      setMensaje('Mecánico eliminado.')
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
      <h2>Mecánicos</h2>

      {error && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}

      <form onSubmit={guardar}>
        <fieldset disabled={ocupado || cargando}>
          <legend>
            {id === null ? 'Nuevo mecánico' : `Editar mecánico ${id}`}
          </legend>

          {CAMPOS.map((campo) => (
            <p key={campo.nombre}>
              <label htmlFor={`mecanico-${campo.nombre}`}>
                {campo.etiqueta}
              </label>
              <br />
              <input
                id={`mecanico-${campo.nombre}`}
                name={campo.nombre}
                type={campo.tipo || 'text'}
                value={datos[campo.nombre]}
                maxLength={campo.maximo}
                required
                onChange={(evento) => {
                  const valor = evento.target.value
                  setDatos((anteriores) => ({
                    ...anteriores,
                    [campo.nombre]: valor,
                  }))
                }}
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
        <p>Cargando mecánicos…</p>
      ) : mecanicos.length === 0 ? (
        <p>No hay mecánicos registrados.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Nombre</th>
              <th>Especialidad</th>
              <th>Teléfono</th>
              <th>Acciones</th>
            </tr>
          </thead>
          <tbody>
            {mecanicos.map((mecanico) => (
              <tr key={mecanico.id_mecanico}>
                <td>{mecanico.id_mecanico}</td>
                <td>{mecanico.nombre}</td>
                <td>{mecanico.especialidad}</td>
                <td>{mecanico.telefono}</td>
                <td>
                  <button disabled={ocupado} onClick={() => editar(mecanico)}>
                    Editar
                  </button>
                  <button disabled={ocupado} onClick={() => eliminar(mecanico)}>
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