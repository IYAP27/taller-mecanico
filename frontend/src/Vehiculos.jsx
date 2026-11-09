import { useEffect, useState } from 'react'

const VACIO = {
  id_cliente: '',
  placas: '',
  marca: '',
  modelo: '',
  anio: '',
  motorizacion: '',
}

const CAMPOS = [
  { nombre: 'placas', etiqueta: 'Placas', maximo: 15 },
  { nombre: 'marca', etiqueta: 'Marca', maximo: 50 },
  { nombre: 'modelo', etiqueta: 'Modelo', maximo: 50 },
  { nombre: 'motorizacion', etiqueta: 'Motorización (opcional)', maximo: 100 },
]

export default function Vehiculos({ solicitar }) {
  const [vehiculos, setVehiculos] = useState([])
  const [clientes, setClientes] = useState([])
  const [datos, setDatos] = useState({ ...VACIO })
  const [id, setId] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    let activo = true

    Promise.all([
      solicitar('/api/vehiculos/'),
      solicitar('/api/clientes/'),
    ])
      .then(([listaVehiculos, listaClientes]) => {
        if (activo) {
          setVehiculos(listaVehiculos)
          setClientes(listaClientes)
        }
      })
      .catch((error) => {
        if (activo) setError(error.message)
      })
      .finally(() => {
        if (activo) setCargando(false)
      })

    return () => {
      activo = false
    }
  }, [solicitar, revision])

  function limpiar() {
    setId(null)
    setDatos({ ...VACIO })
  }

  function cambiar(evento) {
    const { name, value } = evento.target
    setDatos((anteriores) => ({ ...anteriores, [name]: value }))
  }

  function editar(vehiculo) {
    setId(vehiculo.id_vehiculo)
    setDatos({
      id_cliente: String(vehiculo.id_cliente),
      placas: vehiculo.placas,
      marca: vehiculo.marca,
      modelo: vehiculo.modelo,
      anio: String(vehiculo.anio),
      motorizacion: vehiculo.motorizacion ?? '',
    })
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

      await solicitar(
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
          }),
        }
      )

      setMensaje(id === null ? 'Vehículo registrado.' : 'Vehículo actualizado.')
      limpiar()
      setCargando(true)
      setRevision((valor) => valor + 1)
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
      <h2>Vehículos</h2>

      {error && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}

      {!cargando && clientes.length === 0 && (
        <p>Registra un cliente antes de agregar vehículos.</p>
      )}

      <form onSubmit={guardar}>
        <fieldset disabled={ocupado || cargando || clientes.length === 0}>
          <legend>
            {id === null ? 'Nuevo vehículo' : `Editar vehículo ${id}`}
          </legend>

          <p>
            <label htmlFor="vehiculo-cliente">Cliente</label>
            <br />
            <select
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
                required={campo.nombre !== 'motorizacion'}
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

          {id !== null && (
            <button type="button" onClick={limpiar}>
              Cancelar edición
            </button>
          )}
        </fieldset>
      </form>

      {cargando ? (
        <p>Cargando vehículos…</p>
      ) : vehiculos.length === 0 ? (
        <p>No hay vehículos registrados.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Cliente</th>
              <th>Placas</th>
              <th>Marca</th>
              <th>Modelo</th>
              <th>Año</th>
              <th>Motorización</th>
              <th>Acciones</th>
            </tr>
          </thead>
          <tbody>
            {vehiculos.map((vehiculo) => (
              <tr key={vehiculo.id_vehiculo}>
                <td>{vehiculo.id_vehiculo}</td>
                <td>{vehiculo.cliente_nombre}</td>
                <td>{vehiculo.placas}</td>
                <td>{vehiculo.marca}</td>
                <td>{vehiculo.modelo}</td>
                <td>{vehiculo.anio}</td>
                <td>{vehiculo.motorizacion || 'Por verificar'}</td>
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
      )}
    </section>
  )
}