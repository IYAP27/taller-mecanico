import { useEffect, useState } from 'react'
const moneda = new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' })

export default function CargosOrden({ orden, solicitar, onCerrar, tipo }) {
  const [items, setItems] = useState([])
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const servicio = tipo === 'servicio'
  useEffect(() => {
    let activo = true
    solicitar(`/api/${servicio ? 'detalleorden' : 'refaccionesorden'}/?id_orden=${orden.id_orden}`)
      .then((data) => { if (activo) setItems(data) })
      .catch((err) => { if (activo) setError(err.message) })
      .finally(() => { if (activo) setCargando(false) })
    return () => { activo = false }
  }, [orden.id_orden, servicio, solicitar, revision])
  return <section aria-label={`${servicio ? 'Servicios' : 'Refacciones'} de la orden ${orden.id_orden}`}>
    <header><h3>{servicio ? 'Servicios realizados' : 'Piezas utilizadas y registros anteriores'}</h3>
      <button type="button" onClick={onCerrar}>Volver al resumen</button></header>
    <p>Los nuevos cargos se registran desde <strong>Ejecución</strong>, usando partidas autorizadas. Estos registros originales son de consulta; las correcciones y devoluciones se registran en el historial de Ejecución. No hay reembolsos.</p>
    <button type="button" disabled={cargando} onClick={() => { setError(''); setCargando(true); setRevision((n) => n + 1) }}>Actualizar cargos</button>
    {error && <p role="alert">{error}</p>}{cargando && <p>Cargando cargos…</p>}
    {!cargando && !error && !items.length && <p>No hay cargos registrados en esta sección.</p>}
    {!cargando && !error && items.length > 0 && <table>
      <thead><tr><th>Descripción</th><th>Origen</th><th>Histórica / revertida / neta</th><th>Precio unitario</th><th>Original / ajustes / neto</th></tr></thead>
      <tbody>{items.map((item) => <tr key={item.id_detalle || item.id_refaccion_orden}>
        <td>{item.descripcion}</td>
        <td>{item.ejecucion_id ? `Ejecución #${item.ejecucion_id} · Versión ${item.presupuesto_version} · Partida #${item.partida_id}`
          : 'Histórico: sin evidencia de vínculo con un presupuesto autorizado'}
          {!item.ejecucion_id && item.historial_compatibilidad?.length > 0 && <details><summary>Compatibilidad registrada anteriormente</summary>
            {item.historial_compatibilidad.map((entry) => <p key={entry.id_validacion}>{new Date(entry.fecha).toLocaleString('es-MX')} · {entry.evidencia.resultado.motivo} {entry.observacion}</p>)}
          </details>}
        </td>
        <td>{item.cantidad} / {item.cantidad_revertida} / {item.cantidad_neta}</td><td>{moneda.format(item.precio_unitario)}</td>
        <td>{moneda.format(item.subtotal)} / {moneda.format(item.importe_ajustado)} / {moneda.format(item.subtotal_neto)}</td>
      </tr>)}</tbody>
    </table>}
  </section>
}
