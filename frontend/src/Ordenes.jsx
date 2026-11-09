import DiagnosticosOrden from './DiagnosticosOrden'
import RecibirVehiculo from './RecibirVehiculo'
import RecepcionOrden from './RecepcionOrden'
import UbicacionOrden from './UbicacionOrden'
import PagosOrden from './PagosOrden'
import ResumenOrden from './ResumenOrden'
import RefaccionesOrden from './RefaccionesOrden'
import ServiciosOrden from './ServiciosOrden'
import { useEffect, useState } from 'react'

const ESTADOS = [
  'Pendiente',
  'En proceso',
  'Terminada',
  'Cancelada',
]

function formularioInicial() {
  const hoy = new Date()
  const fecha = [
    hoy.getFullYear(),
    String(hoy.getMonth() + 1).padStart(2, '0'),
    String(hoy.getDate()).padStart(2, '0'),
  ].join('-')

  return {
    id_vehiculo: '',
    id_mecanico: '',
    fecha,
    motivo: '',
    estado: 'Pendiente',
  }
}

export default function Ordenes({ solicitar, sesion, ordenInicial }) {
  const [ordenes, setOrdenes] = useState([])
  const [vehiculos, setVehiculos] = useState([])
  const [mecanicos, setMecanicos] = useState([])
  const [datos, setDatos] = useState(formularioInicial)
  const [idEdicion, setIdEdicion] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)
  const [ordenServicios, setOrdenServicios] = useState(null)
  const [ordenRefacciones, setOrdenRefacciones] = useState(null)
  const [ordenResumen, setOrdenResumen] = useState(null)
  const [ordenPagos, setOrdenPagos] = useState(null)
  const [ordenDiagnosticos, setOrdenDiagnosticos] = useState(null)
  const [mostrarRecepcion, setMostrarRecepcion] = useState(false)
  const [ordenRecepcion, setOrdenRecepcion] = useState(null)
  const [ordenUbicacion, setOrdenUbicacion] = useState(ordenInicial || null)
  const permisos = sesion?.permisos_recepcion || { crear: false, consultar: false }
  const vinculada = idEdicion !== null && Boolean(ordenes.find((orden) => orden.id_orden === idEdicion)?.recepcion_id)

  useEffect(() => {
    let activo = true

    Promise.all([
      solicitar('/api/ordenestrabajo/'),
      solicitar('/api/vehiculos/'),
      solicitar('/api/mecanicos/'),
    ])
      .then(([listaOrdenes, listaVehiculos, listaMecanicos]) => {
        if (!activo) return
        setOrdenes(listaOrdenes)
        setVehiculos(listaVehiculos)
        setMecanicos(listaMecanicos)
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
  }, [solicitar, revision])

  function cambiar(evento) {
    const { name, value } = evento.target
    setDatos((actual) => ({ ...actual, [name]: value }))
  }

  function limpiarFormulario() {
    setIdEdicion(null)
    setDatos(formularioInicial())
  }

  function recargar() {
    setCargando(true)
    setRevision((actual) => actual + 1)
  }

  function editar(orden) {
    setError('')
    setMensaje('')
    setIdEdicion(orden.id_orden)
    setDatos({
      id_vehiculo: String(orden.id_vehiculo),
      id_mecanico: orden.id_mecanico == null ? '' : String(orden.id_mecanico),
      fecha: orden.fecha,
      motivo: orden.motivo,
      estado: orden.estado,
    })
  }

  async function guardar(evento) {
    evento.preventDefault()
    if (ocupado || cargando) return

    setError('')
    setMensaje('')

    if (!datos.motivo.trim()) {
      setError('Escribe el motivo de la orden.')
      return
    }

    setOcupado(true)

    try {
      const sesion = await solicitar('/api/auth/sesion/')
      const editando = idEdicion !== null

      await solicitar(
        editando
          ? `/api/ordenestrabajo/${idEdicion}/`
          : '/api/ordenestrabajo/',
        {
          method: editando ? 'PUT' : 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': sesion.csrfToken,
          },
          body: JSON.stringify({
            ...datos,
            id_vehiculo: Number(datos.id_vehiculo),
            id_mecanico: datos.id_mecanico === '' ? null : Number(datos.id_mecanico),
            motivo: datos.motivo.trim(),
          }),
        },
      )

      limpiarFormulario()
      setMensaje(editando ? 'Orden actualizada.' : 'Orden registrada.')
      recargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupado(false)
    }
  }

  async function eliminar(orden) {
    if (ocupado || cargando) return

    const confirmado = window.confirm(
      `¿Eliminar la orden #${orden.id_orden} del vehículo ${orden.vehiculo_placas}?`,
    )
    if (!confirmado) return

    setError('')
    setMensaje('')
    setOcupado(true)

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      await solicitar(`/api/ordenestrabajo/${orden.id_orden}/`, {
        method: 'DELETE',
        headers: {
          'X-CSRFToken': sesion.csrfToken,
        },
      })

      if (idEdicion === orden.id_orden) limpiarFormulario()
      setMensaje('Orden eliminada.')

      if (ordenServicios?.id_orden === orden.id_orden) {
        setOrdenServicios(null)
      }
      
      if (ordenRefacciones?.id_orden === orden.id_orden) {
        setOrdenRefacciones(null)
      }

      if (ordenResumen?.id_orden === orden.id_orden) {
        setOrdenResumen(null)
      }

      if (ordenPagos?.id_orden === orden.id_orden) {
        setOrdenPagos(null)
      }
      
      if (ordenDiagnosticos?.id_orden === orden.id_orden) {
        setOrdenDiagnosticos(null)
      }

      recargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupado(false)
    }
  }

  const faltanCatalogos = vehiculos.length === 0

  function abrirPanel(tipo, orden) {
  setOrdenServicios(tipo === 'servicios' ? orden : null)
  setOrdenRefacciones(tipo === 'refacciones' ? orden : null)
  setOrdenPagos(tipo === 'pagos' ? orden : null)
  setOrdenResumen(tipo === 'resumen' ? orden : null)
  setOrdenDiagnosticos(tipo === 'diagnosticos' ? orden : null)
  setOrdenRecepcion(tipo === 'recepcion' ? orden : null)
  setOrdenUbicacion(tipo === 'ubicacion' ? orden : null)
  }

  return (
    <section>
      <h2>Órdenes de trabajo</h2>

      {error && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}
      {ordenUbicacion && permisos.consultar && <UbicacionOrden key={ordenUbicacion.id_orden} orden={ordenUbicacion}
        solicitar={solicitar} permisos={permisos} onCerrar={() => setOrdenUbicacion(null)} />}

      <p>
        <button type="button" disabled={ocupado || cargando || faltanCatalogos || !permisos.crear || mostrarRecepcion}
          onClick={() => setMostrarRecepcion(true)}>Recibir vehículo</button>
      </p>
      {!permisos.crear && <p>Para registrar recepciones, tu cuenta necesita los permisos del grupo Recepción.</p>}
      {mostrarRecepcion && (
        <RecibirVehiculo vehiculos={vehiculos} solicitar={solicitar}
          onCerrar={() => setMostrarRecepcion(false)}
          onGuardada={(recepcion) => {
            setMostrarRecepcion(false)
            setMensaje(`Recepción ${recepcion.folio} y orden #${recepcion.id_orden} registradas.`)
            recargar()
            abrirPanel('recepcion', { id_orden: recepcion.id_orden })
          }} />
      )}

      {cargando && <p>Cargando datos…</p>}

      {!cargando && faltanCatalogos && (
        <p>
          Necesitas registrar al menos un vehículo para
          crear una orden.
        </p>
      )}

      <form onSubmit={guardar}>
        <fieldset disabled={ocupado || cargando || faltanCatalogos}>
          <legend>
            {idEdicion === null ? 'Nueva orden' : `Editar orden #${idEdicion}`}
          </legend>

          <p>
            <label htmlFor="orden-vehiculo">Vehículo</label>
            <select
              id="orden-vehiculo"
              name="id_vehiculo"
              value={datos.id_vehiculo}
              onChange={cambiar}
              disabled={vinculada}
              required
            >
              <option value="">Selecciona un vehículo</option>
              {vehiculos.map((vehiculo) => (
                <option
                  key={vehiculo.id_vehiculo}
                  value={vehiculo.id_vehiculo}
                >
                  {vehiculo.placas} — {vehiculo.cliente_nombre}
                </option>
              ))}
            </select>
          </p>

          <p>
            <label htmlFor="orden-mecanico">Mecánico</label>
            <select
              id="orden-mecanico"
              name="id_mecanico"
              value={datos.id_mecanico}
              onChange={cambiar}
            >
              <option value="">Sin asignar (opcional)</option>
              {mecanicos.map((mecanico) => (
                <option
                  key={mecanico.id_mecanico}
                  value={mecanico.id_mecanico}
                >
                  {mecanico.nombre} — ID {mecanico.id_mecanico}
                </option>
              ))}
            </select>
          </p>

          <p>
            <label htmlFor="orden-fecha">Fecha</label>
            <input
              id="orden-fecha"
              name="fecha"
              type="date"
              value={datos.fecha}
              onChange={cambiar}
              required
            />
          </p>

          <p>
            <label htmlFor="orden-motivo">Motivo</label>
            <input
              id="orden-motivo"
              name="motivo"
              value={datos.motivo}
              onChange={cambiar}
              maxLength={200}
              readOnly={vinculada}
              required
            />
          </p>

          <p>
            <label htmlFor="orden-estado">Estado</label>
            <select
              id="orden-estado"
              name="estado"
              value={datos.estado}
              onChange={cambiar}
              required
            >
              {ESTADOS.map((estado) => (
                <option key={estado} value={estado}>
                  {estado}
                </option>
              ))}
            </select>
          </p>

          <button type="submit">
            {ocupado
              ? 'Procesando…'
              : idEdicion === null
                ? 'Registrar'
                : 'Guardar cambios'}
          </button>

          {idEdicion !== null && (
            <button
              type="button"
              onClick={() => {
                limpiarFormulario()
                setError('')
                setMensaje('')
              }}
            >
              Cancelar edición
            </button>
          )}
        </fieldset>
      </form>

      {!cargando && ordenes.length === 0 && (
        <p>No hay órdenes registradas.</p>
      )}

      {ordenes.length > 0 && (
        <table>
          <thead>
            <tr>
              <th scope="col">ID</th>
              <th scope="col">Fecha</th>
              <th scope="col">Placas</th>
              <th scope="col">Cliente</th>
              <th scope="col">Mecánico</th>
              <th scope="col">Motivo</th>
              <th scope="col">Estado</th>
              <th scope="col">Acciones</th>
            </tr>
          </thead>
          <tbody>
            {ordenes.map((orden) => (
              <tr key={orden.id_orden}>
                <td>{orden.id_orden}</td>
                <td>{orden.fecha}</td>
                <td>{orden.vehiculo_placas}</td>
                <td>{orden.cliente_nombre}</td>
                <td>{orden.mecanico_nombre || 'Sin asignar'}</td>
                <td>{orden.motivo}</td>
                <td>{orden.estado}</td>
                <td>
                    {permisos.consultar && <button type="button" disabled={ocupado || cargando}
                      onClick={() => abrirPanel('ubicacion', orden)}>Ver ubicación e historial</button>}
                    {permisos.consultar && <button type="button" disabled={ocupado || cargando}
                      onClick={() => abrirPanel('recepcion', orden)}>Ver recepción</button>}
                   {[
                      ['servicios', 'Ver servicios'],
                      ['refacciones', 'Ver refacciones'],
                      ['pagos', 'Ver pagos'],
                      ['resumen', 'Ver resumen'],
                      ['diagnosticos', 'Ver diagnósticos'],
                    ].map(([tipo, etiqueta]) => (
                      <button
                        key={tipo}
                        type="button"
                        disabled={ocupado || cargando}
                        onClick={() => abrirPanel(tipo, orden)}
                      >
                        {etiqueta}
                      </button>
                    ))}

                    <button
                        type="button"
                        disabled={ocupado || cargando}
                        onClick={() => editar(orden)}
                    >
                        Editar
                    </button>{' '}

                    <button
                        type="button"
                        disabled={ocupado || cargando}
                        onClick={() => eliminar(orden)}
                    >
                        Eliminar
                    </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {ordenServicios && (
        <ServiciosOrden
            key={ordenServicios.id_orden}
            orden={ordenServicios}
            solicitar={solicitar}
            onCerrar={() => setOrdenServicios(null)}
        />
     )}

     {ordenRefacciones && (
        <RefaccionesOrden
            key={ordenRefacciones.id_orden}
            orden={ordenRefacciones}
            solicitar={solicitar}
            onCerrar={() => setOrdenRefacciones(null)}
        />
     )}

     {ordenResumen && (
        <ResumenOrden
            key={ordenResumen.id_orden}
            orden={ordenResumen}
            solicitar={solicitar}
            onCerrar={() => setOrdenResumen(null)}
        />
     )}

     {ordenPagos && (
        <PagosOrden
          key={ordenPagos.id_orden}
          orden={ordenPagos}
          solicitar={solicitar}
          onCerrar={() => setOrdenPagos(null)}
        />
      )}

      {ordenDiagnosticos && (
        <DiagnosticosOrden
          key={ordenDiagnosticos.id_orden}
          orden={ordenDiagnosticos}
          solicitar={solicitar}
          onCerrar={() => setOrdenDiagnosticos(null)}
        />
      )}

      {ordenRecepcion && <RecepcionOrden key={ordenRecepcion.id_orden} orden={ordenRecepcion}
        solicitar={solicitar} permisos={permisos} onCerrar={() => setOrdenRecepcion(null)} />}

    </section>
  )
}
