import { useEffect, useState } from 'react'

const OPCIONALES = [
  'apellidos', 'telefono_alternativo', 'correo', 'calle_numero',
  'colonia', 'municipio', 'estado', 'codigo_postal',
]
const VACIO = {
  nombre: '', telefono: '',
  ...Object.fromEntries(OPCIONALES.map((campo) => [campo, ''])),
}

export default function Clientes({ solicitar, soloAlta = false, onGuardado, onCancelar }) {
  const [clientes, setClientes] = useState([])
  const [datos, setDatos] = useState({ ...VACIO })
  const [id, setId] = useState(null)
  const [carga, setCarga] = useState({ estado: soloAlta ? 'correcta' : 'cargando', error: '' })
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)
  const cargando = carga.estado === 'cargando'

  useEffect(() => {
    if (soloAlta) return
    let activo = true

    solicitar('/api/clientes/')
      .then((resultado) => {
        if (!activo) return
        if (!Array.isArray(resultado)) {
          throw new Error('El servidor no devolvió una lista de clientes válida.')
        }
        setClientes(resultado)
        setCarga({ estado: 'correcta', error: '' })
      })
      .catch((error) => {
        if (activo) setCarga({ estado: 'error', error: error.message })
      })

    return () => {
      activo = false
    }
  }, [solicitar, revision, soloAlta])

  function limpiar() {
    setId(null)
    setDatos({ ...VACIO })
  }

  function recargar() {
    setCarga({ estado: 'cargando', error: '' })
    setRevision((valor) => valor + 1)
  }

  function cambiar(evento) {
    const { name, value } = evento.target
    setDatos((anteriores) => ({ ...anteriores, [name]: value }))
  }

  function editar(cliente) {
    setId(cliente.id_cliente)
    setDatos(Object.fromEntries(
      Object.keys(VACIO).map((campo) => [campo, cliente[campo] ?? '']),
    ))
    setError('')
    setMensaje('')
  }

  async function guardar(evento) {
    evento.preventDefault()
    if (ocupado || cargando) return

    setError('')
    setMensaje('')

    if (datos.codigo_postal.trim() && !/^[0-9]{5}$/.test(datos.codigo_postal.trim())) {
      setError('Escribe un código postal de cinco dígitos.')
      return
    }

    setOcupado(true)

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      const guardado = await solicitar(
        id === null ? '/api/clientes/' : `/api/clientes/${id}/`,
        {
          method: id === null ? 'POST' : 'PUT',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': sesion.csrfToken,
          },
          body: JSON.stringify({
            nombre: datos.nombre.trim(),
            telefono: datos.telefono.trim(),
            ...Object.fromEntries(OPCIONALES.map((campo) => [campo, datos[campo].trim() || null])),
          }),
        }
      )

      if (soloAlta) onGuardado?.(guardado)
      setMensaje(id === null ? 'Cliente registrado.' : 'Cliente actualizado.')
      limpiar()
      if (!soloAlta) recargar()
    } catch (error) {
      setError(error.message)
    } finally {
      setOcupado(false)
    }
  }

  async function eliminar(cliente) {
    if (ocupado || cargando) return

    if (!window.confirm(`¿Eliminar a ${cliente.nombre}?`)) return

    setOcupado(true)
    setError('')
    setMensaje('')

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      await solicitar(`/api/clientes/${cliente.id_cliente}/`, {
        method: 'DELETE',
        headers: { 'X-CSRFToken': sesion.csrfToken },
      })

      if (id === cliente.id_cliente) limpiar()

      setMensaje('Cliente eliminado.')
      recargar()
    } catch (error) {
      setError(error.message)
    } finally {
      setOcupado(false)
    }
  }

  return (
    <section>
      {soloAlta && <h2>Registrar cliente</h2>}
      {soloAlta && <p>Al guardar volverás al vehículo con este cliente seleccionado. Lo capturado en los formularios anteriores se conserva.</p>}

      {error && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}

      <form onSubmit={guardar}>
        <fieldset className="cliente-formulario" disabled={ocupado || cargando}>
          <legend>{id === null ? 'Nuevo cliente' : `Editar cliente ${id}`}</legend>

          <fieldset>
            <legend>Datos personales</legend>
            <p>
              <label htmlFor="cliente-nombre">Nombre</label>
              <br />
              <input
                id="cliente-nombre"
                name="nombre"
                value={datos.nombre}
                onChange={cambiar}
                maxLength={100}
                autoComplete="name"
                required
              />
            </p>

            <p>
              <label htmlFor="cliente-apellidos">Apellidos (opcional)</label>
              <input id="cliente-apellidos" name="apellidos" value={datos.apellidos}
                onChange={cambiar} maxLength={100} autoComplete="family-name" />
            </p>
          </fieldset>

          <fieldset>
            <legend>Contacto</legend>
            <p>
              <label htmlFor="cliente-telefono">Teléfono</label>
              <br />
              <input
                id="cliente-telefono"
                name="telefono"
                type="tel"
                value={datos.telefono}
                onChange={cambiar}
                maxLength={20}
                autoComplete="tel"
                required
              />
            </p>

            <p>
              <label htmlFor="cliente-telefono-alternativo">Teléfono alternativo (opcional)</label>
              <input id="cliente-telefono-alternativo" name="telefono_alternativo" type="tel"
                value={datos.telefono_alternativo} onChange={cambiar} maxLength={20} />
            </p>

            <p>
              <label htmlFor="cliente-correo">Correo (opcional)</label>
              <br />
              <input
                id="cliente-correo"
                name="correo"
                type="email"
                value={datos.correo}
                onChange={cambiar}
                maxLength={120}
                autoComplete="email"
              />
            </p>
          </fieldset>

          <fieldset>
            <legend>Domicilio (opcional)</legend>
            <p>
              <label htmlFor="cliente-calle-numero">Calle y número</label>
              <input id="cliente-calle-numero" name="calle_numero" value={datos.calle_numero}
                onChange={cambiar} maxLength={200} autoComplete="address-line1" />
            </p>
            <p>
              <label htmlFor="cliente-colonia">Colonia</label>
              <input id="cliente-colonia" name="colonia" value={datos.colonia}
                onChange={cambiar} maxLength={100} autoComplete="address-line2" />
            </p>
            <p>
              <label htmlFor="cliente-municipio">Municipio</label>
              <input id="cliente-municipio" name="municipio" value={datos.municipio}
                onChange={cambiar} maxLength={100} autoComplete="address-level2" />
            </p>
            <p>
              <label htmlFor="cliente-estado">Estado</label>
              <input id="cliente-estado" name="estado" value={datos.estado}
                onChange={cambiar} maxLength={100} autoComplete="address-level1" />
            </p>
            <p>
              <label htmlFor="cliente-codigo-postal">Código postal</label>
              <input id="cliente-codigo-postal" name="codigo_postal" type="text" inputMode="numeric"
                value={datos.codigo_postal} onChange={cambiar} maxLength={5}
                pattern="[0-9]{5}" title="Escribe un código postal de cinco dígitos."
                autoComplete="postal-code" />
            </p>
          </fieldset>

          <div className="cliente-acciones">
            <button type="submit">
              {ocupado ? 'Procesando…' : id === null ? 'Registrar' : 'Guardar cambios'}
            </button>

            {soloAlta && <button type="button" onClick={onCancelar}>Volver al vehículo sin guardar cliente</button>}
            {id !== null && (
              <button type="button" onClick={limpiar}>
                Cancelar edición
              </button>
            )}
          </div>
        </fieldset>
      </form>

      {!soloAlta && <>
        <h2>Clientes registrados</h2>
        <ListaClientes
          estado={carga.estado}
          error={carga.error}
          clientes={clientes}
          ocupado={ocupado}
          onReintentar={recargar}
          onEditar={editar}
          onEliminar={eliminar}
        />
      </>}
    </section>
  )
}

