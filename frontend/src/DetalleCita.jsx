import { useEffect, useState } from 'react'
import useEnfocarPanel from './useEnfocarPanel.js'
const fecha = (valor) => new Intl.DateTimeFormat('es-MX', {dateStyle:'medium',timeStyle:'short',timeZone:'America/Mexico_City'}).format(new Date(valor))
const acciones = {crear:'Cita registrada', editar:'Datos agendados actualizados', cancelar:'Cita cancelada', recibir:'Recepción registrada'}
export default function DetalleCita({ cita, solicitar, onCerrar, onAbrirOrden }) {
  const [datos,setDatos]=useState(null)
  const [error,setError]=useState('')
  const ref=useEnfocarPanel(cita.id_cita,Boolean(datos || error))
  useEffect(()=>{let activo=true;solicitar(`/api/citas/${cita.id_cita}/contexto/`).then(d=>{if(activo)setDatos(d)}).catch(e=>{if(activo)setError(e.message)});return()=>{activo=false}},[solicitar,cita.id_cita])
  function historial(titulo,lista) {return <section><h3>{titulo}</h3>
    <p>Última cita agendada: {lista[0]?.folio || 'Sin registro'}. Orden por fecha y horario agendados.</p>
    <table className="tabla-listado"><thead><tr><th>Folio / fecha</th><th>Motivo agendado</th><th>Avance</th></tr></thead><tbody>{lista.map(c=><tr key={c.id_cita}><td>{c.folio} · {c.fecha} {c.horario}</td><td>{c.motivo}</td><td>{c.estado}</td></tr>)}</tbody></table></section>}
  return <section><header><h2 ref={ref} tabIndex={-1} className="destino-panel">Cita {cita.folio}</h2><button type="button" onClick={onCerrar}>Cerrar detalle</button></header>
    {error && <p role="alert">{error}</p>}{!datos && !error && <p>Cargando detalle e historial…</p>}
    {datos && <><p>{datos.cliente.nombre} {datos.cliente.apellidos} · {datos.cliente.telefono} · {datos.cliente.correo}</p>
      <p>{datos.vehiculo.placas} · {datos.vehiculo.marca} {datos.vehiculo.modelo} {datos.vehiculo.anio}</p>
      <p>Serie del motor: {datos.vehiculo.numero_serie_motor || 'Sin número proporcionado'}</p>
      <p>RFC del cliente: {datos.cliente.rfc || 'Sin RFC proporcionado'}. Validar formato no verifica inscripción ante el SAT.</p>
      <p>{datos.cita.fecha} {datos.cita.horario} · {datos.cita.estado}</p><p>Motivo agendado: {datos.cita.motivo}</p>
      {datos.recepcion_actual && <p>Motivo documentado al recibir ({datos.recepcion_actual.folio}): {datos.recepcion_actual.motivo}</p>}
      {datos.cita.aviso && <p>{datos.cita.aviso}</p>}
      {datos.cita.orden_id ? <p>Recepción #{datos.cita.recepcion_id} · <button type="button" onClick={()=>onAbrirOrden?.({id_orden:datos.cita.orden_id,seccion:'recepcion'})}>Abrir orden #{datos.cita.orden_id}</button></p> : <p>Sin recepción u orden vinculada.</p>}
      <p>Último motivo documentado al recibir este vehículo antes de esta recepción: {datos.recepcion_anterior ? `${datos.recepcion_anterior.folio} · ${fecha(datos.recepcion_anterior.fecha)} · ${datos.recepcion_anterior.motivo}` : 'Sin recepción anterior documentada.'}</p>
      <h3>Historial de acciones</h3>{datos.eventos.length===0 && <p>Registro histórico sin eventos atribuibles; no se inventan fechas ni usuarios.</p>}
      {datos.eventos.map((e,i)=><p key={i}>{acciones[e.tipo] || e.tipo} · {fecha(e.fecha)} · Usuario #{e.usuario} · {e.motivo}</p>)}
      {historial('Citas del vehículo',datos.historial_vehiculo)}{historial('Citas del cliente',datos.historial_cliente)}
    </>}
  </section>
}
