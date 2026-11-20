import ControlesListado from './ControlesListado'
import useListado from './useListado.js'
import DetalleOrden from './DetalleOrden'
import RecibirVehiculo from './RecibirVehiculo'
import { useEffect, useState } from 'react'
import FormularioRegistro from './FormularioRegistro'
import usePanelRegistro from './usePanelRegistro.js'

const ESTADOS = [
  'Pendiente',
  'En proceso',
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

export default function Ordenes({ solicitar, sesion, ordenInicial, vehiculoInicial, vistaInicial, recibirInicial, onQuitarFiltro }) {
  const panel = usePanelRegistro()
  const { referenciarDisparador } = panel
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
  const [mostrarRecepcion, setMostrarRecepcion] = useState(Boolean(recibirInicial && sesion?.permisos_recepcion?.crear))
  const [detalle, setDetalle] = useState(ordenInicial ? { orden: ordenInicial, inicial: ordenInicial.seccion || 'ubicacion' } : null)
  const permisos = sesion?.permisos_recepcion || { crear: false, consultar: false }
  const vinculada = idEdicion !== null && Boolean(ordenes.find((orden) => orden.id_orden === idEdicion)?.recepcion_id)

  const listado = useListado(ordenes, 'ordenes', `${vehiculoInicial?.id_vehiculo || ''}-${vistaInicial || ''}`)
  const [errorListado, setErrorListado] = useState('')

  useEffect(() => {
    let activo = true
    const params = new URLSearchParams()
    if (vehiculoInicial) params.set('id_vehiculo', vehiculoInicial.id_vehiculo)
    if (vistaInicial) params.set('vista', vistaInicial)

    Promise.all([
      solicitar(`/api/ordenestrabajo/${params.size ? `?${params}` : ''}`),
      solicitar('/api/vehiculos/'),
      solicitar('/api/mecanicos/'),
    ])
      .then(([listaOrdenes, listaVehiculos, listaMecanicos]) => {
        if (activo) setErrorListado('')
        if (!activo) return
        setOrdenes(listaOrdenes)
        setVehiculos(listaVehiculos)
        setMecanicos(listaMecanicos)
      })
      .catch((err) => {
        if (activo) setErrorListado(err.message)
      })
      .finally(() => {
        if (activo) setCargando(false)
      })

    return () => {
      activo = false
    }
  }, [solicitar, revision, vehiculoInicial, vistaInicial])

  function cambiar(evento) {
    const { name, value } = evento.target
    setDatos((actual) => ({ ...actual, [name]: value }))
  }

  function limpiarFormulario() {
    panel.cerrar()
    setIdEdicion(null)
    setDatos(formularioInicial())
  }

  function recargar() {
    setErrorListado('')
    setCargando(true)
    setRevision((actual) => actual + 1)
  }

  function editar(orden) {
    setMostrarRecepcion(false)
    panel.abrir()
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

      if (detalle?.orden.id_orden === orden.id_orden) setDetalle(null)

      recargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupado(false)
    }
  }

  const faltanCatalogos = vehiculos.length === 0

  function abrirPanel(tipo, orden) {
    setDetalle((actual) => ({ orden, inicial: tipo, apertura: (actual?.apertura || 0) + 1 }))
  }

  function nuevo() {
    limpiarFormulario(); setError(''); setMensaje(''); setMostrarRecepcion(false); panel.abrir()
  }

  function cancelarEdicion() { limpiarFormulario(); setError(''); setMensaje('') }

  return (
    <section>
      {vistaInicial && <div className="filtro-vehiculo">
        <h2>{vistaInicial === 'en_curso' ? 'Órdenes en curso' : 'Vehículos listos para entregar'}</h2>
        <p>{vistaInicial === 'en_curso' ? 'Pendientes o en proceso de reparación.' : 'Sin entrega registrada y con saldos y ubicación aptos para entregar. La API revalida al confirmar la entrega.'}</p>
        <button type="button" onClick={onQuitarFiltro}>Ver todas las órdenes</button>
      </div>}
      {vehiculoInicial && <div className="filtro-vehiculo">
        <h2>Órdenes de {vehiculoInicial.placas}</h2><p>{vehiculoInicial.vehiculo}</p>
        <button type="button" onClick={onQuitarFiltro}>Ver todas las órdenes</button>
      </div>}
      {error && !panel.abierto && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}
      {detalle && <DetalleOrden key={`${detalle.orden.id_orden}-${detalle.inicial}`} orden={detalle.orden}
        apertura={detalle.apertura} inicial={detalle.inicial} solicitar={solicitar} permisos={permisos} permisosCobros={sesion?.permisos_cobros} onActualizar={recargar} onCerrar={() => setDetalle(null)} />}

      <p>
        <button type="button" className="boton-primario" disabled={ocupado || cargando || !permisos.crear || mostrarRecepcion}
          onClick={() => { limpiarFormulario(); setMostrarRecepcion(true) }}>Recibir vehículo</button>
      </p>
      {!permisos.crear && <p>Para registrar recepciones, tu cuenta necesita los permisos del grupo Recepción.</p>}
      {mostrarRecepcion && (
        <RecibirVehiculo vehiculos={vehiculos} solicitar={solicitar}
          onVehiculoCreado={(nuevo) => setVehiculos((actual) => [...actual.filter((v) => v.id_vehiculo !== nuevo.id_vehiculo), nuevo])}
          onCerrar={() => setMostrarRecepcion(false)}
          onGuardada={(recepcion) => {
            setMostrarRecepcion(false)
            setMensaje(`Recepción ${recepcion.folio} y orden #${recepcion.id_orden} registradas.`)
            recargar()
            abrirPanel('recepcion', { id_orden: recepcion.id_orden })
          }} />
      )}

      {cargando && <p>Cargando datos…</p>}

      {!cargando && !errorListado && faltanCatalogos && (
        <p>
          Necesitas registrar al menos un vehículo para
          crear una orden.
        </p>
      )}

      {!mostrarRecepcion && <div className="acciones-formulario"><button type="button" ref={referenciarDisparador} aria-expanded={panel.abierto} aria-controls={panel.id}
        disabled={ocupado || cargando} onClick={nuevo}>Nueva orden</button></div>}
      <FormularioRegistro panel={panel} titulo={idEdicion === null ? 'Nueva orden' : `Editar orden #${idEdicion}`}>
        {error && <p role="alert">{error}</p>}
        <form onSubmit={guardar}>
          <fieldset disabled={ocupado || cargando || faltanCatalogos}>
            <legend className="solo-lectores">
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
              <label htmlFor="orden-estado">Estado abierto (para terminar o cancelar, usa Resumen)</label>
              <select
                id="orden-estado"
                name="estado"
                value={datos.estado}
                disabled={['Terminada', 'Cancelada'].includes(datos.estado)}
                onChange={cambiar}
                required
              >
                {[...new Set([...ESTADOS, datos.estado])].map((estado) => (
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

            <button type="button" onClick={cancelarEdicion} disabled={ocupado}>
              {idEdicion === null ? 'Cancelar' : 'Cancelar edición'}
            </button>
          </fieldset>
        </form>
      </FormularioRegistro>

      <ControlesListado listado={listado} cargando={cargando} ocupado={ocupado} error={errorListado} onActualizar={recargar} />

      {!cargando && !errorListado && !error && ordenes.length === 0 && (
        <p>{vistaInicial || vehiculoInicial ? 'No hay órdenes con este filtro.' : 'No hay órdenes registradas.'}</p>
      )}

      {!cargando && !errorListado && ordenes.length > 0 && (
        <table className="tabla-listado">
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
            {listado.registros.map((orden) => (
              <tr key={orden.id_orden}>
                <td>{orden.id_orden}</td>
                <td>{orden.fecha}</td>
                <td>{orden.vehiculo_placas}</td>
                <td>{orden.cliente_nombre}</td>
                <td>{orden.mecanico_nombre || 'Sin asignar'}</td>
                <td>{orden.motivo}</td>
                <td>{orden.estado}</td>
                <td>
                    <button type="button" disabled={ocupado || cargando}
                      onClick={() => abrirPanel('resumen', orden)}>Abrir detalle</button>

                    <button
                        type="button"
                        disabled={ocupado || cargando || ['Terminada', 'Cancelada'].includes(orden.estado)}
                        onClick={() => editar(orden)}
                    >
                        Editar
                    </button>{' '}

                    <button
                        type="button"
                        disabled={ocupado || cargando || ['Terminada', 'Cancelada'].includes(orden.estado)}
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
    </section>
  )
}
