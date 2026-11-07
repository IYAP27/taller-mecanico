import { useEffect, useState } from 'react'

function datosIniciales() {
  const hoy = new Date()
  const fecha = [
    hoy.getFullYear(),
    String(hoy.getMonth() + 1).padStart(2, '0'),
    String(hoy.getDate()).padStart(2, '0'),
  ].join('-')

  return {
    fecha,
    descripcion: '',
  }
}

export default function DiagnosticosOrden({ orden, solicitar, onCerrar }) {
  const [diagnosticos, setDiagnosticos] = useState([])
  const [datos, setDatos] = useState(datosIniciales)
  const [idEdicion, setIdEdicion] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    let activo = true

    solicitar(`/api/diagnosticos/?id_orden=${orden.id_orden}`)
      .then((lista) => {
        if (activo) setDiagnosticos(lista)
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

  function editar(diagnostico) {
    setError('')
    setMensaje('')
    setIdEdicion(diagnostico.id_diagnostico)
    setDatos({
      fecha: diagnostico.fecha,
      descripcion: diagnostico.descripcion,
    })
  }

  async function guardar(evento) {
    evento.preventDefault()
    if (ocupado || cargando) return

    setError('')
    setMensaje('')

    if (!datos.descripcion.trim()) {
      setError('Escribe la descripción del diagnóstico.')
      return
    }

    setOcupado(true)

    try {
      const sesion = await solicitar('/api/auth/sesion/')
      const editando = idEdicion !== null

      await solicitar(
        editando
          ? `/api/diagnosticos/${idEdicion}/`
          : '/api/diagnosticos/',
        {
          method: editando ? 'PUT' : 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': sesion.csrfToken,
          },
          body: JSON.stringify({
            id_orden: orden.id_orden,
            fecha: datos.fecha,
            descripcion: datos.descripcion.trim(),
          }),
        },
      )

      limpiar()
      setMensaje(
        editando
          ? 'Diagnóstico actualizado.'
          : 'Diagnóstico registrado.',
      )
      recargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupado(false)
    }
  }

  async function eliminar(diagnostico) {
    if (ocupado || cargando) return

    const confirmado = window.confirm(
      `¿Eliminar el diagnóstico #${diagnostico.id_diagnostico}?`,
    )
    if (!confirmado) return

    setError('')
    setMensaje('')
    setOcupado(true)

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      await solicitar(
        `/api/diagnosticos/${diagnostico.id_diagnostico}/`,
        {
          method: 'DELETE',
          headers: {
            'X-CSRFToken': sesion.csrfToken,
          },
        },
      )

      if (idEdicion === diagnostico.id_diagnostico) limpiar()
      setMensaje('Diagnóstico eliminado.')
      recargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupado(false)
    }
  }

  const bloqueado = ocupado || cargando

  return (
    <section aria-label={`Diagnósticos de la orden ${orden.id_orden}`}>
      <header>
        <h3>
          Diagnósticos de la orden #{orden.id_orden}
          {' — '}{orden.vehiculo_placas}
        </h3>

        <button type="button" onClick={onCerrar} disabled={ocupado}>
          Cerrar diagnósticos
        </button>
      </header>

      {error && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}
      {cargando && <p>Cargando diagnósticos…</p>}

      <form onSubmit={guardar}>
        <fieldset disabled={bloqueado}>
          <legend>
            {idEdicion === null
              ? 'Nuevo diagnóstico'
              : `Editar diagnóstico #${idEdicion}`}
          </legend>

          <p>
            <label htmlFor="diagnostico-fecha">Fecha</label>
            <input
              id="diagnostico-fecha"
              name="fecha"
              type="date"
              value={datos.fecha}
              onChange={cambiar}
              required
            />
          </p>

          <p>
            <label htmlFor="diagnostico-descripcion">Descripción</label>
            <input
              id="diagnostico-descripcion"
              name="descripcion"
              maxLength={200}
              value={datos.descripcion}
              onChange={cambiar}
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

      {!cargando && diagnosticos.length === 0 && (
        <p>Esta orden todavía no tiene diagnósticos.</p>
      )}

      {diagnosticos.length > 0 && (
        <table>
          <thead>
            <tr>
              <th scope="col">ID</th>
              <th scope="col">Fecha</th>
              <th scope="col">Descripción</th>
              <th scope="col">Acciones</th>
            </tr>
          </thead>

          <tbody>
            {diagnosticos.map((diagnostico) => (
              <tr key={diagnostico.id_diagnostico}>
                <td>{diagnostico.id_diagnostico}</td>
                <td>{diagnostico.fecha}</td>
                <td>{diagnostico.descripcion}</td>
                <td>
                  <button
                    type="button"
                    disabled={bloqueado}
                    onClick={() => editar(diagnostico)}
                  >
                    Editar
                  </button>{' '}

                  <button
                    type="button"
                    disabled={bloqueado}
                    onClick={() => eliminar(diagnostico)}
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