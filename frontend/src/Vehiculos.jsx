import ControlesListado from './ControlesListado'
import useListado from './useListado.js'
import FormularioRegistro from './FormularioRegistro'
import usePanelRegistro from './usePanelRegistro.js'
import { useEffect, useRef, useState } from 'react'
import Clientes from './Clientes'

const VACIO = {
  id_cliente: '',
  placas: '',
  marca: '',
  modelo: '',
  anio: '',
  motorizacion: '',
  numero_serie_motor: '',
}

const CAMPOS = [
  { nombre: 'placas', etiqueta: 'Placas', maximo: 15 },
  { nombre: 'marca', etiqueta: 'Marca', maximo: 50 },
  { nombre: 'modelo', etiqueta: 'Modelo', maximo: 50 },
  { nombre: 'numero_serie_motor', etiqueta: 'Número de serie del motor (opcional)', maximo: 100 },
  { nombre: 'motorizacion', etiqueta: 'Motorización (opcional)', maximo: 100 },
]

export default function Vehiculos({ solicitar, soloAlta = false, onGuardado, onCancelar, clienteInicial = '' }) {
  const selectorCliente = useRef(null)
  const panel = usePanelRegistro(soloAlta)
  const { referenciarDisparador } = panel
  const [mostrarCliente, setMostrarCliente] = useState(false)
  const [vehiculos, setVehiculos] = useState([])
  const [clientes, setClientes] = useState([])
  const [datos, setDatos] = useState({ ...VACIO, id_cliente: String(clienteInicial) })
  const [id, setId] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)

  const listado = useListado(vehiculos, 'vehiculos')
  const [errorListado, setErrorListado] = useState('')

  useEffect(() => {
    let activo = true

    Promise.all([
      soloAlta ? Promise.resolve([]) : solicitar('/api/vehiculos/'),
      solicitar('/api/clientes/'),
    ])
      .then(([listaVehiculos, listaClientes]) => {
        if (activo) setErrorListado('')
        if (activo) {
          setVehiculos(listaVehiculos)
          setClientes(listaClientes)
        }
      })
      .catch((error) => {
        if (activo) setErrorListado(error.message)
      })
      .finally(() => {
        if (activo) setCargando(false)
      })

    return () => {
      activo = false
    }
  }, [solicitar, revision, soloAlta])

  function recargarListado() {
    setErrorListado('')
    setErrorListado('')
    setCargando(true)
    setRevision((actual) => actual + 1)
  }

  function limpiar() {
    panel.cerrar()
    setId(null)
    setDatos({ ...VACIO })
  }

  function cambiar(evento) {
    const { name, value } = evento.target
    setDatos((anteriores) => ({ ...anteriores, [name]: value }))
  }

  function editar(vehiculo) {
    panel.abrir()
    setId(vehiculo.id_vehiculo)
    setDatos({
      id_cliente: String(vehiculo.id_cliente),
      placas: vehiculo.placas,
      marca: vehiculo.marca,
      modelo: vehiculo.modelo,
      anio: String(vehiculo.anio),
      motorizacion: vehiculo.motorizacion ?? '',
      numero_serie_motor: vehiculo.numero_serie_motor ?? '',
    })
    setError('')
    setMensaje('')
  }

  function nuevo() {
    limpiar()
    setError('')
    setMensaje('')
    panel.abrir()
  }

  function cancelar() {
    limpiar()
    setError('')
    setMensaje('')
  }

  async function guardar(evento) {
    evento.preventDefault()
    if (ocupado || cargando) return

    setOcupado(true)
    setError('')
    setMensaje('')

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      const guardado = await solicitar(
        id === null ? '/api/vehiculos/' : `/api/vehiculos/${id}/`,
        {
          method: id === null ? 'POST' : 'PUT',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': sesion.csrfToken,
          },
          body: JSON.stringify({
            id_cliente: Number(datos.id_cliente),
            placas: datos.placas.trim(),
            marca: datos.marca.trim(),
            modelo: datos.modelo.trim(),
            anio: Number(datos.anio),
            motorizacion: datos.motorizacion.trim(),
            numero_serie_motor: datos.numero_serie_motor.trim(),
          }),
        }
      )

      if (soloAlta) onGuardado?.(guardado)
      setMensaje(id === null ? 'Vehículo registrado.' : 'Vehículo actualizado.')
      limpiar()
      if (!soloAlta) { setCargando(true); setRevision((valor) => valor + 1) }
    } catch (error) {
      setError(error.message)
    } finally {
      setOcupado(false)
    }
  }

  async function eliminar(vehiculo) {
    if (ocupado || cargando) return
    if (!window.confirm(`¿Eliminar el vehículo ${vehiculo.placas}?`)) return

    setOcupado(true)
    setError('')
    setMensaje('')

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      await solicitar(`/api/vehiculos/${vehiculo.id_vehiculo}/`, {
        method: 'DELETE',
        headers: { 'X-CSRFToken': sesion.csrfToken },
      })

      if (id === vehiculo.id_vehiculo) limpiar()

      setMensaje('Vehículo eliminado.')
      setCargando(true)
      setRevision((valor) => valor + 1)
    } catch (error) {
      setError(error.message)
    } finally {
      setOcupado(false)
    }
  }

  return (
    <section>
      <div hidden={mostrarCliente}>
      {soloAlta && <p>Al guardar volverás a recepción con este vehículo seleccionado y sin perder la captura ni las fotografías. Si registras un cliente y luego cancelas el vehículo, el cliente permanece guardado.</p>}


      {error && !panel.abierto && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}
      {soloAlta && errorListado && <><p role="alert">No se pudieron consultar los clientes. {errorListado}</p><button type="button" disabled={ocupado || cargando} onClick={recargarListado}>Reintentar catálogos</button></>}

      {!cargando && !errorListado && clientes.length === 0 && (
        <p>Registra un cliente antes de agregar vehículos.</p>
      )}

      {!soloAlta && <div className="acciones-formulario"><button type="button" ref={referenciarDisparador} aria-expanded={panel.abierto} aria-controls={panel.id}
        disabled={ocupado || cargando} onClick={nuevo}>Registrar vehículo</button></div>}
      <FormularioRegistro panel={panel} titulo={id === null ? 'Registrar vehículo' : `Editar vehículo ${id}`}>
        {error && <p role="alert">{error}</p>}
        <div className="acciones-formulario"><button type="button" disabled={ocupado || cargando} onClick={() => setMostrarCliente(true)}>Registrar cliente</button>
          {soloAlta && <button type="button" disabled={ocupado} onClick={onCancelar}>Volver a recepción sin guardar vehículo</button>}
        </div>
        <form onSubmit={guardar}>
          <fieldset disabled={ocupado || cargando || clientes.length === 0}>
            <legend className="solo-lectores">
              {id === null ? 'Nuevo vehículo' : `Editar vehículo ${id}`}
            </legend>

            <p>
              <label htmlFor="vehiculo-cliente">Cliente</label>
              <br />
              <select
                ref={selectorCliente}
                id="vehiculo-cliente"
                name="id_cliente"
                value={datos.id_cliente}
                onChange={cambiar}
                required
              >
                <option value="">Selecciona un cliente</option>
                {clientes.map((cliente) => (
                  <option key={cliente.id_cliente} value={cliente.id_cliente}>
                    {cliente.nombre} — ID {cliente.id_cliente}
                  </option>
                ))}
              </select>
            </p>

            <p className="texto-ayuda recepcion-ancho-completo">El número de serie del motor es independiente del VIN y de la motorización. Hasta 100 caracteres, sin formato de VIN.</p>
          {CAMPOS.map((campo) => (
              <p key={campo.nombre}>
                <label htmlFor={`vehiculo-${campo.nombre}`}>
                  {campo.etiqueta}
                </label>
                <br />
                <input
                  id={`vehiculo-${campo.nombre}`}
                  name={campo.nombre}
                  value={datos[campo.nombre]}
                  onChange={cambiar}
                  maxLength={campo.maximo}
                  required={!['motorizacion','numero_serie_motor'].includes(campo.nombre)}
                />
              </p>
            ))}

            <p>
              <label htmlFor="vehiculo-anio">Año</label>
              <br />
              <input
                id="vehiculo-anio"
                name="anio"
                type="number"
                min="1900"
                max="2100"
                step="1"
                value={datos.anio}
                onChange={cambiar}
                required
              />
            </p>

            <button type="submit">
              {ocupado ? 'Procesando…' : id === null ? 'Registrar' : 'Guardar cambios'}
            </button>

            {!soloAlta && <button type="button" onClick={cancelar} disabled={ocupado}>
              {id === null ? 'Cancelar' : 'Cancelar edición'}
            </button>}
          </fieldset>
        </form>
      </FormularioRegistro>

      {!soloAlta && <ControlesListado listado={listado} cargando={cargando} ocupado={ocupado} error={errorListado} onActualizar={recargarListado} />}
      {!soloAlta && (cargando ? (
        <p>Cargando vehículos…</p>
      ) : errorListado ? null : vehiculos.length === 0 ? (
        <p>No hay vehículos registrados.</p>
      ) : (
        <table className="tabla-listado">
          <thead>
            <tr>
              <th>ID</th>
              <th>Cliente</th>
              <th>Placas</th>
              <th>Marca</th>
              <th>Modelo</th>
              <th>Año</th>
              <th>Motorización</th>
              <th>Serie del motor</th>
              <th>Acciones</th>
            </tr>
          </thead>
          <tbody>
            {listado.registros.map((vehiculo) => (
              <tr key={vehiculo.id_vehiculo}>
                <td>{vehiculo.id_vehiculo}</td>
                <td>{vehiculo.cliente_nombre}</td>
                <td>{vehiculo.placas}</td>
                <td>{vehiculo.marca}</td>
                <td>{vehiculo.modelo}</td>
                <td>{vehiculo.anio}</td>
                <td>{vehiculo.motorizacion || 'Por verificar'}</td>
                <td>{vehiculo.numero_serie_motor || 'Sin número proporcionado'}</td>
                <td>
                  <button disabled={ocupado} onClick={() => editar(vehiculo)}>
                    Editar
                  </button>
                  <button disabled={ocupado} onClick={() => eliminar(vehiculo)}>
                    Eliminar
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ))}
      </div>
      {mostrarCliente && <div className="alta-contextual"><Clientes solicitar={solicitar} soloAlta
        onCancelar={() => { setMostrarCliente(false); requestAnimationFrame(() => selectorCliente.current?.focus()) }}
        onGuardado={(cliente) => {
          setClientes((actual) => [...actual.filter((c) => c.id_cliente !== cliente.id_cliente), cliente])
          setDatos((actual) => ({ ...actual, id_cliente: String(cliente.id_cliente) }))
          setError(''); setMostrarCliente(false); requestAnimationFrame(() => selectorCliente.current?.focus())
          setMensaje('Cliente registrado y seleccionado. Continúa con los datos del vehículo.')
        }} /></div>}
    </section>
  )
}
