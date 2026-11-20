import useEnfocarPanel from './useEnfocarPanel.js'
import RecibirVehiculo from './RecibirVehiculo'
import DetalleCita from './DetalleCita'
import FormularioRegistro from './FormularioRegistro'
import usePanelRegistro from './usePanelRegistro.js'
import ControlesListado from './ControlesListado'
import useListado from './useListado.js'
import { useEffect, useState } from 'react'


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
  }
}

export default function Citas({ solicitar, sesion, onAbrirOrden }) {
  const panel = usePanelRegistro()
  const { referenciarDisparador } = panel
  const [recibir, setRecibir] = useState(null)
  const [detalle, setDetalle] = useState(null)
  const [cancelar, setCancelar] = useState(null)
  const [motivoCancelacion, setMotivoCancelacion] = useState('')
  const encabezadoCancelacion = useEnfocarPanel(cancelar?.id_cita, Boolean(cancelar))
  const [citas, setCitas] = useState([])
  const [vehiculos, setVehiculos] = useState([])
  const [datos, setDatos] = useState(datosIniciales)
  const [idEdicion, setIdEdicion] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)

  const listado = useListado(citas, 'citas')
  const [errorListado, setErrorListado] = useState('')

  useEffect(() => {
    let activo = true

    Promise.all([
      solicitar('/api/citas/'),
      solicitar('/api/vehiculos/'),
    ])
      .then(([listaCitas, listaVehiculos]) => {
        if (activo) setErrorListado('')
        if (!activo) return
        setCitas(listaCitas)
        setVehiculos(listaVehiculos)
      })
      .catch((err) => {
        if (activo) setErrorListado(err.message)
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
    panel.cerrar()
    setDatos(datosIniciales())
    setIdEdicion(null)
  }

  function recargar() {
    setErrorListado('')
    setCargando(true)
    setRevision((actual) => actual + 1)
  }

  function editar(cita) {
    panel.abrir()
    setError('')
    setMensaje('')
    setIdEdicion(cita.id_cita)
    setDatos({
      id_vehiculo: String(cita.id_vehiculo),
      fecha: cita.fecha,
      horario: cita.horario,
      motivo: cita.motivo,
    })
  }

  function nueva() { limpiar(); setError(''); setMensaje(''); panel.abrir() }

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

  async function confirmarCancelacion(e) {
    e.preventDefault()
    if (ocupado) return
    setOcupado(true); setError('')
    try {
      const actual = await solicitar('/api/auth/sesion/')
      await solicitar(`/api/citas/${cancelar.id_cita}/cancelar/`, { method: 'POST', headers: {'Content-Type':'application/json','X-CSRFToken':actual.csrfToken}, body: JSON.stringify({motivo:motivoCancelacion}) })
      setCancelar(null); setMotivoCancelacion(''); recargar()
    } catch (err) { setError(err.message) } finally { setOcupado(false) }
  }

  const bloqueado = ocupado || cargando

  return (
    <section>
      {error && !panel.abierto && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}
      {detalle && <DetalleCita key={`${detalle.id_cita}-${detalle.apertura}`} cita={detalle} solicitar={solicitar} onCerrar={() => setDetalle(null)} onAbrirOrden={onAbrirOrden} />}
      {recibir && <RecibirVehiculo key={recibir.id_cita} cita={recibir} vehiculos={vehiculos} solicitar={solicitar} onCerrar={() => setRecibir(null)}
        onGuardada={(r) => { setRecibir(null); recargar(); onAbrirOrden?.({id_orden:r.id_orden,seccion:'recepcion'}) }} />}
      {cancelar && <form onSubmit={confirmarCancelacion}><fieldset disabled={ocupado}><legend ref={encabezadoCancelacion} tabIndex={-1} className="destino-panel">Cancelar cita {cancelar.folio}</legend>
        <label>Motivo obligatorio<textarea value={motivoCancelacion} onChange={(e) => setMotivoCancelacion(e.target.value)} required maxLength={1000} /></label>
        <p>No cancela ninguna orden ni devuelve existencias o dinero.</p>
        <button type="submit">Confirmar cancelación de cita</button><button type="button" onClick={() => setCancelar(null)}>Volver sin cancelar</button>
      </fieldset></form>}
      {cargando && <p>Cargando citas…</p>}

      {!cargando && !errorListado && vehiculos.length === 0 && (
        <p>Primero registra un vehículo para programar una cita.</p>
      )}

      <div className="acciones-formulario"><button type="button" ref={referenciarDisparador} aria-expanded={panel.abierto} aria-controls={panel.id} disabled={bloqueado} onClick={nueva}>Nueva cita</button></div>
      <FormularioRegistro panel={panel} titulo={idEdicion === null ? 'Nueva cita' : `Editar cita #${idEdicion}`}>
      {error && <p role="alert">{error}</p>}
      <form onSubmit={guardar}>
        <fieldset disabled={bloqueado || vehiculos.length === 0}>
          <legend className="solo-lectores">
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

          <button type="submit">
            {ocupado
              ? 'Procesando…'
              : idEdicion === null
                ? 'Registrar'
                : 'Guardar cambios'}
          </button>

          {(
            <button
              type="button"
              onClick={() => {
                limpiar()
                setError('')
                setMensaje('')
              }}
            >
              {idEdicion === null ? 'Cancelar' : 'Cancelar edición'}
            </button>
          )}
        </fieldset>
      </form>
      </FormularioRegistro>

      <ControlesListado listado={listado} cargando={cargando} ocupado={ocupado} error={errorListado} onActualizar={recargar} />

      {!cargando && !errorListado && citas.length === 0 && (
        <p>No hay citas registradas.</p>
      )}

      {!cargando && !errorListado && citas.length > 0 && (
        <table className="tabla-listado">
          <thead>
            <tr>
              <th scope="col">Folio</th>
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
            {listado.registros.map((cita) => (
              <tr key={cita.id_cita}>
                <td>{cita.folio}</td>
                <td>{cita.fecha}</td>
                <td>{cita.horario}</td>
                <td>{cita.vehiculo_placas}</td>
                <td>{cita.cliente_nombre}</td>
                <td>{cita.motivo}</td>
                <td>{cita.estado}{cita.aviso && <p>{cita.aviso}</p>}{cita.orden_id && <button type="button" onClick={() => onAbrirOrden?.({id_orden:cita.orden_id,seccion:'resumen'})}>Orden #{cita.orden_id}</button>}</td>
                <td>
                  {sesion?.permisos_recepcion?.consultar && <button type="button" onClick={() => setDetalle({ ...cita, apertura: Date.now() })}>Detalles e historial</button>}
                  {cita.recibible && <>
                    <button type="button" disabled={bloqueado} onClick={() => editar(cita)}>Editar</button>
                    <button type="button" disabled={bloqueado || !sesion?.permisos_recepcion?.crear} onClick={() => { panel.cerrar(); setRecibir(cita) }}>Recibir vehículo</button>
                    <button type="button" disabled={bloqueado} onClick={() => { setCancelar(cita); setMotivoCancelacion('') }}>Cancelar cita</button>
                  </>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}
