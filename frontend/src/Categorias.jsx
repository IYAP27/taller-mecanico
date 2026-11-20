import ControlesListado from './ControlesListado'
import useListado from './useListado.js'
import FormularioRegistro from './FormularioRegistro'
import usePanelRegistro from './usePanelRegistro.js'
import { useEffect, useState } from 'react'

export default function Categorias({ solicitar }) {
  const panel = usePanelRegistro()
  const { referenciarDisparador } = panel
  const [categorias, setCategorias] = useState([])
  const [nombre, setNombre] = useState('')
  const [id, setId] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)

  const listado = useListado(categorias, 'categorias')
  const [errorListado, setErrorListado] = useState('')

  useEffect(() => {
    let activo = true

    solicitar('/api/categoriasrefacciones/')
      .then((resultado) => {
        if (activo) setErrorListado('')
        if (activo) setCategorias(resultado)
      })
      .catch((error) => {
        if (activo) setErrorListado(error.message)
      })
      .finally(() => {
        if (activo) setCargando(false)
      })

    return () => {
      activo = false
    }
  }, [solicitar, revision])

  function recargarListado() {
    setErrorListado('')
    setErrorListado('')
    setCargando(true)
    setRevision((actual) => actual + 1)
  }

  function limpiar() {
    panel.cerrar()
    setId(null)
    setNombre('')
  }

  function editar(categoria) {
    panel.abrir()
    setId(categoria.id_categoria)
    setNombre(categoria.nombre)
    setError('')
    setMensaje('')
  }

  function nuevo() {
    limpiar()
    setError('')
    setMensaje('')
    panel.abrir()
  }

  function cancelar() {
    limpiar()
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
      {error && !panel.abierto && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}

      <div className="acciones-formulario"><button type="button" ref={referenciarDisparador} aria-expanded={panel.abierto} aria-controls={panel.id}
        disabled={ocupado || cargando} onClick={nuevo}>Nueva categoría</button></div>
      <FormularioRegistro panel={panel} titulo={id === null ? 'Nueva categoría' : `Editar categoría ${id}`}>
        {error && <p role="alert">{error}</p>}
        <form onSubmit={guardar}>
          <fieldset disabled={ocupado || cargando}>
            <legend className="solo-lectores">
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

            <button type="button" onClick={cancelar} disabled={ocupado}>
              {id === null ? 'Cancelar' : 'Cancelar edición'}
            </button>
          </fieldset>
        </form>
      </FormularioRegistro>

      <ControlesListado listado={listado} cargando={cargando} ocupado={ocupado} error={errorListado} onActualizar={recargarListado} />

      {cargando ? (
        <p>Cargando categorías…</p>
      ) : errorListado ? null : categorias.length === 0 ? (
        <p>No hay categorías registradas.</p>
      ) : (
        <table className="tabla-listado">
          <thead>
            <tr>
              <th>ID</th>
              <th>Nombre</th>
              <th>Acciones</th>
            </tr>
          </thead>
          <tbody>
            {listado.registros.map((categoria) => (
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
