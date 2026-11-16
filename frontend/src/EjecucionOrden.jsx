import { useEffect, useRef, useState } from 'react'
import { ESTADOS_COMPATIBILIDAD } from './compatibilidad'
import { leerOperacion, guardarOperacion, borrarOperacion, rechazoDefinitivo } from './ejecucionOperacion'

const moneda = new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' })
const TIPOS_AJUSTE = { correccion_servicio: 'Corrección de servicio', correccion_pieza: 'Corrección de pieza no utilizada', devolucion_fisica: 'Devolución física' }
const CONDICIONES = { apta: 'Apta para reutilizar', danada: 'Dañada', no_reutilizable: 'No reutilizable' }
const ajusteVacio = { cantidad: '1', motivo: '', condicion: '', confirmar_no_utilizada: false }
const vacio = { cantidad: '1', confirmar_compatibilidad: false, observacion_compatibilidad: '' }

export default function EjecucionOrden({ orden, solicitar, permisos, revisionOrden }) {
  const [datos, setDatos] = useState(null)
  const [resumen, setResumen] = useState(null)
  const [seleccion, setSeleccion] = useState(null)
  const [form, setForm] = useState(vacio)
  const [ajusteSeleccionado, setAjusteSeleccionado] = useState(null)
  const [ajusteForm, setAjusteForm] = useState(ajusteVacio)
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
  }, [orden.id_orden, solicitar, revision, revisionOrden])

  function actualizar() { setError(''); setSeleccion(null); setAjusteSeleccionado(null); setCargando(true); setRevision((n) => n + 1) }
  function elegir(budget, line) {
    if (pendiente) return
    setAjusteSeleccionado(null)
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
      const esAjuste = Boolean(payload.id_ejecucion)
      const result = await solicitar(esAjuste ? '/api/ajustes-ejecucion/' : '/api/ejecuciones/', { method: 'POST', headers: {
        'Content-Type': 'application/json', 'X-CSRFToken': session.csrfToken,
      }, body: JSON.stringify(payload) })
      borrarOperacion(window.localStorage, orden.id_orden, datos.usuario_actual)
      setPendiente(null); setSeleccion(null); setAjusteSeleccionado(null); setForm(vacio); setAjusteForm(ajusteVacio)
      setMensaje(result.repetida ? 'Operación ya registrada: se recuperó su resultado sin duplicar sus efectos.' : esAjuste ? 'Ajuste financiero e inventario registrados. No se registró un reembolso ni se reabrieron cantidades autorizadas.' : 'Ejecución y cargo registrados. Existencias actualizadas.')
      try {
        const [data, totals] = await Promise.all([solicitar(`/api/ejecuciones/?id_orden=${orden.id_orden}`), solicitar(`/api/ordenestrabajo/${orden.id_orden}/resumen/`)])
        setDatos(data); setResumen(totals)
      } catch (err) { setError(`La ejecución fue confirmada. Falló la actualización de la vista: ${err.message}`) }
    } catch (err) {
      if (enviado && rechazoDefinitivo(err)) {
        borrarOperacion(window.localStorage, orden.id_orden, datos.usuario_actual)
        setPendiente(null)
        setError(`Solicitud rechazada sin una nueva operación: ${err.message}`)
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
  function elegirAjuste(execution, tipo) {
    if (pendiente) return
    setSeleccion(null); setAjusteSeleccionado({ ...execution, tipo_ajuste: tipo })
    setAjusteForm({ ...ajusteVacio, cantidad: String(execution.pendiente_ajuste) }); setError(''); setMensaje('')
  }
  const apta = ajusteSeleccionado?.tipo_ajuste === 'correccion_pieza' || ajusteForm.condicion === 'apta'
  const efectoStock = ajusteSeleccionado?.tipo === 'servicio' ? 'No afecta inventario.'
    : ajusteSeleccionado?.tipo_ajuste === 'devolucion_fisica' && !ajusteForm.condicion
      ? 'Selecciona la condición para determinar si se reintegran unidades disponibles.'
      : apta ? `Reintegra ${ajusteForm.cantidad || 'la cantidad indicada'} unidades a existencias disponibles.`
        : 'Registra la devolución fuera de disponibilidad. No aumenta existencias disponibles.'
  function registrarAjuste(e) {
    e.preventDefault()
    if (!window.confirm(`${TIPOS_AJUSTE[ajusteSeleccionado.tipo_ajuste]}: reducirá el cargo por ${ajusteForm.cantidad} × el precio original ${moneda.format(ajusteSeleccionado.precio_unitario)}. ${efectoStock} No devuelve dinero ni reabre cantidades autorizadas.`)) return
    enviar({ id_orden: orden.id_orden, id_ejecucion: ajusteSeleccionado.id_ejecucion,
      clave_operacion: crypto.randomUUID(), tipo: ajusteSeleccionado.tipo_ajuste,
      cantidad: Number(ajusteForm.cantidad), motivo: ajusteForm.motivo,
      condicion: ajusteForm.condicion, confirmar_no_utilizada: ajusteForm.confirmar_no_utilizada })
  }
  const bloqueado = cargando || ocupado
  const compatible = seleccion?.compatibilidad_actual
  return <section aria-label={`Ejecución de la orden ${orden.id_orden}`}>
    <h3>Ejecución desde lo autorizado</h3>
    {datos && !datos.mecanico_asignado && ['Pendiente', 'En proceso'].includes(datos.estado_orden) && <p role="status" className="presupuesto-aviso">Asigna un mecánico en la cabecera de esta orden para registrar servicios realizados o piezas utilizadas.</p>}
    {datos && ['Terminada', 'Cancelada'].includes(datos.estado_orden) && <p>Orden cerrada: las cantidades sin ejecutar quedan de consulta. Revisa los motivos del cierre en Resumen; no se reabren ni se registran nuevas ejecuciones o ajustes.</p>}
    <p>Registrar un servicio realizado genera su cargo. Registrar una pieza utilizada genera su cargo y consume existencias.
      La cotización y la autorización por sí solas siguen sin reservar ni consumir stock.</p>
    <button type="button" disabled={bloqueado} onClick={actualizar}>Actualizar ejecución y saldo</button>
    {error && <p role="alert">{error}</p>}{mensaje && <p role="status">{mensaje}</p>}
    {cargando && <p>Cargando ejecuciones…</p>}
    {resumen && <dl className="area-cifras">
      <div><dt>Cargos originales</dt><dd>{moneda.format(resumen.total_bruto)}</dd></div>
      <div><dt>Ajustes acumulados</dt><dd>{moneda.format(resumen.total_ajustes)}</dd></div>
      <div><dt>Total neto de cargos</dt><dd>{moneda.format(resumen.total_orden)}</dd></div>
      <div><dt>Cobrado neto</dt><dd>{moneda.format(resumen.cobrado_neto)}</dd></div>
      <div><dt>Saldo pendiente</dt><dd>{moneda.format(resumen.saldo_pendiente)}</dd></div>
    </dl>}
    {resumen?.saldo_favor_pendiente_resolver && <p role="status" className="presupuesto-aviso">
      Saldo a favor: {moneda.format(resumen.saldo_a_favor)}, pendiente de resolver. Los ajustes no registran reembolsos y los pagos permanecen sin cambios.
    </p>}
    {pendiente && <article className="presupuesto-aviso">
      <h4>Operación pendiente de confirmar</h4>
      <p>{pendiente.id_ejecucion ? `Ajuste sobre ejecución #${pendiente.id_ejecucion}` : `Partida #${pendiente.id_partida}`} · Cantidad {pendiente.cantidad} · Clave {pendiente.clave_operacion}.</p>
      <p>El reintento conserva el mismo cuerpo y clave. No duplica los efectos de una operación ya guardada.</p>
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
          <thead><tr><th>Partida</th><th>Autorizada</th><th>Ejecutada histórica</th><th>Revertida</th><th>Ejecutada neta</th><th>Pendiente autorizado sin reabrir</th><th>Precio autorizado</th><th>Disponibilidad y compatibilidad actuales</th><th>Acción</th></tr></thead>
          <tbody>{budget.partidas.map((line) => <tr key={line.id_partida}>
            <td>{line.tipo === 'servicio' ? 'Servicio' : 'Refacción'} · {line.descripcion}</td>
            <td>{line.cantidad_autorizada ?? 'Sin autorización'}</td><td>{line.ejecutada}</td><td>{line.revertida}</td><td>{line.ejecutada_neta}</td><td>{line.pendiente ?? '—'}</td>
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
      {ajusteSeleccionado && !pendiente && permisos.crear && <form onSubmit={registrarAjuste} className="ajuste-formulario">
        <fieldset disabled={bloqueado}><legend>{TIPOS_AJUSTE[ajusteSeleccionado.tipo_ajuste]}</legend>
          <p>Ejecución #{ajusteSeleccionado.id_ejecucion}: {ajusteSeleccionado.descripcion}. Precio original: {moneda.format(ajusteSeleccionado.precio_unitario)}.
            Pendiente de ajuste al seleccionar: {ajusteSeleccionado.pendiente_ajuste}.</p>
          <p><label htmlFor="ajuste-cantidad">Cantidad a corregir o devolver</label>
            <input id="ajuste-cantidad" type="number" min="1" max={ajusteSeleccionado.pendiente_ajuste} step="1" required value={ajusteForm.cantidad}
              onChange={(e) => setAjusteForm({ ...ajusteForm, cantidad: e.target.value })} /></p>
          <p><label htmlFor="ajuste-motivo">Motivo obligatorio</label><textarea id="ajuste-motivo" required maxLength={1000} value={ajusteForm.motivo}
            onChange={(e) => setAjusteForm({ ...ajusteForm, motivo: e.target.value })} /></p>
          {ajusteSeleccionado.tipo_ajuste === 'devolucion_fisica' && <p>
            <label htmlFor="ajuste-condicion">Condición de las piezas devueltas</label><select id="ajuste-condicion" required value={ajusteForm.condicion}
              onChange={(e) => setAjusteForm({ ...ajusteForm, condicion: e.target.value })}>
              <option value="">Selecciona una condición</option>{Object.entries(CONDICIONES).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select></p>}
          {ajusteSeleccionado.tipo_ajuste === 'correccion_pieza' && <div className="compatibilidad-confirmacion">
            <label htmlFor="ajuste-no-utilizada"><input id="ajuste-no-utilizada" type="checkbox" required checked={ajusteForm.confirmar_no_utilizada}
              onChange={(e) => setAjusteForm({ ...ajusteForm, confirmar_no_utilizada: e.target.checked })} />
              Confirmo que estas piezas realmente no se utilizaron y siguen disponibles físicamente. Esto es una corrección administrativa, no una devolución física.</label>
          </div>}
          <p className="presupuesto-aviso">Reducirá el cargo por la cantidad indicada al precio original. {efectoStock}
            {' '}No devuelve dinero al cliente, no altera pagos y no reabre cantidades autorizadas.</p>
          <button type="submit">Confirmar ajuste</button><button type="button" onClick={() => setAjusteSeleccionado(null)}>Cerrar ajuste</button>
        </fieldset>
      </form>}
      <h4>Historial de ejecuciones y ajustes</h4>
      {!datos.ejecuciones.length ? <p>Aún no hay ejecuciones vinculadas a partidas autorizadas.</p> : <table>
        <thead><tr><th>Fecha y usuario</th><th>Origen</th><th>Descripción conservada</th><th>Histórica / revertida / neta</th><th>Precio original</th><th>Original / ajustado / neto</th><th>Compatibilidad</th><th>Correcciones y devoluciones</th></tr></thead>
        <tbody>{datos.ejecuciones.map((item) => <tr key={item.id_ejecucion}>
          <td>{new Date(item.fecha).toLocaleString('es-MX')} · Usuario #{item.usuario}</td>
          <td>Versión {item.version} · Partida #{item.id_partida} · Ejecución #{item.id_ejecucion}</td>
          <td>{item.descripcion}</td><td>{item.cantidad} / {item.revertida} / {item.neta}</td><td>{moneda.format(item.precio_unitario)}</td>
          <td>{moneda.format(item.subtotal)} / {moneda.format(item.importe_ajustado)} / {moneda.format(item.importe_neto)}</td>
          <td>{item.compatibilidad ? <>{ESTADOS_COMPATIBILIDAD[item.compatibilidad.resultado.estado]}<p>{item.compatibilidad.observacion}</p></> : 'No aplica'}</td>
          <td>
            {permisos.crear && item.pendiente_ajuste > 0 && ['Pendiente', 'En proceso'].includes(datos.estado_orden) && <div className="presupuesto-acciones">
              {item.tipo === 'servicio' ? <button type="button" disabled={bloqueado || Boolean(pendiente)} onClick={() => elegirAjuste(item, 'correccion_servicio')}>Corregir servicio</button> : <>
                <button type="button" disabled={bloqueado || Boolean(pendiente)} onClick={() => elegirAjuste(item, 'correccion_pieza')}>Corregir pieza no utilizada</button>
                <button type="button" disabled={bloqueado || Boolean(pendiente)} onClick={() => elegirAjuste(item, 'devolucion_fisica')}>Registrar devolución física</button>
              </>}
            </div>}
            {item.ajustes.length > 0 ? <details><summary>Ajustes registrados ({item.ajustes.length})</summary>
              {item.ajustes.map((a) => <article className="validacion-historica" key={a.id_ajuste}>
                <p><strong>{TIPOS_AJUSTE[a.tipo]}</strong> · Cantidad {a.cantidad} · Reducción de cargo {moneda.format(a.importe)}</p>
                <p>{new Date(a.fecha).toLocaleString('es-MX')} · Usuario #{a.usuario} · Motivo: {a.motivo}</p>
                {a.condicion && <p>Condición: {CONDICIONES[a.condicion]}</p>}
                <p>Ajuste #{a.id_ajuste} · Ajuste de cargo #{a.ajuste_cargo.id_ajuste_cargo}.</p>
                {a.movimiento_inventario ? <p>Movimiento #{a.movimiento_inventario.id_movimiento}: {a.movimiento_inventario.tipo === 'correccion_consumo' ? 'Corrección del consumo' : 'Devolución física'}.
                  {' '}Reintegra disponibles: {a.movimiento_inventario.cantidad_disponible}; destino: {a.movimiento_inventario.destino === 'disponible' ? 'disponible' : 'fuera de disponibilidad'}.</p> : <p>Sin movimiento de inventario.</p>}
              </article>)}
            </details> : <p>Sin ajustes.</p>}
          </td>
        </tr>)}</tbody>
      </table>}
    </>}
  </section>
}
