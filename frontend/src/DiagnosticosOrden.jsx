import { useEffect, useState } from 'react'

export default function DiagnosticosOrden({ orden, solicitar, permisos, onCerrar }) {
  const [diagnosticos, setDiagnosticos] = useState([])
  const [datos, setDatos] = useState({ descripcion: '', trabajo_recomendado: '' })
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    let activo = true
    solicitar(`/api/diagnosticos/?id_orden=${orden.id_orden}`)
      .then((lista) => { if (activo) setDiagnosticos(lista) })
      .catch((err) => { if (activo) setError(err.message) })
      .finally(() => { if (activo) setCargando(false) })
    return () => { activo = false }
  }, [solicitar, orden.id_orden, revision])

  function recargar() { setError(''); setCargando(true); setRevision((n) => n + 1) }
  async function guardar(e) {
    e.preventDefault()
    if (ocupado || cargando) return
    setOcupado(true); setError(''); setMensaje('')
    try {
      const session = await solicitar('/api/auth/sesion/')
      await solicitar('/api/diagnosticos/', { method: 'POST', headers: {
        'Content-Type': 'application/json', 'X-CSRFToken': session.csrfToken,
      }, body: JSON.stringify({ id_orden: orden.id_orden, ...datos }) })
      setDatos({ descripcion: '', trabajo_recomendado: '' })
      setMensaje('Diagnóstico registrado. Fecha y usuario asignados por el servidor.'); recargar()
    } catch (err) { setError(err.message) } finally { setOcupado(false) }
  }
  return <section aria-label={`Diagnóstico de la orden ${orden.id_orden}`}>
    <header><h3>Diagnóstico</h3><button type="button" onClick={onCerrar}>Volver al resumen</button></header>
    <p>Se conservan los registros anteriores. Para ampliar o corregir hallazgos, agrega una nueva entrada.</p>
    {error && <p role="alert">{error}</p>}{mensaje && <p role="status">{mensaje}</p>}
    <button type="button" disabled={ocupado || cargando} onClick={recargar}>Actualizar diagnósticos</button>
    {cargando && <p>Cargando diagnósticos…</p>}
    {permisos.crear && <form onSubmit={guardar} className="diagnostico-formulario">
      <fieldset disabled={cargando || ocupado}>
        <legend>Nuevo diagnóstico</legend>
        <p><label htmlFor="diagnostico-hallazgos">Hallazgos</label>
          <textarea id="diagnostico-hallazgos" value={datos.descripcion} required maxLength={5000}
            onChange={(e) => setDatos({ ...datos, descripcion: e.target.value })} /></p>
        <p><label htmlFor="diagnostico-trabajo">Trabajo recomendado</label>
          <textarea id="diagnostico-trabajo" value={datos.trabajo_recomendado} maxLength={5000}
            onChange={(e) => setDatos({ ...datos, trabajo_recomendado: e.target.value })} /></p>
        <button type="submit">{ocupado ? 'Guardando…' : 'Registrar diagnóstico'}</button>
      </fieldset>
    </form>}
    {!cargando && !error && diagnosticos.length === 0 && <p>Esta orden todavía no tiene diagnósticos.</p>}
    {diagnosticos.map((d) => <article className="diagnostico-entrada" key={d.id_diagnostico}>
      <p><strong>Diagnóstico #{d.id_diagnostico}</strong> · {d.registrado_en
        ? new Date(d.registrado_en).toLocaleString('es-MX') : d.fecha}
        {' · '}{d.usuario ? `Usuario #${d.usuario}` : 'Autor no registrado en el dato anterior'}</p>
      <h4>Hallazgos</h4><p className="texto-con-saltos">{d.descripcion}</p>
      <h4>Trabajo recomendado</h4><p className="texto-con-saltos">{d.trabajo_recomendado || 'Sin trabajo recomendado registrado'}</p>
    </article>)}
  </section>
}
