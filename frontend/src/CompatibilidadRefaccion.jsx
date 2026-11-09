import { CLASIFICACIONES, NOTA_UNIVERSAL } from './compatibilidad'

export default function CompatibilidadRefaccion({ refaccion }) {
  return <div className="compatibilidad-resumen">
    <strong>{CLASIFICACIONES[refaccion.clasificacion] ?? 'Sin clasificar'}</strong>
    {refaccion.clasificacion === 'universal' ? <p>{NOTA_UNIVERSAL}</p>
      : refaccion.clasificacion === 'especifica' && refaccion.aplicaciones?.length > 0
        ? <ul>{refaccion.aplicaciones.map((app, index) => <li key={app.id_aplicacion ?? index}>
          {app.marca} {app.modelo} · {app.anio_inicial}–{app.anio_final}
          {' · '}{app.motorizacion || 'Sin restricción de motorización declarada'}
        </li>)}</ul>
        : <p>Compatibilidad por verificar.</p>}
  </div>
}
