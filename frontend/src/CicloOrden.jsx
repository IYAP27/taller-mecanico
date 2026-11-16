import { useEffect, useRef, useState } from 'react'
import { leerCiclo, guardarCiclo, borrarCiclo, rechazoDefinitivo } from './cicloOperacion'
const nombres = { terminar: 'Terminar reparación', cancelar: 'Cancelar orden', entregar: 'Registrar entrega' }
const vacio = { observacion: '', motivo: '', recibe_nombre: '', confirmar_pendientes: false }
const fecha = (value) => new Date(value).toLocaleString('es-MX')

export default function CicloOrden({ datos, solicitar, onActualizado, accionPrincipal }) {
  const [tipo, setTipo] = useState(null)
  const [form, setForm] = useState(vacio)
  const [partidas, setPartidas] = useState({})
  const [pendiente, setPendiente] = useState(null)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [bloqueoLocal, setBloqueoLocal] = useState(false)
  const enviando = useRef(false)
  const orderId = datos.id_orden
  const userId = datos.usuario_actual
  useEffect(() => {
    let active = true
    Promise.resolve().then(() => {
      if (active) setPendiente(leerCiclo(window.localStorage, orderId, userId))
    }).catch((err) => { if (active) { setError(err.message); setBloqueoLocal(true) } })
    return () => { active = false }
  }, [orderId, userId])
  useEffect(() => {
    if (!pendiente) return
    const warn = (e) => { e.preventDefault(); e.returnValue = '' }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [pendiente])
  async function enviar(payload) {
    if (enviando.current) return
    enviando.current = true; setOcupado(true); setError(''); setMensaje('')
    let iniciado = false
    try {
      guardarCiclo(window.localStorage, orderId, userId, payload)
      setPendiente(payload)
      const session = await solicitar('/api/auth/sesion/')
      if (session.id_usuario !== userId) throw new Error('La sesión cambió. Vuelve a la cuenta que preparó esta operación.')
      iniciado = true
      const result = await solicitar('/api/ciclo-ordenes/', { method: 'POST', headers: {
        'Content-Type': 'application/json', 'X-CSRFToken': session.csrfToken,
      }, body: JSON.stringify(payload) })
      borrarCiclo(window.localStorage, orderId, userId)
      setPendiente(null); setTipo(null); setForm(vacio); setPartidas({})
      setMensaje(result.repetida ? 'Se recuperó la operación ya registrada, sin repetir sus efectos.' :
        payload.tipo === 'entregar' ? 'Entrega registrada. Se conservó o registró la salida física correspondiente.' :
          payload.tipo === 'terminar' ? 'Reparación terminada. La ubicación se conserva; revisa el siguiente paso.' : 'Orden cancelada. No se repusieron existencias automáticamente.')
      try { await onActualizado() } catch (err) { setError(`Operación confirmada; falló la actualización: ${err.message}`) }
    } catch (err) {
      if (iniciado && rechazoDefinitivo(err)) {
        borrarCiclo(window.localStorage, orderId, userId); setPendiente(null)
        setError(`Solicitud rechazada: ${err.message}. Actualiza el resumen antes de preparar otra.`)
      } else setError(`${err.message} Conservamos el cuerpo y la clave para reintentar la misma operación.`)
    } finally { enviando.current = false; setOcupado(false) }
  }
  function guardar(event) {
    event.preventDefault()
    if (enviando.current || pendiente || bloqueoLocal || !tipo) return
    const pending = datos.pendientes_autorizados
    if (tipo === 'terminar' && pending.some((p) => !partidas[p.id_partida]?.confirmada || !partidas[p.id_partida]?.motivo?.trim())) {
      setError('Confirma cada partida pendiente y explica por qué se deja sin ejecutar.'); return
    }
    const payload = { id_orden: orderId, tipo, clave_operacion: window.crypto.randomUUID(), observacion: form.observacion }
    if (tipo === 'cancelar') payload.motivo = form.motivo
    if (tipo === 'entregar') payload.recibe_nombre = form.recibe_nombre
    if (tipo === 'terminar') Object.assign(payload, { confirmar_pendientes: form.confirmar_pendientes,
      pendientes_sin_ejecutar: pending.map((p) => ({ id_partida: p.id_partida, cantidad: p.cantidad, motivo: partidas[p.id_partida].motivo })) })
    const effect = tipo === 'terminar' ? 'Terminará la reparación, conservará su ubicación y permitirá cobrar después. Las partidas pendientes confirmadas quedarán sin ejecutar y sin nuevos cargos.' :
      tipo === 'cancelar' ? 'Cancelará la orden solo si cargos netos y cobrado neto son cero. No repone stock, devuelve dinero ni registra salida física.' :
        datos.ubicacion.situacion === 'en_taller' ? 'Registrará la entrega y la salida física juntas, liberando el lugar. No cambia el estado de reparación.' :
          datos.ubicacion.situacion === 'fuera' ? 'Registrará la entrega conservando la salida física anterior, sin duplicarla.' : 'Registrará la entrega histórica sin inventar un ingreso o una salida física previa.'
    if (window.confirm(`${effect}\n\nEl servidor revalidará estado, saldos y pendientes. ¿Confirmar?`)) enviar(payload)
  }
  const entrega = datos.historial.find((evento) => evento.tipo === 'entregar')
  const entregada = Boolean(entrega) || datos.entregada
  const disabled = ocupado || Boolean(pendiente) || bloqueoLocal
  const cambiar = (e) => setForm((v) => ({ ...v, [e.target.name]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }))
  return <section aria-label="Cierre, cancelación y entrega">
    <h4>Reparación y entrega</h4>
    <p>Estado de reparación: <strong>{datos.estado_orden}</strong>.{!entregada && ' Entrega: sin registrar.'}</p>
    {entregada && <p role="status" className="presupuesto-aviso"><strong>Entrega registrada</strong>
      {' · '}{entrega?.fecha ? fecha(entrega.fecha) : 'Fecha no registrada'}
      {' · Recibió: '}{entrega?.recibe_nombre || 'Nombre no registrado'}
    </p>}
    {datos.avisos.map((warning) => <p key={warning} className="presupuesto-aviso">{warning}</p>)}
    <p>Ubicación: {datos.ubicacion.situacion === 'en_taller' ? `Dentro del taller · ${datos.ubicacion.area || 'Sin área asignada'}` :
      datos.ubicacion.situacion === 'fuera' ? 'Salida física ya registrada' : datos.ubicacion.situacion === 'otra_orden' ? 'Vehículo presente en otra orden' : 'Sin presencia física verificable en esta orden'}.</p>
    {!entregada && <p className="presupuesto-aviso"><strong>Siguiente paso:</strong> {datos.siguiente_paso}</p>}
    {error && <p role="alert">{error}</p>}{mensaje && !entregada && <p role="status">{mensaje}</p>}
    {pendiente && <article className="presupuesto-aviso"><p>Operación pendiente: {nombres[pendiente.tipo]}. Clave: {pendiente.clave_operacion}. Conserva la solicitud hasta resolverla.</p>
      <button type="button" disabled={ocupado || bloqueoLocal} onClick={() => enviar(pendiente)}>Reintentar la misma operación</button></article>}
    {!entregada && <div className="ciclo-acciones">{Object.entries(nombres).map(([key, label]) => <article key={key}>
      <button type="button" className={accionPrincipal === key ? 'boton-primario' : undefined} disabled={disabled || !datos.acciones[key].disponible} onClick={() => { setTipo(key); setForm(vacio); setPartidas({}); setError(''); setMensaje('') }}>{label}</button>
      {datos.acciones[key].motivos.map((reason) => <p key={reason}>{reason}</p>)}
    </article>)}</div>}
    {!entregada && tipo && datos.acciones[tipo].disponible && <form onSubmit={guardar}><fieldset className="cobro-form" disabled={disabled}><legend>{nombres[tipo]}</legend>
      {tipo === 'terminar' && <><p>Terminar reparación conserva la ubicación y puede dejar saldo para cobrar después. No registra entrega.</p>
        {datos.pendientes_autorizados.map((p) => <article className="ciclo-pendiente" key={p.id_partida}>
          <label><input type="checkbox" required checked={Boolean(partidas[p.id_partida]?.confirmada)} onChange={(e) => setPartidas((v) => ({ ...v, [p.id_partida]: { ...v[p.id_partida], confirmada: e.target.checked } }))} />
            Dejar sin ejecutar: versión {p.version}{p.vigente ? '' : ' sustituida, sin transferencia de pendientes'} · {p.descripcion} · cantidad {p.cantidad}</label>
          <label>Motivo obligatorio<textarea required maxLength={1000} value={partidas[p.id_partida]?.motivo || ''} onChange={(e) => setPartidas((v) => ({ ...v, [p.id_partida]: { ...v[p.id_partida], motivo: e.target.value } }))} /></label>
        </article>)}
        {datos.pendientes_autorizados.length > 0 && <label><input type="checkbox" name="confirmar_pendientes" required checked={form.confirmar_pendientes} onChange={cambiar} />Confirmo todas las partidas y cantidades que se dejan sin ejecutar. No generan cargos ni se reabren automáticamente.</label>}</>}
      {tipo === 'cancelar' && <><p>Cancelar conserva el historial y la ubicación. No repone piezas ni devuelve dinero; primero deben resolverse sus efectos en Ejecución y Cobros.</p>
        <label>Motivo obligatorio<textarea name="motivo" required maxLength={1000} value={form.motivo} onChange={cambiar} /></label></>}
      {tipo === 'entregar' && <><p>Exige saldo pendiente y saldo a favor en cero. Si el vehículo sigue dentro, la salida y la entrega se guardan juntas.</p>
        <label>Nombre de quien recibe<input name="recibe_nombre" required maxLength={150} value={form.recibe_nombre} onChange={cambiar} /></label></>}
      <label>Observación opcional<textarea name="observacion" maxLength={1000} value={form.observacion} onChange={cambiar} /></label>
      <button type="submit">{ocupado ? 'Registrando…' : nombres[tipo]}</button>
    </fieldset></form>}
    <h4>Historial de cierre y entrega</h4>
    {datos.historial.length === 0 && <p>Sin operaciones registradas en esta etapa. Las órdenes anteriores conservan su estado sin atribuir usuario, fecha de cierre o entrega inexistentes.</p>}
    {datos.historial.map((e) => <article key={e.clave_operacion} className="presupuesto-aviso"><strong>{nombres[e.tipo]} · {fecha(e.fecha)} · Usuario #{e.usuario}</strong>
      <p>{e.estado_anterior} → {e.estado_resultante}</p>
      {e.motivo && <p>Motivo: {e.motivo}</p>}{e.observacion && <p>Observación: {e.observacion}</p>}
      {e.tipo === 'entregar' && <p>Recibe: {e.recibe_nombre}. {e.contexto.salida_generada ? `Salida registrada #${e.id_salida}.` : e.id_salida ? `Salida previa conservada #${e.id_salida}.` : 'Sin salida física previa atribuida; orden histórica sin registro físico.'}</p>}
      {e.contexto.pendientes_sin_ejecutar.map((p) => <p key={p.id_partida}>Partida #{p.id_partida} sin ejecutar: {p.cantidad} · {p.motivo}</p>)}
    </article>)}
  </section>
}
