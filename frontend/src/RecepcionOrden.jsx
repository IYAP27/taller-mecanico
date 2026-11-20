import { useEffect, useState } from 'react'
import UbicacionOrden from './UbicacionOrden'

export default function RecepcionOrden({ orden, solicitar, permisos, onCerrar, mostrarUbicacion = true }) {
  const [carga, setCarga] = useState({ estado: 'cargando', dato: null, error: '' })
  const [erroresFotos, setErroresFotos] = useState({})

  useEffect(() => {
    let activo = true
    solicitar(`/api/ordenestrabajo/${orden.id_orden}/recepcion/`)
      .then((data) => { if (activo) setCarga({ estado: 'correcta', dato: data.recepcion, error: '' }) })
      .catch((err) => { if (activo) setCarga({ estado: 'error', dato: null, error: err.message }) })
    return () => { activo = false }
  }, [orden.id_orden, solicitar])

  const recepcion = carga.dato
  return (
    <section aria-labelledby="detalle-recepcion">
      <h2 id="detalle-recepcion">Recepción de la orden #{orden.id_orden}</h2>
      <button type="button" onClick={onCerrar}>Cerrar recepción</button>
      {carga.estado === 'cargando' && <p>Cargando recepción…</p>}
      {carga.estado === 'error' && <p role="alert">{carga.error}</p>}
      {carga.estado === 'correcta' && !recepcion && <p>Esta orden no tiene una recepción registrada.</p>}
      {recepcion && (
        <>
          <dl className="recepcion-datos">
            {[
              ['Cita vinculada', recepcion.cita_folio || 'Recepción directa sin cita'], ['Folio', recepcion.folio], ['Vehículo', recepcion.vehiculo_placas],
              ['Cliente', recepcion.cliente_nombre],
              ['Ingreso (Ciudad de México)', new Intl.DateTimeFormat('es-MX', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/Mexico_City' }).format(new Date(recepcion.fecha_ingreso))],
              ['Recibió', recepcion.usuario_nombre], ['Entregó', recepcion.entregado_por],
              ['Kilometraje', Number(recepcion.kilometraje).toLocaleString('es-MX')],
              ['Combustible', ({ vacio: 'Vacío', lleno: 'Lleno' })[recepcion.combustible] || recepcion.combustible],
              ['Motivo de ingreso', recepcion.motivo], ['Daños visibles', recepcion.danos_visibles || 'Sin daños registrados'],
              ['Observaciones', recepcion.observaciones || 'Sin observaciones'],
              ['Pertenencias y accesorios', recepcion.pertenencias || 'Sin pertenencias registradas'],
            ].map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
          </dl>
          <h3>Fotografías</h3>
          {recepcion.fotos.length === 0 ? <p>No se adjuntaron fotografías.</p> : (
            <div className="recepcion-fotos">
              {recepcion.fotos.map((foto, index) => (
                <figure key={foto.id_foto} className="recepcion-foto">
                  {erroresFotos[foto.id_foto]
                    ? <p role="alert">No se pudo consultar la foto {index + 1}. Verifica tu sesión o informa al administrador.</p>
                    : <img src={foto.contenido_url} loading="lazy" alt={foto.descripcion || `Foto de recepción ${index + 1}`} onError={() => setErroresFotos((actual) => ({ ...actual, [foto.id_foto]: true }))} />}
                  <figcaption>{foto.descripcion || `Foto ${index + 1}`}</figcaption>
                </figure>
              ))}
            </div>
          )}
        </>
      )}
      {mostrarUbicacion && carga.estado === 'correcta' && <UbicacionOrden orden={orden} solicitar={solicitar} permisos={permisos} />}
    </section>
  )
}
