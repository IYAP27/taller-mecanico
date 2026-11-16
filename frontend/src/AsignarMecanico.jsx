import { useEffect, useRef, useState } from 'react'

export default function AsignarMecanico({ orden, solicitar, permisos, onAsignado, destacado = false }) {
  const [mostrar, setMostrar] = useState(false)
  const [mecanicos, setMecanicos] = useState([])
  const [seleccion, setSeleccion] = useState('')
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [cargando, setCargando] = useState(false)
  const [ocupado, setOcupado] = useState(false)
  const [revision, setRevision] = useState(0)
  const enviando = useRef(false)
  const abierta = ['Pendiente', 'En proceso'].includes(orden.estado)
  useEffect(() => {
    if (!mostrar) return
    let active = true
    solicitar('/api/mecanicos/').then((data) => { if (active) setMecanicos(data) })
      .catch((err) => { if (active) setError(err.message) }).finally(() => { if (active) setCargando(false) })
    return () => { active = false }
  }, [mostrar, revision, solicitar])
  function abrir() { setError(''); setMensaje(''); setCargando(true); setMostrar(true); setRevision((n) => n + 1) }
  async function guardar(event) {
    event.preventDefault()
    if (enviando.current || cargando) return
    enviando.current = true; setOcupado(true); setError(''); setMensaje('')
    try {
      const session = await solicitar('/api/auth/sesion/')
      const updated = await solicitar(`/api/ordenestrabajo/${orden.id_orden}/asignar-mecanico/`, {
        method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': session.csrfToken },
        body: JSON.stringify({ id_mecanico: Number(seleccion) }),
      })
      onAsignado(updated)
      setMostrar(false); setSeleccion(''); setMensaje('Mecánico asignado. Ya puedes registrar trabajos o terminar la reparación.')
    } catch (err) { setError(err.message) } finally { enviando.current = false; setOcupado(false) }
  }
  if (!abierta) return !orden.id_mecanico && <p>Orden cerrada o entregada: se conserva el mecánico sin registrar del historial; no se asigna retroactivamente.</p>
  return <section aria-label="Asignación de mecánico">
    {!orden.id_mecanico && <p className="presupuesto-aviso">Asigna un mecánico antes de registrar servicios realizados, piezas utilizadas o terminar la reparación. Puedes recibir y cancelar sin reparación con el mecánico pendiente.</p>}
    {permisos.crear ? <button type="button" className={destacado ? 'boton-primario' : undefined} disabled={ocupado} onClick={abrir}>{orden.id_mecanico ? 'Cambiar mecánico' : 'Asignar mecánico'}</button> :
      !orden.id_mecanico && <p>Para asignar mecánico se requieren los permisos de recepción.</p>}
    {error && <p role="alert">{error}</p>}{mensaje && <p role="status">{mensaje}</p>}
    {mostrar && <form onSubmit={guardar}><fieldset disabled={ocupado || cargando}>
      <legend>Asignar mecánico a esta orden</legend>
      <label>Mecánico<select required value={seleccion} onChange={(e) => setSeleccion(e.target.value)}><option value="">Selecciona un mecánico</option>
        {mecanicos.map((m) => <option key={m.id_mecanico} value={m.id_mecanico}>{m.nombre}{m.especialidad ? ` · ${m.especialidad}` : ''}</option>)}
      </select></label>
      <button type="submit" disabled={mecanicos.length === 0}>{ocupado ? 'Asignando…' : 'Guardar asignación'}</button>
      <button type="button" onClick={() => setMostrar(false)}>Cerrar asignación</button>
    </fieldset>
      {cargando && <p>Cargando mecánicos…</p>}
      {!cargando && !error && mecanicos.length === 0 && <p>No hay mecánicos disponibles en el catálogo. Registra uno desde Mecánicos y actualiza la lista.</p>}
      <button type="button" disabled={ocupado || cargando} onClick={() => { setError(''); setCargando(true); setRevision((n) => n + 1) }}>Actualizar mecánicos</button>
    </form>}
  </section>
}
