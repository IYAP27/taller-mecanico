import ControlesListado from './ControlesListado'
import useListado from './useListado.js'
import { useEffect, useState } from 'react'
import FormularioRegistro from './FormularioRegistro'
import usePanelRegistro from './usePanelRegistro.js'

const VACIO = { nombre: '', descripcion: '', capacidad: '1', activo: true }

export function VehiculosPresentes({ vehiculos, onAbrirOrden }) {
  if (vehiculos.length === 0) return <p>No hay vehículos registrados en este espacio.</p>
  return (
    <table className="tabla-listado">
      <thead><tr><th>Placas</th><th>Orden</th><th>Cliente</th><th>Mecánico</th><th>Reparación</th><th>Acciones</th></tr></thead>
      <tbody>{vehiculos.map((item) => <tr key={item.id_orden}>
        <td>{item.placas}</td><td>#{item.id_orden}</td><td>{item.cliente_nombre}</td>
        <td>{item.mecanico_nombre || 'Sin asignar'}</td><td>{item.estado}</td>
        <td><button type="button" onClick={() => onAbrirOrden(item)}>Abrir orden</button></td>
      </tr>)}</tbody>
    </table>
  )
}

export default function AreasTaller({ solicitar, sesion, onAbrirOrden }) {
  const panel = usePanelRegistro()
  const { referenciarDisparador } = panel
  const [areas, setAreas] = useState([])
  const [sinArea, setSinArea] = useState([])
  const [carga, setCarga] = useState({ estado: 'cargando', error: '' })
  const [revision, setRevision] = useState(0)
  const [datos, setDatos] = useState({ ...VACIO })
  const [id, setId] = useState(null)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const editarPermitido = Boolean(sesion?.permisos_recepcion?.crear)
  const areaEditada = areas.find((item) => item.id_area === id)

  const listado = useListado(areas, 'areas')
  const presentes = useListado(sinArea, 'presentes')

  useEffect(() => {
    let activo = true
    solicitar('/api/areas/tablero/')
      .then(({ areas: lista, sin_asignar: presentes }) => {
        if (!activo) return
        setAreas(lista)
        setSinArea(presentes)
        setCarga({ estado: 'correcta', error: '' })
      })
      .catch((err) => { if (activo) setCarga({ estado: 'error', error: err.message }) })
    return () => { activo = false }
  }, [solicitar, revision])

  function recargar() {
    setCarga({ estado: 'cargando', error: '' })
    setRevision((actual) => actual + 1)
  }

  function limpiar() { setId(null); setDatos({ ...VACIO }); panel.cerrar() }

  function nuevo() {
    limpiar(); setError(''); setMensaje(''); panel.abrir()
  }

  function cancelar() { limpiar(); setError(''); setMensaje('') }

  function editar(area) {
    panel.abrir()
    setId(area.id_area)
    setDatos({ nombre: area.nombre, descripcion: area.descripcion, capacidad: String(area.capacidad), activo: area.activo })
    setError('')
    setMensaje('')
  }

  async function enviar(url, method, data) {
    const session = await solicitar('/api/auth/sesion/')
    return solicitar(url, { method, headers: { 'Content-Type': 'application/json', 'X-CSRFToken': session.csrfToken }, body: JSON.stringify(data) })
  }

  async function guardar(evento) {
    evento.preventDefault()
    if (ocupado) return
    setOcupado(true); setError(''); setMensaje('')
    try {
      await enviar(id === null ? '/api/areas/' : `/api/areas/${id}/`, id === null ? 'POST' : 'PATCH', {
        ...datos, nombre: datos.nombre.trim(), descripcion: datos.descripcion.trim(), capacidad: Number(datos.capacidad),
      })
      setMensaje(id === null ? 'Área creada.' : 'Área actualizada.')
      limpiar(); recargar()
    } catch (err) { setError(err.message) }
    finally { setOcupado(false) }
  }

  async function cambiarActividad(area) {
    if (ocupado) return
    setOcupado(true); setError(''); setMensaje('')
    try {
      await enviar(`/api/areas/${area.id_area}/`, 'PATCH', { activo: !area.activo })
      setMensaje(area.activo ? 'Área desactivada.' : 'Área activada.')
      if (id === area.id_area) limpiar()
      recargar()
    } catch (err) { setError(err.message) }
    finally { setOcupado(false) }
  }

  return (
    <section>
      <p>Configura los espacios reales del taller. La ocupación física no depende del estado de reparación.</p>
      {error && !panel.abierto && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}
      {editarPermitido && (
        <>
        <div className="acciones-formulario"><button type="button" ref={referenciarDisparador} aria-expanded={panel.abierto} aria-controls={panel.id}
          disabled={ocupado || carga.estado !== 'correcta'} onClick={nuevo}>Nueva área</button></div>
        <FormularioRegistro panel={panel} titulo={id === null ? 'Nueva área' : `Editar área ${id}`}>
          {error && <p role="alert">{error}</p>}
          <form onSubmit={guardar}>
            <fieldset disabled={ocupado || carga.estado !== 'correcta'}>
              <legend className="solo-lectores">{id === null ? 'Nueva área' : 'Editar área'}</legend>
              <p><label htmlFor="area-nombre">Nombre único</label><input id="area-nombre" value={datos.nombre} maxLength={100} required onChange={(e) => setDatos({ ...datos, nombre: e.target.value })} /></p>
              <p><label htmlFor="area-descripcion">Descripción (opcional)</label><textarea id="area-descripcion" value={datos.descripcion} maxLength={1000} rows={2} onChange={(e) => setDatos({ ...datos, descripcion: e.target.value })} /></p>
              <p><label htmlFor="area-capacidad">Capacidad de vehículos</label><input id="area-capacidad" type="number" min={Math.max(1, areaEditada?.ocupacion || 0)} max={2147483647} step={1} value={datos.capacidad} required onChange={(e) => setDatos({ ...datos, capacidad: e.target.value })} /></p>
              <p className="area-activo"><label htmlFor="area-activa"><input id="area-activa" type="checkbox" checked={datos.activo} disabled={Boolean(areaEditada?.ocupacion)} onChange={(e) => setDatos({ ...datos, activo: e.target.checked })} />Activa</label>{Boolean(areaEditada?.ocupacion) && <span>El área debe estar vacía para desactivarla.</span>}</p>
              <button type="submit">{ocupado ? 'Guardando…' : id === null ? 'Crear área' : 'Guardar cambios'}</button>
              <button type="button" onClick={cancelar} disabled={ocupado}>{id === null ? 'Cancelar' : 'Cancelar edición'}</button>
            </fieldset>
          </form>
        </FormularioRegistro>
        </>
      )}
      <ControlesListado listado={listado} cargando={carga.estado === 'cargando'} ocupado={ocupado} error={carga.error} onActualizar={recargar} />
      {carga.estado === 'cargando' && <p>Cargando áreas y vehículos…</p>}
      {carga.estado === 'error' && <><p role="alert">No se pudieron consultar las áreas. {carga.error}</p><button type="button" onClick={recargar}>Reintentar</button></>}
      {carga.estado === 'correcta' && <>
        {areas.length > 0 && <h2>Ocupación por área</h2>}

        {areas.length === 0 && <p>No hay áreas configuradas. Crea las que correspondan a la distribución real del taller.</p>}
        <div className="areas-lista">
          {listado.registros.map((area) => <section key={area.id_area} className="area-tarjeta">
            <h3>{area.nombre} · {area.activo ? 'Activa' : 'Inactiva'}</h3>
            {area.descripcion && <p>{area.descripcion}</p>}
            <dl className="area-cifras"><div><dt>Capacidad</dt><dd>{area.capacidad}</dd></div><div><dt>Ocupación</dt><dd>{area.ocupacion}</dd></div><div><dt>Disponibles</dt><dd>{area.disponibles}</dd></div></dl>
            {editarPermitido && <p className="recepcion-acciones">
              <button type="button" disabled={ocupado} onClick={() => editar(area)}>Editar área</button>
              <button type="button" disabled={ocupado || (area.activo && area.ocupacion > 0)} onClick={() => cambiarActividad(area)}>{area.activo ? 'Desactivar' : 'Activar'}</button>
            </p>}
            {area.ocupacion > 0 && <p>Para desactivar el área, mueve los vehículos o registra su salida física.</p>}
            <VehiculosPresentes vehiculos={area.vehiculos} onAbrirOrden={onAbrirOrden} />
          </section>)}
        </div>
        <section><h3>Vehículos ingresados sin área asignada</h3><p>Solo se muestran presencias registradas. Las órdenes anteriores sin movimientos no se suponen presentes.</p><ControlesListado listado={presentes} cargando={carga.estado === 'cargando'} ocupado={ocupado} error={carga.error} onActualizar={recargar} /><VehiculosPresentes vehiculos={presentes.registros} onAbrirOrden={onAbrirOrden} /></section>
      </>}
    </section>
  )
}
