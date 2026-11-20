import { normalizarRFC, rfcValido } from './rfc.js'
import ControlesListado from './ControlesListado'
import useListado from './useListado.js'
import FormularioRegistro from './FormularioRegistro'
import usePanelRegistro from './usePanelRegistro.js'
import { useEffect, useState } from 'react'

const OPCIONALES = [
  'apellidos', 'telefono_alternativo', 'correo', 'calle_numero',
  'colonia', 'municipio', 'estado', 'codigo_postal', 'rfc',
]
const VACIO = {
  nombre: '', telefono: '',
  ...Object.fromEntries(OPCIONALES.map((campo) => [campo, ''])),
}

export default function Clientes({ solicitar, soloAlta = false, onGuardado, onCancelar }) {
  const panel = usePanelRegistro(soloAlta)
  const { referenciarDisparador } = panel
  const [clientes, setClientes] = useState([])
  const [datos, setDatos] = useState({ ...VACIO })
  const [id, setId] = useState(null)
  const [carga, setCarga] = useState({ estado: soloAlta ? 'correcta' : 'cargando', error: '' })
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)
  const cargando = carga.estado === 'cargando'

  const listado = useListado(clientes, 'clientes')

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
    panel.cerrar()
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
    panel.abrir()
    setId(cliente.id_cliente)
    setDatos(Object.fromEntries(
      Object.keys(VACIO).map((campo) => [campo, cliente[campo] ?? '']),
    ))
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

    setError('')
    setMensaje('')

    if (datos.codigo_postal.trim() && !/^[0-9]{5}$/.test(datos.codigo_postal.trim())) {
      setError('Escribe un código postal de cinco dígitos.')
      return
    }

    if (!rfcValido(datos.rfc)) {
      setError('Escribe un RFC de persona física (13 caracteres) o moral (12) con formato válido. Validar formato no verifica inscripción ante el SAT.')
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
            ...Object.fromEntries(OPCIONALES.map((campo) => [campo, (campo === 'rfc' ? normalizarRFC(datos[campo]) : datos[campo].trim()) || null])),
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
      {soloAlta && <p>Al guardar volverás al vehículo con este cliente seleccionado. Lo capturado en los formularios anteriores se conserva.</p>}

      {error && !panel.abierto && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}

      {!soloAlta && <div className="acciones-formulario"><button type="button" ref={referenciarDisparador} aria-expanded={panel.abierto} aria-controls={panel.id}
        disabled={ocupado || cargando} onClick={nuevo}>Nuevo cliente</button></div>}
      <FormularioRegistro panel={panel} titulo={id === null ? 'Nuevo cliente' : `Editar cliente ${id}`}>
        {error && <p role="alert">{error}</p>}
        <form onSubmit={guardar}>
          <fieldset className="cliente-formulario" disabled={ocupado || cargando}>
            <legend className="solo-lectores">{id === null ? 'Nuevo cliente' : `Editar cliente ${id}`}</legend>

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
              <legend>RFC (opcional)</legend>
              <p><label htmlFor="cliente-rfc">RFC del cliente</label>
                <input id="cliente-rfc" name="rfc" maxLength={64} value={datos.rfc} onChange={cambiar}
                  onBlur={() => setDatos((actual) => ({ ...actual, rfc: normalizarRFC(actual.rfc) }))}
                  aria-describedby="cliente-rfc-ayuda" />
                <small id="cliente-rfc-ayuda">Persona física: 13 caracteres; moral: 12. Validar formato no verifica inscripción ante el SAT. Puedes dejarlo vacío.</small>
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
            {!soloAlta && <button type="button" onClick={cancelar} disabled={ocupado}>
              {id === null ? 'Cancelar' : 'Cancelar edición'}
            </button>}
            </div>
          </fieldset>
        </form>
      </FormularioRegistro>

      {!soloAlta && <>
        <h2>Clientes registrados</h2>
        <ControlesListado listado={listado} cargando={cargando} ocupado={ocupado} error={carga.error} onActualizar={recargar} />
        {(carga.estado !== 'correcta' || listado.total > 0 || clientes.length === 0) && <ListaClientes
          estado={carga.estado}
          error={carga.error}
          clientes={listado.registros}
          ocupado={ocupado}
          onReintentar={recargar}
          onEditar={editar}
          onEliminar={eliminar}
        />}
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
    <table className="tabla-listado">
      <thead>
        <tr>
          <th>ID</th>
          <th>Nombre</th>
          <th>Apellidos</th>
          <th>Teléfono</th>
          <th>Correo</th>
          <th>RFC</th>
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
            <td>{cliente.rfc || 'Sin RFC proporcionado'}</td>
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
