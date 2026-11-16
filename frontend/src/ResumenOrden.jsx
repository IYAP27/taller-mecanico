import { useEffect, useState } from 'react'
import CicloOrden from './CicloOrden'
import AccesosRevisionOrden from './AccesosRevisionOrden'
import { accionPrincipalOrden } from './accionPrincipalOrden'

const moneda = new Intl.NumberFormat('es-MX', {
  style: 'currency',
  currency: 'MXN',
})

export default function ResumenOrden({ orden, solicitar, permisos, onCerrar, onIrA, onCambioOrden, revisionOrden, permisosCobros }) {
  const [resumen, setResumen] = useState(null)
  const [ciclo, setCiclo] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    let activo = true

    solicitar(permisos?.consultar ? `/api/ciclo-ordenes/?id_orden=${orden.id_orden}` : `/api/ordenestrabajo/${orden.id_orden}/resumen/`)
      .then((datos) => {
        if (activo) { setResumen(permisos?.consultar ? datos.resumen : datos); setCiclo(permisos?.consultar ? datos : null) }
      })
      .catch((err) => {
        if (activo) setError(err.message)
      })
      .finally(() => {
        if (activo) setCargando(false)
      })

    return () => {
      activo = false
    }
  }, [solicitar, orden.id_orden, revision, permisos?.consultar, revisionOrden])

  function actualizar() {
    setError('')
    setCargando(true)
    setRevision((actual) => actual + 1)
  }

  async function actualizarCiclo() {
    const datos = await solicitar(`/api/ciclo-ordenes/?id_orden=${orden.id_orden}`)
    setCiclo(datos); setResumen(datos.resumen)
    onCambioOrden?.()
  }

  const accion = resumen ? accionPrincipalOrden({ orden, resumen, ciclo, permisos, permisosCobros }) : null

  const conceptos = resumen
    ? [
        ['Cargos originales', resumen.total_bruto],
        ['Reducciones por ajustes', resumen.total_ajustes],
        ['Servicios netos', resumen.total_servicios],
        ['Refacciones netas', resumen.total_refacciones],
        ['Total neto de la orden', resumen.total_orden],
        ['Pagos originales', resumen.pagos_recibidos],
        ['Registros anulados', resumen.total_anulado],
        ['Reembolsos registrados', resumen.total_reembolsado],
        ['Cobrado neto', resumen.cobrado_neto],
        ['Saldo pendiente', resumen.saldo_pendiente],
        ['Saldo a favor', resumen.saldo_a_favor],
      ]
    : []

  return (
    <section aria-label={`Resumen de la orden ${orden.id_orden}`}>
      <header>
        <h3>
          Resumen de la orden #{orden.id_orden}
          {' — '}{orden.vehiculo_placas}
        </h3>

        <button type="button" onClick={onCerrar}>
          Cerrar resumen
        </button>
      </header>

      <button
        type="button"
        onClick={actualizar}
        disabled={cargando}
      >
        {cargando ? 'Actualizando…' : 'Actualizar resumen'}
      </button>

      {error && <p role="alert">{error}</p>}

      <div aria-busy={cargando}>
        {cargando && <p role="status">Consultando importes…</p>}

        {!cargando && !error && resumen && (
          <table>
            <thead>
              <tr>
                <th scope="col">Concepto</th>
                <th scope="col">Importe</th>
              </tr>
            </thead>

            <tbody>
              {conceptos.map(([concepto, importe]) => (
                <tr key={concepto}>
                  <th scope="row">{concepto}</th>
                  <td>{moneda.format(importe)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {!cargando && !error && resumen && <AccesosRevisionOrden permisos={permisos} permisosCobros={permisosCobros} onIrA={onIrA} destacarCobros={accion === 'cobros'} />}
      {!cargando && !error && ciclo && <CicloOrden datos={ciclo} solicitar={solicitar} onActualizado={actualizarCiclo} accionPrincipal={accion} />}
      {!permisos?.consultar && <p>Para consultar y operar cierre, cancelación o entrega se requieren los permisos existentes de recepción.</p>}
      {resumen?.saldo_favor_pendiente_resolver && !error && <p role="status" className="presupuesto-aviso">
        Saldo a favor pendiente de resolver desde Cobros con permiso financiero. La reducción del cargo no registra automáticamente un reembolso.
      </p>}
      <p>
        Los importes se consultan al abrir este panel.
        Si modificas los servicios o las refacciones,
        pulsa Actualizar resumen.
      </p>
    </section>
  )
}