import { useEffect, useState } from 'react'
import DiagnosticosOrden from './DiagnosticosOrden'
import RecepcionOrden from './RecepcionOrden'
import UbicacionOrden from './UbicacionOrden'
import PagosOrden from './PagosOrden'
import ResumenOrden from './ResumenOrden'
import RefaccionesOrden from './RefaccionesOrden'
import ServiciosOrden from './ServiciosOrden'
import PresupuestoOrden from './PresupuestoOrden'
import EjecucionOrden from './EjecucionOrden'
import AsignarMecanico from './AsignarMecanico'
import useEnfocarPanel from './useEnfocarPanel.js'

const SECCIONES = [
  ['resumen', 'Resumen'], ['recepcion', 'Recepción'], ['ubicacion', 'Ubicación'],
  ['diagnosticos', 'Diagnóstico'], ['presupuesto', 'Presupuesto'], ['ejecucion', 'Ejecución'],
  ['servicios', 'Servicios ejecutados'], ['refacciones', 'Refacciones asignadas'], ['pagos', 'Cobros'],
]

export default function DetalleOrden({ orden, apertura = 0, inicial = 'resumen', solicitar, permisos, onCerrar, onActualizar, permisosCobros }) {
  const [dato, setDato] = useState(null)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const [seccion, setSeccion] = useState(inicial)
  const [sinGuardar, setSinGuardar] = useState(false)
  const encabezado = useEnfocarPanel(`${orden.id_orden}-${apertura}`, Boolean(dato || error))
  useEffect(() => {
    let activo = true
    solicitar(`/api/ordenestrabajo/${orden.id_orden}/`)
      .then((data) => { if (activo) setDato(data) })
      .catch((err) => { if (activo) setError(err.message) })
    return () => { activo = false }
  }, [solicitar, orden.id_orden, revision])
  function confirmarSalida() {
    return !sinGuardar || window.confirm('Hay cambios de presupuesto sin guardar. ¿Descartarlos y salir de esta sección?')
  }
  function irA(key) {
    if (key !== seccion && confirmarSalida()) setSeccion(key)
  }
  function cerrar() { if (confirmarSalida()) onCerrar() }
  const props = { orden: dato, solicitar, permisos, permisosCobros, revisionOrden: revision, onCerrar: () => irA('resumen') }
  const protegida = ['recepcion', 'ubicacion', 'diagnosticos', 'presupuesto', 'ejecucion'].includes(seccion)
  return <section className="orden-detalle" aria-label={`Detalle de orden ${orden.id_orden}`}>
    <header><h2 ref={encabezado} tabIndex={-1} className="destino-panel">Orden #{orden.id_orden}</h2><button type="button" onClick={cerrar}>Cerrar detalle</button></header>
    {error && <p role="alert">{error}</p>}
    <button type="button" onClick={() => { setError(''); setRevision((n) => n + 1) }}>Actualizar datos de la orden</button>
    {!dato && !error && <p>Cargando orden…</p>}
    {dato && <>
      {dato.cita_folio && <p>Cita vinculada: <strong>{dato.cita_folio}</strong></p>}
      <p><strong>{dato.vehiculo_placas}</strong> · {dato.cliente_nombre} · Mecánico: {dato.mecanico_nombre || 'Sin asignar'}</p>
      <AsignarMecanico destacado={seccion === 'resumen' && !dato.id_mecanico} orden={dato} solicitar={solicitar} permisos={permisos} onAsignado={(updated) => {
        setDato(updated); setRevision((n) => n + 1); onActualizar?.()
      }} />
      <p>Estado de reparación: <strong>{dato.estado}</strong> · Motivo: {dato.motivo}</p>
      <nav className="orden-secciones" aria-label="Secciones de la orden">
        {SECCIONES.map(([key, label]) => <button key={key} type="button" aria-pressed={seccion === key}
          onClick={() => irA(key)}>{label}</button>)}
      </nav>
      {protegida && !permisos.consultar ? <p>Tu cuenta necesita permiso de consulta de recepción para esta sección.</p> : <>
        {seccion === 'resumen' && <ResumenOrden {...props} onCerrar={cerrar} onIrA={irA} onCambioOrden={() => { setRevision((n) => n + 1); onActualizar?.() }} />}
        {seccion === 'recepcion' && <RecepcionOrden {...props} mostrarUbicacion={false} />}
        {seccion === 'ubicacion' && <UbicacionOrden {...props} />}
        {seccion === 'diagnosticos' && <DiagnosticosOrden {...props} />}
        {seccion === 'presupuesto' && <PresupuestoOrden {...props} onCambios={setSinGuardar} />}
        {seccion === 'ejecucion' && <EjecucionOrden {...props} />}
        {seccion === 'servicios' && <ServiciosOrden {...props} />}
        {seccion === 'refacciones' && <RefaccionesOrden {...props} />}
        {seccion === 'pagos' && <PagosOrden {...props} />}
      </>}
    </>}
  </section>
}
