import { useEffect, useState } from 'react'

const ESTADOS = ['Programada', 'Atendida', 'Cancelada']

function datosIniciales() {
  const hoy = new Date()
  const fecha = [
    hoy.getFullYear(),
    String(hoy.getMonth() + 1).padStart(2, '0'),
    String(hoy.getDate()).padStart(2, '0'),
  ].join('-')

  return {
    id_vehiculo: '',
    fecha,
    horario: '09:00',
    motivo: '',
    estado: 'Programada',
  }
}

export default function Citas({ solicitar }) {
  const [citas, setCitas] = useState([])
  const [vehiculos, setVehiculos] = useState([])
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
      solicitar('/api/citas/'),
      solicitar('/api/vehiculos/'),
    ])
      .then(([listaCitas, listaVehiculos]) => {
        if (!activo) return
        setCitas(listaCitas)
        setVehiculos(listaVehiculos)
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

  function editar(cita) {
    setError('')
    setMensaje('')
    setIdEdicion(cita.id_cita)
    setDatos({
      id_vehiculo: String(cita.id_vehiculo),
      fecha: cita.fecha,
      horario: cita.horario,
      motivo: cita.motivo,
      estado: cita.estado,
    })
  }

  async function guardar(evento) {
    evento.preventDefault()
    if (ocupado || cargando) return

    setError('')
    setMensaje('')

    if (!datos.motivo.trim()) {
      setError('Escribe el motivo de la cita.')
      return
    }

    setOcupado(true)

    try {
      const sesion = await solicitar('/api/auth/sesion/')
      const editando = idEdicion !== null

      await solicitar(
        editando ? `/api/citas/${idEdicion}/` : '/api/citas/',
        {
          method: editando ? 'PUT' : 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': sesion.csrfToken,
          },
          body: JSON.stringify({
            id_vehiculo: Number(datos.id_vehiculo),
            fecha: datos.fecha,
            horario: datos.horario,
            motivo: datos.motivo.trim(),
            estado: datos.estado,
          }),
        },
      )

      limpiar()
      setMensaje(editando ? 'Cita actualizada.' : 'Cita registrada.')
      recargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupado(false)
    }
  }

  async function eliminar(cita) {
    if (ocupado || cargando) return

    const confirmado = window.confirm(
      `¿Eliminar la cita #${cita.id_cita} del vehículo ${cita.vehiculo_placas}?`,
    )
    if (!confirmado) return

    setError('')
    setMensaje('')
    setOcupado(true)

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      await solicitar(`/api/citas/${cita.id_cita}/`, {
        method: 'DELETE',
        headers: {
          'X-CSRFToken': sesion.csrfToken,
        },
      })

      if (idEdicion === cita.id_cita) limpiar()
      setMensaje('Cita eliminada.')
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
      <h2>Citas del taller</h2>

      {error && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}
      {cargando && <p>Cargando citas…</p>}

      {!cargando && vehiculos.length === 0 && (
        <p>Primero registra un vehículo para programar una cita.</p>
      )}

      <form onSubmit={guardar}>
        <fieldset disabled={bloqueado || vehiculos.length === 0}>
          <legend>
            {idEdicion === null ? 'Nueva cita' : `Editar cita #${idEdicion}`}
          </legend>

          <p>
            <label htmlFor="cita-vehiculo">Vehículo</label>
            <select
              id="cita-vehiculo"
              name="id_vehiculo"
              value={datos.id_vehiculo}
              onChange={cambiar}
              required
            >
              <option value="">Selecciona un vehículo</option>

              {vehiculos.map((vehiculo) => (
                <option
                  key={vehiculo.id_vehiculo}
                  value={vehiculo.id_vehiculo}
                >
                  {vehiculo.placas} — {vehiculo.cliente_nombre}
                </option>
              ))}
            </select>
          </p>

          <p>
            <label htmlFor="cita-fecha">Fecha</label>
            <input
              id="cita-fecha"
              name="fecha"
              type="date"
              value={datos.fecha}
              onChange={cambiar}
              required
            />
          </p>

          <p>
            <label htmlFor="cita-horario">Horario</label>
            <input
              id="cita-horario"
              name="horario"
              type="time"
              step="60"
              value={datos.horario}
              onChange={cambiar}
              required
            />
          </p>

          <p>
            <label htmlFor="cita-motivo">Motivo</label>
            <input
              id="cita-motivo"
              name="motivo"
              maxLength={200}
              value={datos.motivo}
              onChange={cambiar}
              required
            />
          </p>

          <p>
            <label htmlFor="cita-estado">Estado</label>
            <select
              id="cita-estado"
              name="estado"
              value={datos.estado}
              onChange={cambiar}
              required
            >
              {ESTADOS.map((estado) => (
                <option key={estado} value={estado}>
                  {estado}
                </option>
              ))}
            </select>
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

      {!cargando && citas.length === 0 && (
        <p>No hay citas registradas.</p>
      )}

      {citas.length > 0 && (
        <table>
          <thead>
            <tr>
              <th scope="col">ID</th>
              <th scope="col">Fecha</th>
              <th scope="col">Horario</th>
              <th scope="col">Placas</th>
              <th scope="col">Cliente</th>
              <th scope="col">Motivo</th>
              <th scope="col">Estado</th>
              <th scope="col">Acciones</th>
            </tr>
          </thead>

          <tbody>
            {citas.map((cita) => (
              <tr key={cita.id_cita}>
                <td>{cita.id_cita}</td>
                <td>{cita.fecha}</td>
                <td>{cita.horario}</td>
                <td>{cita.vehiculo_placas}</td>
                <td>{cita.cliente_nombre}</td>
                <td>{cita.motivo}</td>
                <td>{cita.estado}</td>
                <td>
                  <button
                    type="button"
                    disabled={bloqueado}
                    onClick={() => editar(cita)}
                  >
                    Editar
                  </button>{' '}

                  <button
                    type="button"
                    disabled={bloqueado}
                    onClick={() => eliminar(cita)}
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