import SeleccionClienteVehiculo from './SeleccionClienteVehiculo'
import Clientes from './Clientes'
import { useEffect, useRef, useState } from 'react'
import Vehiculos from './Vehiculos'
import useEnfocarPanel from './useEnfocarPanel.js'

const INICIAL = {
  id_vehiculo: '', id_area: '', entregado_por: '', motivo: '', kilometraje: '', combustible: '',
  danos_visibles: '', observaciones: '', pertenencias: '',
}

export default function RecibirVehiculo({ vehiculos, solicitar, onCerrar, onGuardada, onVehiculoCreado, cita = null }) {
  const encabezado = useEnfocarPanel('recepcion')
  const [cliente, setCliente] = useState(cita ? String(vehiculos.find(v => v.id_vehiculo === cita.id_vehiculo)?.id_cliente || '') : '')
  const [clientesNuevos, setClientesNuevos] = useState([])
  const [mostrarCliente, setMostrarCliente] = useState(false)
  const [mostrarVehiculo, setMostrarVehiculo] = useState(false)
  const [vehiculosNuevos, setVehiculosNuevos] = useState([])
  const [mensaje, setMensaje] = useState('')
  const [datos, setDatos] = useState({ ...INICIAL, id_vehiculo: cita ? String(cita.id_vehiculo) : '' })
  const claveCita = useRef(crypto.randomUUID())
  const [fotos, setFotos] = useState([])
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [areas, setAreas] = useState([])
  const [cargaAreas, setCargaAreas] = useState({ estado: 'cargando', error: '' })
  const [revisionAreas, setRevisionAreas] = useState(0)
  const urls = useRef(new Set())
  const selectorVehiculo = useRef(null)
  const listaVehiculos = [...new Map([...vehiculos, ...vehiculosNuevos].map((v) => [v.id_vehiculo, v])).values()]


  useEffect(() => {
    const activas = urls.current
    return () => { activas.forEach((url) => URL.revokeObjectURL(url)) }
  }, [])

  useEffect(() => {
    let activo = true
    solicitar('/api/areas/?activas=1')
      .then((lista) => { if (activo) { setAreas(lista); setCargaAreas({ estado: 'correcta', error: '' }) } })
      .catch((err) => { if (activo) setCargaAreas({ estado: 'error', error: err.message }) })
    return () => { activo = false }
  }, [solicitar, revisionAreas])

  function cambiar(evento) {
    const { name, value } = evento.target
    setDatos((actual) => ({ ...actual, [name]: value }))
  }

  function actualizarAreas() {
    setCargaAreas({ estado: 'cargando', error: '' })
    setRevisionAreas((n) => n + 1)
  }

  function seleccionarFotos(evento) {
    const seleccion = Array.from(evento.target.files)
    evento.target.value = ''
    setError('')
    if (fotos.length + seleccion.length > 10) {
      setError('Selecciona como máximo 10 fotografías en total.')
      return
    }
    if (seleccion.some((file) => file.size > 5 * 1024 * 1024 || !['image/jpeg', 'image/png', 'image/webp'].includes(file.type))) {
      setError('Usa JPEG, PNG o WebP de hasta 5 MB por fotografía.')
      return
    }
    const nuevas = seleccion.map((file) => {
      const url = URL.createObjectURL(file)
      urls.current.add(url)
      return { id: crypto.randomUUID(), file, url, descripcion: '' }
    })
    setFotos((actual) => [...actual, ...nuevas])
  }

  function quitarFoto(foto) {
    URL.revokeObjectURL(foto.url)
    urls.current.delete(foto.url)
    setFotos((actual) => actual.filter((item) => item.id !== foto.id))
  }

  async function guardar(evento) {
    evento.preventDefault()
    if (ocupado) return
    setError('')
    setOcupado(true)
    try {
      const sesion = await solicitar('/api/auth/sesion/')
      const body = new FormData()
      if (cliente) body.append('id_cliente', cliente)
      Object.entries(datos).forEach(([campo, value]) => {
        if (campo !== 'id_area' || value !== '') body.append(campo, value.trim())
      })
      if (cita) { body.append('id_cita', cita.id_cita); body.append('clave_operacion', claveCita.current) }
      fotos.forEach((foto) => body.append('fotos', foto.file))
      body.append('fotos_descripciones', JSON.stringify(fotos.map((foto) => foto.descripcion.trim())))
      const recepcion = await solicitar('/api/recepciones/', {
        method: 'POST', headers: { 'X-CSRFToken': sesion.csrfToken }, body,
      })
      onGuardada(recepcion)
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupado(false)
    }
  }

  return (
    <section aria-labelledby="titulo-recepcion">
      <div hidden={mostrarVehiculo || mostrarCliente}>
      <h2 id="titulo-recepcion" ref={encabezado} tabIndex={-1} className="destino-panel">Recibir vehículo</h2>
      {cita && <p className="presupuesto-aviso">Cita {cita.folio} · {cita.cliente_nombre} · {cita.vehiculo_placas}<br />Motivo agendado: {cita.motivo}. Documenta el motivo real de ingreso abajo.</p>}
      <p>Se creará una orden pendiente. Puedes asignar el mecánico después.</p>
      {!cita && <div className="acciones-formulario"><button type="button" disabled={ocupado} onClick={() => setMostrarVehiculo(true)}>Registrar vehículo</button><button type="button" disabled={ocupado} onClick={() => setMostrarCliente(true)}>Nuevo cliente</button></div>}
      {mensaje && <p role="status">{mensaje}</p>}
      {error && <p role="alert">{error}</p>}
      {cargaAreas.estado === 'error' && <><p role="alert">No se pudieron cargar las áreas. {cargaAreas.error}</p><button type="button" disabled={ocupado} onClick={actualizarAreas}>Reintentar áreas</button></>}
      {cargaAreas.estado === 'cargando' && <p>Cargando áreas disponibles…</p>}
      {cargaAreas.estado === 'correcta' && <p><button type="button" disabled={ocupado} onClick={actualizarAreas}>Actualizar áreas disponibles</button></p>}
      <form onSubmit={guardar}>
        <fieldset className="recepcion-formulario" disabled={ocupado || cargaAreas.estado !== 'correcta'}>
          <legend>Datos de ingreso</legend>
          <fieldset>
            <legend>Vehículo y entrega</legend>
            <SeleccionClienteVehiculo solicitar={solicitar} vehiculos={listaVehiculos} cliente={cliente} vehiculo={datos.id_vehiculo}
              prefijo="recepcion" bloqueado={Boolean(cita)} selectorRef={selectorVehiculo} clientesNuevos={clientesNuevos}
              onCliente={id => { setCliente(id); setDatos(a => ({ ...a, id_vehiculo: '' })) }}
              onVehiculo={id => setDatos(a => ({ ...a, id_vehiculo: id }))} />
            <p><label htmlFor="recepcion-area">Área de ingreso (opcional)</label><select id="recepcion-area" name="id_area" value={datos.id_area} onChange={cambiar}>
              <option value="">Sin área asignada</option>
              {datos.id_area && !areas.some((area) => String(area.id_area) === datos.id_area) && <option value={datos.id_area} disabled>Área seleccionada no disponible</option>}
              {areas.map((area) => <option key={area.id_area} value={area.id_area} disabled={area.disponibles === 0}>{area.nombre} · {area.disponibles} disponibles</option>)}
            </select>{cargaAreas.estado === 'correcta' && areas.length === 0 && <span>No hay áreas configuradas; puedes recibir sin asignar área.</span>}</p>
            <p>
              <label htmlFor="recepcion-entrega">Nombre de quien entrega</label>
              <input id="recepcion-entrega" name="entregado_por" value={datos.entregado_por} onChange={cambiar} maxLength={150} required />
            </p>
          </fieldset>
          <fieldset>
            <legend>Condición de ingreso</legend>
            <p>
              <label htmlFor="recepcion-motivo">Motivo de ingreso o falla reportada</label>
              <textarea id="recepcion-motivo" name="motivo" value={datos.motivo} onChange={cambiar} maxLength={200} rows={3} required />
            </p>
            <p>
              <label htmlFor="recepcion-kilometraje">Kilometraje</label>
              <input id="recepcion-kilometraje" name="kilometraje" type="number" inputMode="numeric" min={0} max={2147483647} step={1} value={datos.kilometraje} onChange={cambiar} required />
            </p>
            <p>
              <label htmlFor="recepcion-combustible">Nivel de combustible</label>
              <select id="recepcion-combustible" name="combustible" value={datos.combustible} onChange={cambiar} required>
                <option value="">Selecciona el nivel</option>
                {[['vacio', 'Vacío'], ['1/4', '1/4'], ['1/2', '1/2'], ['3/4', '3/4'], ['lleno', 'Lleno']].map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </p>
            <p>
              <label htmlFor="recepcion-danos">Daños visibles (opcional)</label>
              <textarea id="recepcion-danos" name="danos_visibles" value={datos.danos_visibles} onChange={cambiar} maxLength={2000} rows={3} />
            </p>
            <p>
              <label htmlFor="recepcion-observaciones">Observaciones (opcional)</label>
              <textarea id="recepcion-observaciones" name="observaciones" value={datos.observaciones} onChange={cambiar} maxLength={2000} rows={3} />
            </p>
            <p>
              <label htmlFor="recepcion-pertenencias">Pertenencias y accesorios (opcional)</label>
              <textarea id="recepcion-pertenencias" name="pertenencias" value={datos.pertenencias} onChange={cambiar} maxLength={2000} rows={3} />
            </p>
          </fieldset>
          <fieldset>
            <legend>Fotografías (opcional)</legend>
            <p className="recepcion-ancho-completo">
              <label htmlFor="recepcion-fotos">Agregar fotografías</label>
              <input id="recepcion-fotos" type="file" multiple accept="image/jpeg,image/png,image/webp" onChange={seleccionarFotos} aria-describedby="limites-fotos" />
              <span id="limites-fotos">Hasta 10 fotos, de 5 MB cada una. Máximo 8192 píxeles por lado y 24 megapíxeles; sin animaciones.</span>
            </p>
            <div className="recepcion-fotos recepcion-ancho-completo">
              {fotos.map((foto, index) => (
                <div key={foto.id} className="recepcion-foto">
                  <img src={foto.url} alt={`Vista previa ${index + 1}`} />
                  <label htmlFor={`foto-${foto.id}`}>Descripción de foto {index + 1} (opcional)</label>
                  <input id={`foto-${foto.id}`} value={foto.descripcion} maxLength={300} onChange={(evento) => setFotos((actual) => actual.map((item) => item.id === foto.id ? { ...item, descripcion: evento.target.value } : item))} />
                  <button type="button" onClick={() => quitarFoto(foto)}>Quitar foto {index + 1}</button>
                </div>
              ))}
            </div>
          </fieldset>
          <div className="recepcion-acciones">
            <button type="submit">{ocupado ? 'Guardando recepción y fotos…' : 'Registrar recepción y orden'}</button>
            <button type="button" onClick={onCerrar}>Cancelar</button>
          </div>
          <p>El folio, la fecha de ingreso y el usuario receptor se registran al guardar.</p>
        </fieldset>
      </form>
      </div>
      {mostrarCliente && <Clientes solicitar={solicitar} soloAlta onCancelar={() => setMostrarCliente(false)} onGuardado={nuevo => {
        setClientesNuevos(a => [...a, nuevo]); setCliente(String(nuevo.id_cliente)); setDatos(a => ({ ...a, id_vehiculo: '' })); setMostrarCliente(false)
      }} />}
      {mostrarVehiculo && <div className="alta-contextual"><Vehiculos solicitar={solicitar} soloAlta clienteInicial={cliente}
        onCancelar={() => { setMostrarVehiculo(false); requestAnimationFrame(() => selectorVehiculo.current?.focus()) }}
        onGuardado={(nuevo) => {
          setCliente(String(nuevo.id_cliente))
          setVehiculosNuevos((actual) => [...actual.filter((v) => v.id_vehiculo !== nuevo.id_vehiculo), nuevo])
          setDatos((actual) => ({ ...actual, id_vehiculo: String(nuevo.id_vehiculo) }))
          onVehiculoCreado?.(nuevo)
          setMostrarVehiculo(false); requestAnimationFrame(() => selectorVehiculo.current?.focus()); setMensaje('Vehículo registrado y seleccionado. Se conservan los datos y fotografías de recepción.')
        }} /></div>}
    </section>
  )
}
