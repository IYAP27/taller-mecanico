import { useEffect, useState } from 'react'

const TARJETAS = [
  ['en_curso', 'Órdenes en curso', 'Pendientes o en proceso de reparación.'],
  ['listos_entrega', 'Vehículos listos para entregar', 'Órdenes terminadas o canceladas que cumplen las reglas de entrega.'],
]

export function AccesosInicio({ datos, cargando, onRecibir, onVerOrdenes }) {
  return <>
    <div className="inicio-recepcion">
      <button type="button" className="boton-primario" disabled={cargando || !datos?.recibir_vehiculo.permitido} onClick={onRecibir}>Recibir vehículo</button>
      {datos && !datos.recibir_vehiculo.permitido && <p>Para recibir vehículos necesitas permisos de consulta y registro de recepción.</p>}
    </div>
    <div className="inicio-tarjetas">
      {TARJETAS.map(([key, titulo, descripcion]) => {
        const dato = datos?.[key]
        return <div key={key}>
          <button type="button" className="inicio-tarjeta" disabled={cargando || !dato?.permitido}
            aria-label={`${titulo}${dato?.cantidad != null ? `: ${dato.cantidad}` : ''}. Ver órdenes`}
            onClick={() => onVerOrdenes(key)}>
            <span className="inicio-titulo-tarjeta">{titulo}</span>
            <strong className="inicio-cantidad">{dato?.cantidad ?? '—'}</strong>
            <span>{descripcion}</span>
            <span className="inicio-enlace">Ver órdenes →</span>
          </button>
          {dato && !dato.permitido && <p>{dato.motivo}</p>}
        </div>
      })}
    </div>
  </>
}

export default function Inicio({ solicitar, onRecibir, onVerOrdenes }) {
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState('')
  const [cargando, setCargando] = useState(true)
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    let activo = true
    solicitar('/api/inicio/')
      .then((data) => { if (activo) setDatos(data) })
      .catch((err) => { if (activo) setError(err.message) })
      .finally(() => { if (activo) setCargando(false) })
    return () => { activo = false }
  }, [solicitar, revision])
  function actualizar() {
    setDatos(null); setError(''); setCargando(true); setRevision((n) => n + 1)
  }
  return <section className="inicio-panel" aria-label="Accesos y resumen del taller">
    {cargando && <p role="status">Consultando órdenes…</p>}
    {error && <p role="alert">No se pudo actualizar Inicio. {error}</p>}
    <AccesosInicio datos={datos} cargando={cargando} onRecibir={onRecibir} onVerOrdenes={onVerOrdenes} />
    <p className="inicio-actualizar"><button type="button" disabled={cargando} onClick={actualizar}>{error ? 'Reintentar' : 'Actualizar conteos'}</button></p>
  </section>
}
