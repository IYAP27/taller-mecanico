import { useEffect, useState } from 'react'

export default function Categorias({ solicitar }) {
  const [categorias, setCategorias] = useState([])
  const [nombre, setNombre] = useState('')
  const [id, setId] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    let activo = true

    solicitar('/api/categoriasrefacciones/')
      .then((resultado) => {
        if (activo) setCategorias(resultado)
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
    setNombre('')
  }

  function editar(categoria) {
    setId(categoria.id_categoria)
    setNombre(categoria.nombre)
    setError('')
    setMensaje('')
  }

  async function guardar(evento) {
    evento.preventDefault()
    if (ocupado || cargando) return

    if (!nombre.trim()) {
      setError('Escribe el nombre de la categoría.')
      return
    }

    setOcupado(true)
    setError('')
    setMensaje('')

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      await solicitar(
        id === null
          ? '/api/categoriasrefacciones/'
          : `/api/categoriasrefacciones/${id}/`,
        {
          method: id === null ? 'POST' : 'PUT',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': sesion.csrfToken,
          },
          body: JSON.stringify({ nombre: nombre.trim() }),
        }
      )

      setMensaje(
        id === null ? 'Categoría registrada.' : 'Categoría actualizada.'
      )
      limpiar()
      setCargando(true)
      setRevision((valor) => valor + 1)
    } catch (error) {
      setError(error.message)
    } finally {
      setOcupado(false)
    }
  }

  async function eliminar(categoria) {
    if (ocupado || cargando) return
    if (!window.confirm(`¿Eliminar la categoría "${categoria.nombre}"?`)) {
      return
    }

    setOcupado(true)
    setError('')
    setMensaje('')

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      await solicitar(
        `/api/categoriasrefacciones/${categoria.id_categoria}/`,
        {
          method: 'DELETE',
          headers: { 'X-CSRFToken': sesion.csrfToken },
        }
      )

      if (id === categoria.id_categoria) limpiar()

      setMensaje('Categoría eliminada.')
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
      <h2>Categorías de refacciones</h2>

      {error && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}

      <form onSubmit={guardar}>
        <fieldset disabled={ocupado || cargando}>
          <legend>
            {id === null ? 'Nueva categoría' : `Editar categoría ${id}`}
          </legend>

          <p>
            <label htmlFor="categoria-nombre">Nombre</label>
            <br />
            <input
              id="categoria-nombre"
              name="nombre"
              value={nombre}
              onChange={(evento) => setNombre(evento.target.value)}
              maxLength={80}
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
        <p>Cargando categorías…</p>
      ) : categorias.length === 0 ? (
        <p>No hay categorías registradas.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Nombre</th>
              <th>Acciones</th>
            </tr>
          </thead>
          <tbody>
            {categorias.map((categoria) => (
              <tr key={categoria.id_categoria}>
                <td>{categoria.id_categoria}</td>
                <td>{categoria.nombre}</td>
                <td>
                  <button disabled={ocupado} onClick={() => editar(categoria)}>
                    Editar
                  </button>
                  <button disabled={ocupado} onClick={() => eliminar(categoria)}>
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