export function ListaClientes({ estado, error, clientes, ocupado, onReintentar, onEditar, onEliminar }) {
  if (estado === 'cargando') return <p>Cargando clientes…</p>

  if (estado === 'error') {
    return (
      <div>
        <p role="alert">No se pudo cargar la lista de clientes. {error}</p>
        <button type="button" onClick={onReintentar} disabled={ocupado}>Reintentar</button>
      </div>
    )
  }

  if (estado !== 'correcta') return null
  if (clientes.length === 0) return <p>No hay clientes registrados.</p>

  return (
    <table>
      <thead>
        <tr>
          <th>ID</th>
          <th>Nombre</th>
          <th>Apellidos</th>
          <th>Teléfono</th>
          <th>Correo</th>
          <th>Domicilio</th>
          <th>Acciones</th>
        </tr>
      </thead>
      <tbody>
        {clientes.map((cliente) => (
          <tr key={cliente.id_cliente}>
            <td>{cliente.id_cliente}</td>
            <td>{cliente.nombre}</td>
            <td>{cliente.apellidos || 'Sin apellidos'}</td>
            <td>
              {cliente.telefono}
              {cliente.telefono_alternativo && <div>Alternativo: {cliente.telefono_alternativo}</div>}
            </td>
            <td>{cliente.correo || 'Sin correo'}</td>
            <td>{[
              cliente.calle_numero, cliente.colonia, cliente.municipio, cliente.estado,
              cliente.codigo_postal && `C.P. ${cliente.codigo_postal}`,
            ].filter(Boolean).join(', ') || 'Sin domicilio'}</td>
            <td>
              <button disabled={ocupado} onClick={() => onEditar(cliente)}>
                Editar
              </button>
              <button disabled={ocupado} onClick={() => onEliminar(cliente)}>
                Eliminar
              </button>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
