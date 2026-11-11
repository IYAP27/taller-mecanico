import { useEffect, useRef, useState } from 'react'
import { leerCobro, guardarCobro, borrarCobro, rutasCobro, rechazoDefinitivo, importeAplicaciones } from './cobroOperacion'

const METODOS = ['Efectivo', 'Tarjeta', 'Transferencia']
const TITULOS = { cobro: 'Registrar pago recibido', anulacion: 'Anular registro de pago', reembolso: 'Registrar dinero devuelto' }
const moneda = new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' })
const vacio = { monto: '', metodo: 'Efectivo', referencia: '', observacion: '', motivo: '' }
const fecha = (value) => value ? new Date(value).toLocaleString('es-MX') : 'Sin registro histórico'

export default function PagosOrden({ orden, solicitar, onCerrar }) {
  const [datos, setDatos] = useState(null)
  const [form, setForm] = useState(vacio)
  const [tipo, setTipo] = useState('cobro')
  const [pagoSeleccionado, setPagoSeleccionado] = useState(null)
  const [aplicaciones, setAplicaciones] = useState({})
  const [pendiente, setPendiente] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)
  const enviando = useRef(false)
  useEffect(() => {
    let active = true
    solicitar(`/api/cobros/?id_orden=${orden.id_orden}`).then((data) => {
      if (!active) return
      setDatos(data)
      setPendiente(leerCobro(window.localStorage, orden.id_orden, data.usuario_actual))
    }).catch((err) => { if (active) setError(err.message) }).finally(() => { if (active) setCargando(false) })
    return () => { active = false }
  }, [orden.id_orden, solicitar, revision])
  useEffect(() => {
    if (!pendiente) return
    const warn = (e) => { e.preventDefault(); e.returnValue = '' }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [pendiente])
  function actualizar() { setError(''); setCargando(true); setRevision((n) => n + 1) }
  function elegir(kind, payment = null) {
    if (pendiente || ocupado) return
    setTipo(kind); setPagoSeleccionado(payment); setForm(vacio); setAplicaciones({}); setError(''); setMensaje('')
  }
  async function enviar(op) {
    if (enviando.current || !datos) return
    enviando.current = true; setOcupado(true); setError(''); setMensaje('')
    let iniciado = false
    try {
      guardarCobro(window.localStorage, orden.id_orden, datos.usuario_actual, op)
      setPendiente(op)
      const sesion = await solicitar('/api/auth/sesion/')
      if (sesion.id_usuario !== datos.usuario_actual) throw new Error('La sesión cambió. Vuelve a la cuenta que inició la operación.')
      iniciado = true
      const result = await solicitar(rutasCobro[op.tipo], { method: 'POST', headers: {
        'Content-Type': 'application/json', 'X-CSRFToken': sesion.csrfToken,
      }, body: JSON.stringify(op.payload) })
      borrarCobro(window.localStorage, orden.id_orden, datos.usuario_actual)
      setPendiente(null); setForm(vacio); setPagoSeleccionado(null); setAplicaciones({}); setTipo('cobro')
      setMensaje(result.repetida ? 'Se recuperó la operación anterior sin duplicarla.' :
        op.tipo === 'anulacion' ? 'Registro anulado. No se registró una devolución de dinero.' :
          op.tipo === 'reembolso' ? 'Reembolso manual registrado. La aplicación no transfirió dinero.' : 'Pago recibido registrado.')
      try { setDatos(await solicitar(`/api/cobros/?id_orden=${orden.id_orden}`)) }
      catch (err) { setError(`Operación confirmada; no se pudo actualizar la vista: ${err.message}`) }
    } catch (err) {
      if (iniciado && rechazoDefinitivo(err)) {
        borrarCobro(window.localStorage, orden.id_orden, datos.usuario_actual); setPendiente(null)
        setError(`Solicitud rechazada: ${err.message}. Actualiza los saldos antes de preparar otra operación.`)
      } else setError(`${err.message} Conservamos la clave y el cuerpo de la operación para reintentar sin duplicar efectos.`)
    } finally { enviando.current = false; setOcupado(false) }
  }
  function guardar(event) {
    event.preventDefault()
    if (enviando.current || pendiente || cargando || !datos) return
    const payload = { id_orden: orden.id_orden, clave_operacion: window.crypto.randomUUID() }
    let effect
    try {
      if (tipo === 'cobro') {
        Object.assign(payload, { monto: form.monto, metodo: form.metodo, referencia: form.referencia, observacion: form.observacion })
        effect = `Registrar ${moneda.format(form.monto)} como dinero recibido. Reducirá el saldo pendiente. No es un anticipo sobre un presupuesto.`
      } else if (tipo === 'anulacion') {
        if (!pagoSeleccionado) throw new Error('Selecciona un pago del historial.')
        Object.assign(payload, { id_pago: pagoSeleccionado.id_pago, motivo: form.motivo })
        effect = `Anular por completo el registro #${pagoSeleccionado.id_pago} de ${moneda.format(pagoSeleccionado.monto)}. Se excluye del cobrado vigente y puede aumentar el saldo pendiente. Esto NO registra dinero devuelto.`
      } else {
        const allocations = Object.entries(aplicaciones).filter(([, amount]) => amount !== '').map(([id, amount]) => ({ id_pago: Number(id), monto: amount }))
        Object.assign(payload, { monto: importeAplicaciones(allocations), metodo: form.metodo, referencia: form.referencia, motivo: form.motivo, aplicaciones: allocations })
        effect = `Registrar ${moneda.format(payload.monto)} que ya devolviste realmente al cliente. Reducirá el cobrado neto y el saldo a favor. La aplicación no ejecuta transferencias ni cambia cargos o inventario.`
      }
      if (window.confirm(`${effect}\n\nEl servidor revalidará el saldo y los pagos vinculados. ¿Confirmar?`)) enviar({ tipo, payload })
    } catch (err) { setError(err.message) }
  }
  const disabled = ocupado || cargando || Boolean(pendiente)
  const perms = datos?.permisos || {}
  const allowed = tipo === 'cobro' ? perms.cobrar && datos?.estado_orden !== 'Cancelada' && Number(datos?.resumen.saldo_pendiente) > 0 : tipo === 'anulacion' ? perms.anular && pagoSeleccionado : perms.reembolsar && Number(datos?.resumen.saldo_a_favor) > 0
  const cambiar = (event) => setForm((value) => ({ ...value, [event.target.name]: event.target.value }))
  return <section aria-label={`Cobros de la orden ${orden.id_orden}`}>
    <header><h3>Cobros de la orden #{orden.id_orden}</h3><button type="button" disabled={ocupado} onClick={onCerrar}>Volver al resumen</button></header>
    <button type="button" disabled={ocupado || cargando} onClick={actualizar}>Actualizar cobros y saldos</button>
    {error && <p role="alert">{error}</p>}{mensaje && <p role="status">{mensaje}</p>}
    {cargando && <p>Cargando cobros…</p>}
    {datos && !cargando && <>
      <dl className="area-cifras">
        {[['Cargos netos', 'total_orden'], ['Cobrado neto', 'cobrado_neto'], ['Saldo pendiente', 'saldo_pendiente'], ['Saldo a favor', 'saldo_a_favor'],
          ['Pagos originales', 'pagos_recibidos'], ['Registros anulados', 'total_anulado'], ['Reembolsos registrados', 'total_reembolsado']].map(([label, key]) => <div key={key}><dt>{label}</dt><dd>{moneda.format(datos.resumen[key])}</dd></div>)}
      </dl>
      {Number(datos.resumen.saldo_a_favor) > 0 && <p className="presupuesto-aviso">Saldo a favor pendiente de resolver. Una reducción de cargo o devolución de piezas no registra un reembolso.</p>}
      {pendiente && <div className="presupuesto-aviso"><p>Operación financiera pendiente: {TITULOS[pendiente.tipo]}. Clave: <code>{pendiente.payload.clave_operacion}</code>. Conservamos la solicitud original.</p>
        <button type="button" disabled={ocupado} onClick={() => enviar(pendiente)}>Reintentar la misma operación</button></div>}
      <div className="orden-secciones">
        {perms.cobrar && datos.estado_orden !== 'Cancelada' && <button type="button" disabled={disabled || Number(datos.resumen.saldo_pendiente) <= 0} onClick={() => elegir('cobro')}>Nuevo pago</button>}
        {perms.reembolsar && <button type="button" disabled={disabled || Number(datos.resumen.saldo_a_favor) <= 0} onClick={() => elegir('reembolso')}>Registrar dinero devuelto</button>}
      </div>
      {Number(datos.resumen.saldo_pendiente) === 0 && <p>No hay saldo pendiente para nuevos cobros.</p>}
      {datos.estado_orden === 'Cancelada' && <p>No se admiten nuevos cobros. Los reembolsos pueden resolver el saldo a favor sin reabrir la orden.</p>}
      {allowed && <form onSubmit={guardar}><fieldset disabled={disabled} className="cobro-form"><legend>{TITULOS[tipo]}</legend>
        {tipo === 'cobro' && <><p>Registra dinero recibido, hasta el saldo pendiente. Fecha y usuario se registran en el servidor.</p>
          <label>Importe<input name="monto" type="number" min="0.01" max={datos.resumen.saldo_pendiente} step="0.01" required value={form.monto} onChange={cambiar} /></label>
          <label>Observación<textarea name="observacion" maxLength={1000} value={form.observacion} onChange={cambiar} /></label></>}
        {tipo !== 'anulacion' && <><label>Método<select name="metodo" value={form.metodo} onChange={cambiar}>{METODOS.map((m) => <option key={m}>{m}</option>)}</select></label>
          <label>Referencia opcional<input name="referencia" maxLength={200} value={form.referencia} onChange={cambiar} /></label></>}
        {tipo === 'anulacion' && <p>Anular íntegramente el pago #{pagoSeleccionado.id_pago} por {moneda.format(pagoSeleccionado.monto)}. Reduce el cobrado vigente; puede aumentar el saldo pendiente. <strong>No significa devolver dinero.</strong> No se admiten pagos que ya tengan reembolsos.</p>}
        {tipo === 'reembolso' && <><p>Solo registra dinero realmente devuelto. Reduce cobrado neto y saldo a favor; no modifica cargos, trabajos ni inventario. Límite actual: {moneda.format(datos.resumen.saldo_a_favor)}. No se ejecutan transferencias.</p>
          <p>Vincula el importe devuelto a uno o varios pagos. Deja vacíos los que no correspondan.</p>
          {datos.pagos.filter((p) => !p.anulado && Number(p.disponible_reembolso) > 0).map((p) => <label key={p.id_pago}>Pago #{p.id_pago} · {p.metodo} · disponible {moneda.format(p.disponible_reembolso)}
            <input type="number" min="0.01" max={p.disponible_reembolso} step="0.01" value={aplicaciones[p.id_pago] || ''} onChange={(e) => setAplicaciones((v) => ({ ...v, [p.id_pago]: e.target.value }))} /></label>)}
          <p>El total se obtiene de los importes vinculados y se valida en el servidor.</p></>}
        {tipo !== 'cobro' && <label>Motivo obligatorio<textarea name="motivo" required maxLength={1000} value={form.motivo} onChange={cambiar} /></label>}
        <button type="submit">{ocupado ? 'Registrando…' : TITULOS[tipo]}</button>
      </fieldset></form>}
      <h4>Historial de pagos</h4>
      <p>Los pagos anteriores conservan su fecha e importe. No se les atribuyen usuario, hora ni referencias inexistentes. Ningún pago se edita o borra.</p>
      {datos.pagos.length === 0 && !error && <p>No hay pagos registrados.</p>}
      <div className="tabla-scroll"><table><thead><tr><th>Pago / origen</th><th>Fecha / usuario</th><th>Importe / método</th><th>Referencia / observación</th><th>Vigencia / reembolsos</th><th>Acción</th></tr></thead><tbody>
        {datos.pagos.map((p) => <tr key={p.id_pago}><td>#{p.id_pago} · {p.origen === 'anterior' ? 'Anterior, sin atribución nueva' : 'Registrado en Cobros'}</td>
          <td>{p.fecha}<br />{fecha(p.registrado_en)} · Usuario: {p.usuario ?? 'Sin registro histórico'}</td><td>{moneda.format(p.monto)} · {p.metodo}</td>
          <td>{p.referencia ?? 'Sin referencia histórica'}<br />{p.observacion ?? 'Sin observación histórica'}</td>
          <td>{p.anulado ? `Anulado #${p.id_anulacion}` : 'Vigente'}<br />Reembolsado: {moneda.format(p.reembolsado)} · Disponible: {moneda.format(p.disponible_reembolso)}</td>
          <td>{perms.anular && p.puede_anular && <button type="button" disabled={disabled} onClick={() => elegir('anulacion', p)}>Anular registro</button>}</td></tr>)}
      </tbody></table></div>
      <h4>Anulaciones de registros</h4>
      {datos.anulaciones.map((a) => <article key={a.id_anulacion} className="presupuesto-aviso"><strong>Anulación #{a.id_anulacion} · Pago #{a.id_pago} · {moneda.format(a.monto)}</strong>
        <p>{a.motivo}</p><p>{fecha(a.registrado_en)} · Usuario #{a.usuario}. No registra dinero devuelto.</p></article>)}
      <h4>Dinero devuelto registrado manualmente</h4>
      {datos.reembolsos.map((r) => <article key={r.id_reembolso} className="presupuesto-aviso"><strong>Reembolso #{r.id_reembolso} · {moneda.format(r.monto)} · {r.metodo}</strong>
        <p>{r.motivo} · Referencia: {r.referencia || 'Sin referencia'}</p><p>{fecha(r.registrado_en)} · Usuario #{r.usuario}</p>
        <p>{r.aplicaciones.map((a) => `Pago #${a.id_pago}: ${moneda.format(a.monto)}`).join(' · ')}</p></article>)}
    </>}
  </section>
}
