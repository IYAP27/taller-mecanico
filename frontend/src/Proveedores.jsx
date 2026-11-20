import ControlesListado from './ControlesListado'
import useListado from './useListado.js'
import FormularioRegistro from './FormularioRegistro'
import usePanelRegistro from './usePanelRegistro.js'
import { useEffect, useState } from 'react'

const VACIO = { nombre: '', rfc: '', telefono: '' }

const CAMPOS = [
  { nombre: 'nombre', etiqueta: 'Nombre', maximo: 100 },
  { nombre: 'rfc', etiqueta: 'RFC', maximo: 13 },
  { nombre: 'telefono', etiqueta: 'Teléfono', maximo: 20, tipo: 'tel' },
]

export default function Proveedores({ solicitar }) {
  const panel = usePanelRegistro()
  const { referenciarDisparador } = panel
  const [proveedores, setProveedores] = useState([])
  const [datos, setDatos] = useState({ ...VACIO })
  const [id, setId] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState('')
  const [mensaje, setMensaje] = useState('')
  const [revision, setRevision] = useState(0)

  const listado = useListado(proveedores, 'proveedores')
  const [errorListado, setErrorListado] = useState('')

  useEffect(() => {
    let activo = true

    solicitar('/api/proveedores/')
      .then((resultado) => {
        if (activo) setErrorListado('')
        if (activo) setProveedores(resultado)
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
  }, [solicitar, revision])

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

  function editar(proveedor) {
    panel.abrir()
    setId(proveedor.id_proveedor)
    setDatos({
      nombre: proveedor.nombre,
      rfc: proveedor.rfc,
      telefono: proveedor.telefono,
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

      await solicitar(
        id === null ? '/api/proveedores/' : `/api/proveedores/${id}/`,
        {
          method: id === null ? 'POST' : 'PUT',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': sesion.csrfToken,
          },
          body: JSON.stringify({
            nombre: datos.nombre.trim(),
            rfc: datos.rfc.trim(),
            telefono: datos.telefono.trim(),
          }),
        }
      )

      setMensaje(id === null ? 'Proveedor registrado.' : 'Proveedor actualizado.')
      limpiar()
      setCargando(true)
      setRevision((valor) => valor + 1)
    } catch (error) {
      setError(error.message)
    } finally {
      setOcupado(false)
    }
  }

  async function eliminar(proveedor) {
    if (ocupado || cargando) return
    if (!window.confirm(`¿Eliminar a ${proveedor.nombre}?`)) return

    setOcupado(true)
    setError('')
    setMensaje('')

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      await solicitar(`/api/proveedores/${proveedor.id_proveedor}/`, {
        method: 'DELETE',
        headers: { 'X-CSRFToken': sesion.csrfToken },
      })

      if (id === proveedor.id_proveedor) limpiar()

      setMensaje('Proveedor eliminado.')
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
      {error && !panel.abierto && <p role="alert">{error}</p>}
      {mensaje && <p role="status">{mensaje}</p>}

      <div className="acciones-formulario"><button type="button" ref={referenciarDisparador} aria-expanded={panel.abierto} aria-controls={panel.id}
        disabled={ocupado || cargando} onClick={nuevo}>Nuevo proveedor</button></div>
      <FormularioRegistro panel={panel} titulo={id === null ? 'Nuevo proveedor' : `Editar proveedor ${id}`}>
        {error && <p role="alert">{error}</p>}
        <form onSubmit={guardar}>
          <fieldset disabled={ocupado || cargando}>
            <legend className="solo-lectores">
              {id === null ? 'Nuevo proveedor' : `Editar proveedor ${id}`}
            </legend>

            {CAMPOS.map((campo) => (
              <p key={campo.nombre}>
                <label htmlFor={`proveedor-${campo.nombre}`}>
                  {campo.etiqueta}
                </label>
                <br />
                <input
                  id={`proveedor-${campo.nombre}`}
                  name={campo.nombre}
                  type={campo.tipo || 'text'}
                  value={datos[campo.nombre]}
                  maxLength={campo.maximo}
                  required
                  onChange={(evento) => {
                    const valor = evento.target.value
                    setDatos((anteriores) => ({
                      ...anteriores,
                      [campo.nombre]: valor,
                    }))
                  }}
                />
              </p>
            ))}

            <button type="submit">
              {ocupado ? 'Procesando…' : id === null ? 'Registrar' : 'Guardar cambios'}
            </button>

            <button type="button" onClick={cancelar} disabled={ocupado}>
              {id === null ? 'Cancelar' : 'Cancelar edición'}
            </button>
          </fieldset>
        </form>
      </FormularioRegistro>

      <ControlesListado listado={listado} cargando={cargando} ocupado={ocupado} error={errorListado} onActualizar={recargarListado} />

      {cargando ? (
        <p>Cargando proveedores…</p>
      ) : errorListado ? null : proveedores.length === 0 ? (
        <p>No hay proveedores registrados.</p>
      ) : (
        <table className="tabla-listado">
          <thead>
            <tr>
              <th>ID</th>
              <th>Nombre</th>
              <th>RFC</th>
              <th>Teléfono</th>
              <th>Acciones</th>
            </tr>
          </thead>
          <tbody>
            {listado.registros.map((proveedor) => (
              <tr key={proveedor.id_proveedor}>
                <td>{proveedor.id_proveedor}</td>
                <td>{proveedor.nombre}</td>
                <td>{proveedor.rfc}</td>
                <td>{proveedor.telefono}</td>
                <td>
                  <button disabled={ocupado} onClick={() => editar(proveedor)}>
                    Editar
                  </button>
                  <button disabled={ocupado} onClick={() => eliminar(proveedor)}>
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
