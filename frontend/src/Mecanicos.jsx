import ControlesListado from './ControlesListado'
import useListado from './useListado.js'
import FormularioRegistro from './FormularioRegistro'
import usePanelRegistro from './usePanelRegistro.js'
import { useEffect, useState } from 'react'

const VACIO = { nombre: '', especialidad: '', telefono: '' }

const CAMPOS = [
  { nombre: 'nombre', etiqueta: 'Nombre', maximo: 100 },
  { nombre: 'especialidad', etiqueta: 'Especialidad', maximo: 80 },
  { nombre: 'telefono', etiqueta: 'Teléfono', maximo: 20, tipo: 'tel' },
]

export default function Mecanicos({ solicitar }) {
  const panel = usePanelRegistro()
  const { referenciarDisparador } = panel
  const [mecanicos, setMecanicos] = useState([])
  const [datos, setDatos] = useState({ ...VACIO })
  const [id, setId] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)

  const listado = useListado(mecanicos, 'mecanicos')
  const [errorListado, setErrorListado] = useState('')

  useEffect(() => {
    let activo = true

    solicitar('/api/mecanicos/')
      .then((resultado) => {
        if (activo) setErrorListado('')
        if (activo) setMecanicos(resultado)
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
    setDatos({ ...VACIO })
  }

  function editar(mecanico) {
    panel.abrir()
    setId(mecanico.id_mecanico)
    setDatos({
      nombre: mecanico.nombre,
      especialidad: mecanico.especialidad,
      telefono: mecanico.telefono,
    })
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
      {error && !panel.abierto && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}

      <div className="acciones-formulario"><button type="button" ref={referenciarDisparador} aria-expanded={panel.abierto} aria-controls={panel.id}
        disabled={ocupado || cargando} onClick={nuevo}>Nuevo mecánico</button></div>
      <FormularioRegistro panel={panel} titulo={id === null ? 'Nuevo mecánico' : `Editar mecánico ${id}`}>
        {error && <p role="alert">{error}</p>}
        <form onSubmit={guardar}>
          <fieldset disabled={ocupado || cargando}>
            <legend className="solo-lectores">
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

            <button type="button" onClick={cancelar} disabled={ocupado}>
              {id === null ? 'Cancelar' : 'Cancelar edición'}
            </button>
          </fieldset>
        </form>
      </FormularioRegistro>

      <ControlesListado listado={listado} cargando={cargando} ocupado={ocupado} error={errorListado} onActualizar={recargarListado} />

      {cargando ? (
        <p>Cargando mecánicos…</p>
      ) : errorListado ? null : mecanicos.length === 0 ? (
        <p>No hay mecánicos registrados.</p>
      ) : (
        <table className="tabla-listado">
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
            {listado.registros.map((mecanico) => (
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
