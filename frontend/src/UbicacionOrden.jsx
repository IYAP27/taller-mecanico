import { useEffect, useState } from 'react'

const TIPOS = { ingreso: 'Ingreso', traslado: 'Traslado', sin_asignar: 'Sin área asignada', salida: 'Salida física' }

export default function UbicacionOrden({ orden, solicitar, permisos, onCerrar }) {
  const [carga, setCarga] = useState({ estado: 'cargando', dato: null, error: '' })
  const [areas, setAreas] = useState([])
  const [revision, setRevision] = useState(0)
  const [datos, setDatos] = useState({ accion: 'mover', id_area: '', observacion: '' })
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const puedeMover = Boolean(permisos?.crear)

  useEffect(() => {
    let activo = true
    Promise.all([
      solicitar(`/api/ordenestrabajo/${orden.id_orden}/ubicacion/`),
      puedeMover ? solicitar('/api/areas/?activas=1') : Promise.resolve([]),
    ]).then(([dato, lista]) => {
      if (!activo) return
      setAreas(lista)
      setCarga({ estado: 'correcta', dato, error: '' })
    }).catch((err) => { if (activo) setCarga({ estado: 'error', dato: null, error: err.message }) })
    return () => { activo = false }
  }, [orden.id_orden, solicitar, revision, puedeMover])

  function recargar() {
    setCarga({ estado: 'cargando', dato: null, error: '' })
    setRevision((actual) => actual + 1)
  }

  async function registrar(evento) {
    evento.preventDefault()
    if (ocupado) return
    if (datos.accion === 'salida' && !window.confirm('¿Confirmas la salida física del vehículo? El estado de reparación no cambiará.')) return
    setOcupado(true); setError(''); setMensaje('')
    try {
      const session = await solicitar('/api/auth/sesion/')
      await solicitar(`/api/ordenestrabajo/${orden.id_orden}/mover/`, {
        method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': session.csrfToken },
        body: JSON.stringify({ accion: datos.accion, id_area: datos.accion === 'mover' ? Number(datos.id_area) : null, observacion: datos.observacion.trim() }),
      })
      setMensaje(datos.accion === 'salida' ? 'Salida física registrada. El estado de reparación se conserva.' : 'Movimiento registrado.')
      setDatos({ accion: 'mover', id_area: '', observacion: '' })
      recargar()
    } catch (err) { setError(err.message) }
    finally { setOcupado(false) }
  }

  const dato = carga.dato
  return (
    <section aria-labelledby={`ubicacion-orden-${orden.id_orden}`}>
      <h2 id={`ubicacion-orden-${orden.id_orden}`}>Orden #{orden.id_orden} · ubicación e historial</h2>
      {onCerrar && <button type="button" onClick={onCerrar} disabled={ocupado}>Cerrar ubicación</button>}
      {error && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}
      {carga.estado === 'cargando' && <p>Cargando ubicación…</p>}
      {carga.estado === 'error' && <><p role="alert">{carga.error}</p><button type="button" onClick={recargar}>Reintentar</button></>}
      {dato && <>
        <dl className="recepcion-datos">
          <div><dt>Vehículo</dt><dd>{dato.orden.placas}</dd></div>
          <div><dt>Cliente</dt><dd>{dato.orden.cliente_nombre}</dd></div>
          <div><dt>Mecánico</dt><dd>{dato.orden.mecanico_nombre || 'Sin asignar'}</dd></div>
          <div><dt>Estado de reparación</dt><dd>{dato.orden.estado}</dd></div>
          <div><dt>Ubicación física</dt><dd>{dato.area_actual?.nombre || (dato.situacion === 'fuera' ? 'Fuera del taller' : dato.situacion === 'en_taller' ? 'En taller, sin área asignada' : 'Sin ubicación registrada')}</dd></div>
        </dl>
        <p>Terminar o cancelar la reparación no registra la salida física. Los movimientos no cambian el estado de la orden.</p>
        {puedeMover && <form onSubmit={registrar}>
          <fieldset disabled={ocupado}>
            <legend>Registrar movimiento físico</legend>
            <p><label htmlFor={`mov-accion-${orden.id_orden}`}>Acción</label><select id={`mov-accion-${orden.id_orden}`} value={datos.accion} onChange={(e) => setDatos({ ...datos, accion: e.target.value, id_area: '' })}><option value="mover">Mover a un área</option><option value="sin_asignar">Registrar/dejar sin área asignada</option><option value="salida">Registrar salida física</option></select></p>
            {datos.accion === 'mover' && <p><label htmlFor={`mov-area-${orden.id_orden}`}>Área de destino</label><select id={`mov-area-${orden.id_orden}`} value={datos.id_area} onChange={(e) => setDatos({ ...datos, id_area: e.target.value })} required><option value="">Selecciona un área</option>{areas.map((area) => <option key={area.id_area} value={area.id_area} disabled={area.disponibles === 0 || area.id_area === dato.area_actual?.id_area}>{area.nombre} · {area.disponibles} disponibles de {area.capacidad}</option>)}</select>{areas.length === 0 && <span>No hay áreas activas configuradas. Puedes registrar la presencia sin asignar área.</span>}</p>}
            <p><label htmlFor={`mov-obs-${orden.id_orden}`}>Observación (opcional)</label><textarea id={`mov-obs-${orden.id_orden}`} value={datos.observacion} maxLength={1000} rows={2} onChange={(e) => setDatos({ ...datos, observacion: e.target.value })} /></p>
            <button type="submit">{ocupado ? 'Registrando…' : datos.accion === 'salida' ? 'Registrar salida física' : 'Registrar movimiento'}</button>
          </fieldset>
        </form>}
        <h3>Historial de movimientos</h3>
        {dato.historial.length === 0 ? <p>No hay movimientos registrados para esta orden.</p> : <table>
          <thead><tr><th>Fecha y hora</th><th>Movimiento</th><th>Origen</th><th>Destino</th><th>Usuario</th><th>Observación</th></tr></thead>
          <tbody>{dato.historial.map((mov) => <tr key={mov.id_movimiento}>
            <td>{new Intl.DateTimeFormat('es-MX', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/Mexico_City' }).format(new Date(mov.fecha))}</td>
            <td>{TIPOS[mov.tipo]}</td><td>{mov.origen_nombre || 'Sin área'}</td><td>{mov.destino_nombre || (mov.tipo === 'salida' ? 'Fuera del taller' : 'Sin área')}</td><td>{mov.usuario_nombre}</td><td>{mov.observacion || 'Sin observación'}</td>
          </tr>)}</tbody>
        </table>}
        <p><button type="button" disabled={ocupado} onClick={recargar}>Actualizar ubicación e historial</button></p>
      </>}
    </section>
  )
}
