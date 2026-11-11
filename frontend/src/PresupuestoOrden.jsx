import { useEffect, useState } from 'react'
import CompatibilidadRefaccion from './CompatibilidadRefaccion'
import { ESTADOS_COMPATIBILIDAD } from './compatibilidad'

const moneda = new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' })
const fecha = (value) => value ? new Date(value).toLocaleString('es-MX') : 'Sin emitir'
const nuevaPartida = (tipo = 'servicio') => ({ clave: crypto.randomUUID(), tipo, catalogo: '', cantidad: '1',
  precio_unitario: '', descripcion: '', confirmar_compatibilidad: false, observacion_compatibilidad: '' })

function formulario(budget) {
  return budget.partidas.map((line) => ({ ...nuevaPartida(line.tipo),
    catalogo: String(line.id_servicio || line.id_refaccion), cantidad: String(line.cantidad),
    precio_unitario: line.precio_unitario, descripcion: line.descripcion,
    observacion_compatibilidad: line.compatibilidad?.observacion || '',
  }))
}

export default function PresupuestoOrden({ orden, solicitar, permisos, onCambios }) {
  const puedeEditar = permisos.crear && !['Terminada', 'Cancelada'].includes(orden.estado)
  const [versiones, setVersiones] = useState([])
  const [actual, setActual] = useState(null)
  const [partidas, setPartidas] = useState([])
  const [servicios, setServicios] = useState([])
  const [refacciones, setRefacciones] = useState([])
  const [stock, setStock] = useState({})
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [cambios, setCambios] = useState(false)
  const [alcanceAdicional, setAlcanceAdicional] = useState(false)
  const [revision, setRevision] = useState(0)
  const [decision, setDecision] = useState({ decision: 'Autorizado', persona: '', medio: '', observacion: '' })

  useEffect(() => {
    onCambios?.(cambios)
    return () => onCambios?.(false)
  }, [cambios, onCambios])

  function abrir(budget) {
    setActual(budget); setPartidas(budget ? formulario(budget) : []); setCambios(false); setAlcanceAdicional(false)
    setDecision({ decision: 'Autorizado', persona: '', medio: '', observacion: '' })
  }

  useEffect(() => {
    let activo = true
    Promise.all([
      solicitar(`/api/presupuestos/?id_orden=${orden.id_orden}`), solicitar('/api/servicios/'),
      solicitar(`/api/refacciones/para-orden/?id_orden=${orden.id_orden}`), solicitar('/api/refacciones/inventario/'),
    ]).then(([lista, catalogoServicios, catalogoPiezas, inventario]) => {
      if (!activo) return
      setVersiones(lista); setServicios(catalogoServicios); setRefacciones(catalogoPiezas.refacciones)
      setStock(Object.fromEntries(inventario.map((r) => [r.id_refaccion, r.disponible])))
      abrir(lista.find((v) => v.estado === 'Borrador') || lista[0] || null)
    }).catch((err) => { if (activo) setError(err.message) })
      .finally(() => { if (activo) setCargando(false) })
    return () => { activo = false }
  }, [solicitar, orden.id_orden, revision])

  function actualizar() {
    if (cambios && !window.confirm('¿Descartar los cambios sin guardar y actualizar?')) return
    setCargando(true); setError(''); setRevision((n) => n + 1)
  }

  async function ejecutar(path, body, method, success) {
    if (ocupado || cargando) return
    setOcupado(true); setError(''); setMensaje('')
    try {
      const session = await solicitar('/api/auth/sesion/')
      const result = await solicitar(path, { method, headers: {
        'Content-Type': 'application/json', 'X-CSRFToken': session.csrfToken,
      }, body: JSON.stringify(body) })
      abrir(result); setMensaje(success)
      // El resultado de la escritura se conserva aun si falla esta recarga posterior.
      try {
        const lista = await solicitar(`/api/presupuestos/?id_orden=${orden.id_orden}`)
        setVersiones(lista)
      } catch (err) { setError(`La operación fue confirmada; falló la actualización del historial: ${err.message}`) }
    } catch (err) { setError(err.message) } finally { setOcupado(false) }
  }

  function cambiarPartida(clave, campo, value) {
    setCambios(true)
    setPartidas((lines) => lines.map((line) => {
      if (line.clave !== clave) return line
      if (campo === 'tipo') return { ...nuevaPartida(value), clave }
      if (campo === 'catalogo') {
        const item = (line.tipo === 'servicio' ? servicios : refacciones).find((c) => String(c.id_servicio || c.id_refaccion) === value)
        return { ...line, catalogo: value, precio_unitario: item?.costo_base ?? item?.precio_venta ?? '',
          descripcion: item?.descripcion ?? item?.nombre ?? '', confirmar_compatibilidad: false, observacion_compatibilidad: '' }
      }
      return { ...line, [campo]: value }
    }))
  }

  function guardar(e) {
    e.preventDefault()
    const payload = partidas.map((line) => ({ tipo: line.tipo,
      [line.tipo === 'servicio' ? 'id_servicio' : 'id_refaccion']: Number(line.catalogo),
      cantidad: Number(line.cantidad), precio_unitario: line.precio_unitario,
      descripcion: line.descripcion, confirmar_compatibilidad: line.confirmar_compatibilidad,
      observacion_compatibilidad: line.observacion_compatibilidad,
    }))
    ejecutar(`/api/presupuestos/${actual.id_presupuesto}/`, { revision: actual.revision, partidas: payload, confirmar_alcance_adicional: alcanceAdicional }, 'PUT', 'Borrador guardado. Importes calculados por el servidor.')
  }

  function elegir(budget) {
    if (cambios && !window.confirm('¿Descartar los cambios sin guardar y abrir otra versión?')) return
    setError(''); setMensaje(''); abrir(budget)
  }
  const bloqueado = cargando || ocupado
  const borrador = versiones.find((v) => v.estado === 'Borrador')
  const hayIncompatible = partidas.some((line) => line.tipo === 'refaccion'
    && refacciones.find((r) => String(r.id_refaccion) === line.catalogo)?.compatibilidad.estado === 'incompatible')

  return <section aria-label={`Presupuesto de orden ${orden.id_orden}`}>
    <h3>Presupuesto y decisión del cliente</h3>
    {['Terminada', 'Cancelada'].includes(orden.estado) && <p>Orden cerrada: presupuesto y decisiones de consulta. Los pendientes no se reabren.</p>}
    <p className="presupuesto-aviso"><strong>Cotizar y autorizar no registra ejecución ni consume o reserva inventario.</strong>
      {' '}Los servicios y piezas se registran desde Ejecución; los pagos se administran en su sección.</p>
    <div className="presupuesto-acciones">
      <button type="button" onClick={actualizar} disabled={bloqueado}>Actualizar presupuestos</button>
      {puedeEditar && !borrador && <button type="button" disabled={bloqueado}
        onClick={() => ejecutar('/api/presupuestos/', { id_orden: orden.id_orden }, 'POST', 'Borrador creado.')}>Nuevo borrador vacío</button>}
    </div>
    {error && <p role="alert">{error}</p>}{mensaje && <p role="status">{mensaje}</p>}
    {cargando && <p>Cargando presupuestos…</p>}
    {!cargando && !error && versiones.length === 0 && !actual && <p>Esta orden no tiene presupuestos. No se generaron versiones para órdenes anteriores.</p>}
    <nav className="orden-secciones" aria-label="Versiones del presupuesto">
      {versiones.map((budget) => <button type="button" key={budget.id_presupuesto} disabled={bloqueado}
        aria-pressed={actual?.id_presupuesto === budget.id_presupuesto} onClick={() => elegir(budget)}>
        Versión {budget.version} · {budget.estado}
      </button>)}
    </nav>
    {actual && <>
      <dl className="area-cifras presupuesto-cifras">
        <div><dt>Versión</dt><dd>{actual.version}</dd></div>
        <div><dt>Estado del presupuesto</dt><dd>{actual.estado}</dd></div>
        <div><dt>{actual.estado === 'Borrador' ? 'Total guardado' : 'Total emitido'}</dt><dd>{moneda.format(actual.total)}</dd></div>
      </dl>
      <p>Creado: {fecha(actual.creado_en)} · Usuario #{actual.creado_por}. Emisión: {fecha(actual.emitido_en)}
        {actual.emitido_por ? ` · Usuario #${actual.emitido_por}` : ''}.</p>
      {actual.estado !== 'Borrador' && <p>Contexto al emitir: {actual.contexto.placas} · {actual.contexto.marca} {actual.contexto.modelo}
        {' '}{actual.contexto.anio} · Cliente: {actual.contexto.cliente_nombre}.</p>}
      {actual.estado === 'Borrador' && puedeEditar ? <form onSubmit={guardar} className="presupuesto-formulario">
        <fieldset disabled={bloqueado}>
          <legend>Partidas del borrador</legend>
          {partidas.map((line, index) => {
            const pieza = line.tipo === 'refaccion' ? refacciones.find((r) => String(r.id_refaccion) === line.catalogo) : null
            const estado = pieza?.compatibilidad.estado
            return <fieldset key={line.clave} className="presupuesto-partida">
              <legend>Partida {index + 1}</legend>
              <p><label htmlFor={`tipo-${line.clave}`}>Tipo</label><select id={`tipo-${line.clave}`} value={line.tipo}
                onChange={(e) => cambiarPartida(line.clave, 'tipo', e.target.value)}>
                <option value="servicio">Servicio</option><option value="refaccion">Refacción</option></select></p>
              <p><label htmlFor={`catalogo-${line.clave}`}>Catálogo</label>
                <select id={`catalogo-${line.clave}`} value={line.catalogo} required onChange={(e) => cambiarPartida(line.clave, 'catalogo', e.target.value)}>
                  <option value="">Selecciona {line.tipo === 'servicio' ? 'un servicio' : 'una refacción'}</option>
                  {(line.tipo === 'servicio' ? servicios : refacciones).map((item) => <option key={item.id_servicio || item.id_refaccion} value={item.id_servicio || item.id_refaccion}>
                    {item.descripcion || `${item.codigo} — ${item.nombre} · ${ESTADOS_COMPATIBILIDAD[item.compatibilidad.estado]}`}
                  </option>)}
                </select></p>
              <p><label htmlFor={`descripcion-${line.clave}`}>Descripción cotizada</label>
                <textarea id={`descripcion-${line.clave}`} required maxLength={1000} value={line.descripcion}
                  onChange={(e) => cambiarPartida(line.clave, 'descripcion', e.target.value)} /></p>
              <p><label htmlFor={`cantidad-${line.clave}`}>Cantidad</label><input id={`cantidad-${line.clave}`} required type="number" min="1" max="2147483647" step="1"
                value={line.cantidad} onChange={(e) => cambiarPartida(line.clave, 'cantidad', e.target.value)} /></p>
              <p><label htmlFor={`precio-${line.clave}`}>Precio unitario (MXN)</label><input id={`precio-${line.clave}`} required type="number" min="0" max="99999999.99" step="0.01"
                value={line.precio_unitario} onChange={(e) => cambiarPartida(line.clave, 'precio_unitario', e.target.value)} /></p>
              {pieza && <div className="compatibilidad-seleccion">
                <p><strong>{ESTADOS_COMPATIBILIDAD[estado]}</strong>: {pieza.compatibilidad.motivo}</p>
                <p>Disponibles ahora: {stock[pieza.id_refaccion] ?? 'Por consultar'}. Informativo; puedes cotizar sin existencias.</p>
                <CompatibilidadRefaccion refaccion={pieza} />
              </div>}
              {estado === 'por_verificar' && <div className="compatibilidad-confirmacion">
                <label htmlFor={`confirmar-${line.clave}`}><input type="checkbox" id={`confirmar-${line.clave}`} required checked={line.confirmar_compatibilidad}
                  onChange={(e) => cambiarPartida(line.clave, 'confirmar_compatibilidad', e.target.checked)} />
                  Confirmo la revisión de la compatibilidad pendiente para cotizar esta pieza.</label>
                <label htmlFor={`observacion-${line.clave}`}>Observación de compatibilidad</label>
                <textarea id={`observacion-${line.clave}`} required maxLength={1000} value={line.observacion_compatibilidad}
                  onChange={(e) => cambiarPartida(line.clave, 'observacion_compatibilidad', e.target.value)} />
              </div>}
              <button type="button" onClick={() => { setCambios(true); setPartidas((lines) => lines.filter((p) => p.clave !== line.clave)) }}>Quitar partida {index + 1}</button>
            </fieldset>
          })}
          <button type="button" disabled={partidas.length >= 200} onClick={() => { setCambios(true); setPartidas((lines) => [...lines, nuevaPartida()]) }}>Agregar partida</button>
          {actual.hay_ejecuciones && <div className="compatibilidad-confirmacion">
            <p>Esta orden ya tiene ejecuciones. La nueva versión debe cotizar solo trabajo adicional, sin volver a incluir lo realizado ni trasladar pendientes automáticamente.</p>
            <label htmlFor="presupuesto-alcance-adicional"><input id="presupuesto-alcance-adicional" type="checkbox" required checked={alcanceAdicional}
              onChange={(e) => { setAlcanceAdicional(e.target.checked); setCambios(true) }} />Confirmo que revisé lo ejecutado y que estas partidas corresponden a alcance adicional.</label>
          </div>}
          <button type="submit" disabled={hayIncompatible}>Guardar borrador</button>
          {hayIncompatible && <p role="alert">Revisa las partidas incompatibles antes de guardar.</p>}
        </fieldset>
        {cambios && <p role="status">Hay cambios sin guardar. Guarda para recalcular los importes en el servidor antes de emitir.</p>}
      </form> : null}
      <h4>{actual.estado === 'Borrador' ? 'Partidas guardadas' : 'Contenido de la versión emitida'}</h4>
      <p>Sin impuestos ni descuentos añadidos. Disponibilidad actual informativa; no es una reserva ni forma parte del total.</p>
      {actual.partidas.length === 0 ? <p>No hay partidas guardadas.</p> : <table>
        <thead><tr><th>Tipo</th><th>Descripción</th><th>Cantidad</th><th>Precio unitario</th><th>Subtotal</th><th>Compatibilidad y disponibilidad</th></tr></thead>
        <tbody>{actual.partidas.map((line) => <tr key={line.id_partida}>
          <td>{line.tipo === 'servicio' ? 'Servicio' : 'Refacción'}</td><td>{line.descripcion}</td><td>{line.cantidad}</td>
          <td>{moneda.format(line.precio_unitario)}</td><td>{moneda.format(line.subtotal)}</td>
          <td>{line.tipo === 'refaccion' ? <>
            <p>{line.compatibilidad?.requiere_revalidacion
              ? 'Compatibilidad por revalidar: partida copiada de otra versión.'
              : `${ESTADOS_COMPATIBILIDAD[line.compatibilidad?.resultado.estado]} al guardar${actual.estado !== 'Borrador' ? '/emitir' : ''}.`}</p>
            <p>{line.compatibilidad?.resultado.motivo}</p>
            {line.compatibilidad?.observacion && <p>Observación: {line.compatibilidad.observacion}</p>}
            <p>Disponibles ahora: {line.disponible_actual}</p>
          </> : 'No aplica'}</td>
        </tr>)}</tbody>
      </table>}
      <div className="presupuesto-acciones">
        {actual.estado === 'Borrador' && puedeEditar && <button type="button" disabled={bloqueado || cambios || actual.partidas.length === 0}
          onClick={() => { if (window.confirm(`¿Emitir la versión ${actual.version}? Su contenido quedará fijo y sustituirá la versión vigente.`))
            ejecutar(`/api/presupuestos/${actual.id_presupuesto}/emitir/`, { revision: actual.revision }, 'POST', 'Versión emitida, pendiente de autorización. No se registró ejecución.') }}>Emitir versión para el cliente</button>}
        {actual.estado !== 'Borrador' && puedeEditar && <button type="button" disabled={bloqueado || Boolean(borrador)}
          onClick={() => ejecutar(`/api/presupuestos/${actual.id_presupuesto}/nueva-version/`, {}, 'POST', 'Nueva versión en borrador. La anterior sigue vigente hasta emitir esta. Si hay ejecuciones, el borrador comienza vacío para definir solo trabajo adicional.')}>{actual.hay_ejecuciones ? 'Nueva versión de trabajo adicional (vacía)' : 'Crear nueva versión desde esta'}</button>}
      </div>
      {actual.estado === 'Pendiente de autorización' && puedeEditar && <form onSubmit={(e) => {
        e.preventDefault()
        if (window.confirm(`¿Registrar la decisión como ${decision.decision}? Es un registro manual de la comunicación recibida.`))
          ejecutar(`/api/presupuestos/${actual.id_presupuesto}/decision/`, { ...decision, revision: actual.revision }, 'POST', 'Decisión registrada. La autorización no registra ejecución ni consume inventario.')
      }}>
        <fieldset disabled={bloqueado}><legend>Registrar decisión comunicada por el cliente</legend>
          <p><label htmlFor="presupuesto-decision">Decisión</label><select id="presupuesto-decision" value={decision.decision}
            onChange={(e) => setDecision({ ...decision, decision: e.target.value })}><option>Autorizado</option><option>Rechazado</option></select></p>
          <p><label htmlFor="presupuesto-persona">Nombre de quien autoriza o rechaza</label><input id="presupuesto-persona" required maxLength={150}
            value={decision.persona} onChange={(e) => setDecision({ ...decision, persona: e.target.value })} /></p>
          <p><label htmlFor="presupuesto-medio">Medio de comunicación</label><select id="presupuesto-medio" required value={decision.medio}
            onChange={(e) => setDecision({ ...decision, medio: e.target.value })}><option value="">Selecciona un medio</option>
            <option value="telefono">Teléfono</option><option value="whatsapp">WhatsApp</option><option value="presencial">Presencial</option></select></p>
          <p><label htmlFor="presupuesto-observacion">Observación (opcional)</label><textarea id="presupuesto-observacion" maxLength={1000}
            value={decision.observacion} onChange={(e) => setDecision({ ...decision, observacion: e.target.value })} /></p>
          <p>Registro manual de la decisión comunicada. No envía mensajes ni representa una firma o verificación de identidad.</p>
          <button type="submit">Registrar decisión</button>
        </fieldset>
      </form>}
      {actual.decision && <article className="diagnostico-entrada"><h4>Decisión registrada: {actual.decision.decision}</h4>
        <p>{actual.decision.persona} · {({ telefono: 'Teléfono', whatsapp: 'WhatsApp', presencial: 'Presencial' })[actual.decision.medio]}</p>
        <p>{fecha(actual.decision.fecha)} · Comunicó/registró: usuario #{actual.decision.usuario_comunica}</p>
        {actual.decision.observacion && <p>{actual.decision.observacion}</p>}
      </article>}
      <details><summary>Historial de esta versión</summary>
        {actual.historial.map((evento) => <p key={evento.id_evento}>{fecha(evento.fecha)} · {evento.tipo} · Usuario #{evento.usuario}
          {' · '}{evento.estado_anterior ? `${evento.estado_anterior} → ` : ''}{evento.estado_nuevo}</p>)}
      </details>
    </>}
  </section>
}
