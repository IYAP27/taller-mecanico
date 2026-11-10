import { useEffect, useRef, useState } from 'react'
import { ESTADOS_COMPATIBILIDAD } from './compatibilidad'
import { leerOperacion, guardarOperacion, borrarOperacion, rechazoDefinitivo } from './ejecucionOperacion'

const moneda = new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' })
const vacio = { cantidad: '1', confirmar_compatibilidad: false, observacion_compatibilidad: '' }

export default function EjecucionOrden({ orden, solicitar, permisos }) {
  const [datos, setDatos] = useState(null)
  const [resumen, setResumen] = useState(null)
  const [seleccion, setSeleccion] = useState(null)
  const [form, setForm] = useState(vacio)
  const [pendiente, setPendiente] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)
  const enviando = useRef(false)

  useEffect(() => {
    if (!pendiente) return
    const avisar = (event) => { event.preventDefault(); event.returnValue = '' }
    window.addEventListener('beforeunload', avisar)
    return () => window.removeEventListener('beforeunload', avisar)
  }, [pendiente])

  useEffect(() => {
    let activo = true
    Promise.all([solicitar(`/api/ejecuciones/?id_orden=${orden.id_orden}`),
      solicitar(`/api/ordenestrabajo/${orden.id_orden}/resumen/`)]).then(([data, totals]) => {
      if (!activo) return
      setDatos(data); setResumen(totals)
      setPendiente(leerOperacion(window.localStorage, orden.id_orden, data.usuario_actual))
    }).catch((err) => { if (activo) setError(err.message) }).finally(() => { if (activo) setCargando(false) })
    return () => { activo = false }
  }, [orden.id_orden, solicitar, revision])

  function actualizar() { setError(''); setSeleccion(null); setCargando(true); setRevision((n) => n + 1) }
  function elegir(budget, line) {
    if (pendiente) return
    setSeleccion({ ...line, version: budget.version }); setForm({ ...vacio, cantidad: String(line.pendiente) }); setError(''); setMensaje('')
  }

  async function enviar(payload) {
    if (enviando.current || !datos) return
    enviando.current = true; setOcupado(true); setError(''); setMensaje('')
    let enviado = false
    try {
      // Si no puede conservarse la clave, no iniciar la escritura.
      guardarOperacion(window.localStorage, orden.id_orden, datos.usuario_actual, payload)
      setPendiente(payload)
      const session = await solicitar('/api/auth/sesion/')
      enviado = true
      const result = await solicitar('/api/ejecuciones/', { method: 'POST', headers: {
        'Content-Type': 'application/json', 'X-CSRFToken': session.csrfToken,
      }, body: JSON.stringify(payload) })
      borrarOperacion(window.localStorage, orden.id_orden, datos.usuario_actual)
      setPendiente(null); setSeleccion(null); setForm(vacio)
      setMensaje(result.repetida ? 'Operación ya registrada: se recuperó su resultado sin crear otro cargo.' : 'Ejecución y cargo registrados. Existencias actualizadas.')
      try {
        const [data, totals] = await Promise.all([solicitar(`/api/ejecuciones/?id_orden=${orden.id_orden}`), solicitar(`/api/ordenestrabajo/${orden.id_orden}/resumen/`)])
        setDatos(data); setResumen(totals)
      } catch (err) { setError(`La ejecución fue confirmada. Falló la actualización de la vista: ${err.message}`) }
    } catch (err) {
      if (enviado && rechazoDefinitivo(err)) {
        borrarOperacion(window.localStorage, orden.id_orden, datos.usuario_actual)
        setPendiente(null)
        setError(`Solicitud rechazada sin una nueva ejecución: ${err.message}`)
      } else {
        setError(`${err.message} ${enviado ? 'El resultado es incierto. Conservamos la clave y la petición; reintenta la misma operación.' : 'No se confirmó el envío. Conserva o reintenta la operación pendiente.'}`)
      }
    } finally { enviando.current = false; setOcupado(false) }
  }

  function registrar(e) {
    e.preventDefault()
    enviar({ id_orden: orden.id_orden, id_partida: seleccion.id_partida, cantidad: Number(form.cantidad),
      clave_operacion: crypto.randomUUID(), confirmar_compatibilidad: form.confirmar_compatibilidad,
      observacion_compatibilidad: form.observacion_compatibilidad })
  }
  const bloqueado = cargando || ocupado
  const compatible = seleccion?.compatibilidad_actual
  return <section aria-label={`Ejecución de la orden ${orden.id_orden}`}>
    <h3>Ejecución desde lo autorizado</h3>
    <p>Registrar un servicio realizado genera su cargo. Registrar una pieza utilizada genera su cargo y consume existencias.
      La cotización y la autorización por sí solas siguen sin reservar ni consumir stock.</p>
    <button type="button" disabled={bloqueado} onClick={actualizar}>Actualizar ejecución y saldo</button>
    {error && <p role="alert">{error}</p>}{mensaje && <p role="status">{mensaje}</p>}
    {cargando && <p>Cargando ejecuciones…</p>}
    {resumen && <dl className="area-cifras">
      <div><dt>Total de cargos de la orden</dt><dd>{moneda.format(resumen.total_orden)}</dd></div>
      <div><dt>Pagos recibidos</dt><dd>{moneda.format(resumen.pagos_recibidos)}</dd></div>
      <div><dt>Saldo pendiente</dt><dd>{moneda.format(resumen.saldo_pendiente)}</dd></div>
    </dl>}
    {pendiente && <article className="presupuesto-aviso">
      <h4>Operación pendiente de confirmar</h4>
      <p>Partida #{pendiente.id_partida} · Cantidad {pendiente.cantidad} · Clave {pendiente.clave_operacion}.</p>
      <p>El reintento conserva el mismo cuerpo y clave. No registra otra ejecución si ya fue guardada.</p>
      {permisos.crear && <button type="button" disabled={bloqueado} onClick={() => enviar(pendiente)}>Reintentar la misma operación</button>}
    </article>}
    {datos && <>
      <p>Estado de reparación: <strong>{datos.estado_orden}</strong>. {datos.nota}</p>
      {!datos.versiones.length && <p>No hay presupuestos. Los cargos históricos no se presentan como autorizados.</p>}
      {datos.versiones.map((budget) => <article className="ejecucion-version" key={budget.id_presupuesto}>
        <h4>Versión {budget.version} · {budget.estado}</h4>
        {budget.estado === 'Sustituido' && <p>Conserva lo realizado. Su pendiente ya no es ejecutable y no se transfiere a otra versión.</p>}
        {!budget.autorizada && <p>Esta versión no tiene una autorización registrada.</p>}
        {budget.partidas.length > 0 && <table>
          <thead><tr><th>Partida</th><th>Autorizada</th><th>Ejecutada</th><th>Pendiente</th><th>Precio autorizado</th><th>Disponibilidad y compatibilidad actuales</th><th>Acción</th></tr></thead>
          <tbody>{budget.partidas.map((line) => <tr key={line.id_partida}>
            <td>{line.tipo === 'servicio' ? 'Servicio' : 'Refacción'} · {line.descripcion}</td>
            <td>{line.cantidad_autorizada ?? 'Sin autorización'}</td><td>{line.ejecutada}</td><td>{line.pendiente ?? '—'}</td>
            <td>{moneda.format(line.precio_unitario)}</td>
            <td>{line.tipo === 'refaccion' ? <>
              <p>Disponibles: {line.disponible_actual}</p><p>{ESTADOS_COMPATIBILIDAD[line.compatibilidad_actual.estado]}</p>
              <p>{line.compatibilidad_actual.motivo}</p>
            </> : 'No aplica'}</td>
            <td>{permisos.crear && line.ejecutable ? <button type="button" disabled={bloqueado || Boolean(pendiente)} onClick={() => elegir(budget, line)}>
              {line.tipo === 'servicio' ? 'Servicio realizado' : 'Pieza utilizada'}
            </button> : 'Sin ejecución disponible'}</td>
          </tr>)}</tbody>
        </table>}
      </article>)}
      {seleccion && !pendiente && permisos.crear && <form onSubmit={registrar}>
        <fieldset disabled={bloqueado}><legend>{seleccion.tipo === 'servicio' ? 'Registrar servicio realizado' : 'Registrar pieza utilizada'}</legend>
          <p>Versión {seleccion.version}: {seleccion.descripcion}. Precio autorizado: {moneda.format(seleccion.precio_unitario)}.
            Pendiente al seleccionar: {seleccion.pendiente}.</p>
          <p><label htmlFor="ejecucion-cantidad">Cantidad realizada/utilizada</label>
            <input id="ejecucion-cantidad" type="number" min="1" max={seleccion.pendiente} step="1" required value={form.cantidad}
              onChange={(e) => setForm({ ...form, cantidad: e.target.value })} /></p>
          {compatible && <p>{ESTADOS_COMPATIBILIDAD[compatible.estado]}: {compatible.motivo}</p>}
          {compatible?.estado === 'por_verificar' && <div className="compatibilidad-confirmacion">
            <label htmlFor="ejecucion-confirmar"><input id="ejecucion-confirmar" type="checkbox" required checked={form.confirmar_compatibilidad}
              onChange={(e) => setForm({ ...form, confirmar_compatibilidad: e.target.checked })} />Confirmo la verificación de compatibilidad para utilizar esta pieza.</label>
            <label htmlFor="ejecucion-observacion">Observación obligatoria</label><textarea id="ejecucion-observacion" required maxLength={1000}
              value={form.observacion_compatibilidad} onChange={(e) => setForm({ ...form, observacion_compatibilidad: e.target.value })} />
          </div>}
          <button type="submit" disabled={compatible?.estado === 'incompatible'}>Registrar ejecución y cargo</button>
          <button type="button" onClick={() => setSeleccion(null)}>Cerrar captura</button>
        </fieldset>
      </form>}
      <h4>Historial de ejecuciones registradas</h4>
      {!datos.ejecuciones.length ? <p>Aún no hay ejecuciones vinculadas a partidas autorizadas.</p> : <table>
        <thead><tr><th>Fecha y usuario</th><th>Origen</th><th>Descripción conservada</th><th>Cantidad</th><th>Precio</th><th>Cargo</th><th>Compatibilidad registrada</th></tr></thead>
        <tbody>{datos.ejecuciones.map((item) => <tr key={item.id_ejecucion}>
          <td>{new Date(item.fecha).toLocaleString('es-MX')} · Usuario #{item.usuario}</td>
          <td>Versión {item.version} · Partida #{item.id_partida} · Ejecución #{item.id_ejecucion}</td>
          <td>{item.descripcion}</td><td>{item.cantidad}</td><td>{moneda.format(item.precio_unitario)}</td><td>{moneda.format(item.subtotal)}</td>
          <td>{item.compatibilidad ? <>{ESTADOS_COMPATIBILIDAD[item.compatibilidad.resultado.estado]}<p>{item.compatibilidad.observacion}</p></> : 'No aplica'}</td>
        </tr>)}</tbody>
      </table>}
    </>}
  </section>
}
