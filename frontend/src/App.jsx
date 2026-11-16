import { useEffect, useRef, useState } from 'react'
import Citas from './Citas'
import Inventario from './Inventario'
import Compras from './Compras'
import Ordenes from './Ordenes'
import Refacciones from './Refacciones'
import Categorias from './Categorias'
import Proveedores from './Proveedores'
import Vehiculos from './Vehiculos'
import Mecanicos from './Mecanicos'
import Servicios from './Servicios'
import Clientes from './Clientes'
import Registro from './Registro'
import AreasTaller from './AreasTaller'
import BuscadorGlobal from './BuscadorGlobal'
import Inicio from './Inicio'
import './App.css'

const MODULOS = [
  { clave: 'inicio', titulo: 'Inicio', grupo: 'Operación', icono: 'inicio', descripcion: 'Recibe vehículos y consulta el avance del taller.', componente: Inicio },
  { clave: 'areas', titulo: 'Áreas del taller', grupo: 'Operación', icono: 'cajas', descripcion: 'Capacidad, presencia y movimientos de los vehículos.', componente: AreasTaller },
  { clave: 'ordenes', titulo: 'Órdenes de trabajo', grupo: 'Operación', icono: 'orden', descripcion: 'Da seguimiento a las reparaciones, los diagnósticos y los pagos.', componente: Ordenes },
  { clave: 'citas', titulo: 'Citas', grupo: 'Operación', icono: 'calendario', descripcion: 'Organiza las visitas y la atención de los vehículos.', componente: Citas },
  { clave: 'clientes', titulo: 'Clientes', grupo: 'Operación', icono: 'personas', descripcion: 'Administra los datos de contacto de tus clientes.', componente: Clientes },
  { clave: 'vehiculos', titulo: 'Vehículos', grupo: 'Operación', icono: 'vehiculo', descripcion: 'Consulta los vehículos y el cliente al que pertenecen.', componente: Vehiculos },
  { clave: 'inventario', titulo: 'Inventario', grupo: 'Abastecimiento', icono: 'cajas', descripcion: 'Revisa las existencias y las refacciones que necesitan reposición.', componente: Inventario },
  { clave: 'compras', titulo: 'Compras', grupo: 'Abastecimiento', icono: 'compra', descripcion: 'Registra las compras, sus refacciones y los costos de adquisición.', componente: Compras },
  { clave: 'refacciones', titulo: 'Refacciones', grupo: 'Abastecimiento', icono: 'pieza', descripcion: 'Mantén actualizado el catálogo de piezas y sus precios de venta.', componente: Refacciones },
  { clave: 'proveedores', titulo: 'Proveedores', grupo: 'Abastecimiento', icono: 'proveedor', descripcion: 'Administra a los proveedores que abastecen el taller.', componente: Proveedores },
  { clave: 'categorias', titulo: 'Categorías', grupo: 'Catálogos', icono: 'categoria', descripcion: 'Organiza las refacciones por categoría.', componente: Categorias },
  { clave: 'servicios', titulo: 'Servicios', grupo: 'Catálogos', icono: 'herramienta', descripcion: 'Define los servicios que ofrece el taller y sus costos base.', componente: Servicios },
  { clave: 'mecanicos', titulo: 'Mecánicos', grupo: 'Catálogos', icono: 'persona', descripcion: 'Consulta los datos y las especialidades del equipo.', componente: Mecanicos },
]

const GRUPOS = ['Operación', 'Abastecimiento', 'Catálogos']

const TRAZOS = {
  inicio: 'M3 11l9-8 9 8 M5 10v11h14V10 M9 21v-7h6v7',
  orden: 'M8 5H5v16h14V5h-3 M9 3h6v4H9z M8 12h8 M8 16h5',
  calendario: 'M4 5h16v16H4z M8 3v4 M16 3v4 M4 10h16 M8 14h2 M14 14h2 M8 18h2',
  personas: 'M9 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M2 21v-2a7 7 0 0 1 14 0v2 M17 5a4 4 0 0 1 0 8 M22 21v-2a7 7 0 0 0-4-6',
  vehiculo: 'M3 11l2-6h14l2 6 M3 11h18v8H3z M6 19v2 M18 19v2 M6 15h2 M16 15h2',
  cajas: 'M3 7l9-4 9 4-9 4z M3 7v10l9 4 9-4V7 M12 11v10 M7 5l10 4',
  compra: 'M3 3h2l3 12h11l2-8H6 M9 21a1 1 0 1 0 0-2 1 1 0 0 0 0 2 M18 21a1 1 0 1 0 0-2 1 1 0 0 0 0 2',
  pieza: 'M8 3h8v4h5v10h-5v4H8v-4H3V7h5z M9 10h6v4H9z',
  proveedor: 'M3 6h11v13H3z M14 10h4l3 4v5h-7 M6 21a2 2 0 1 0 0-4 2 2 0 0 0 0 4 M18 21a2 2 0 1 0 0-4 2 2 0 0 0 0 4',
  categoria: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  herramienta: 'M14 6l4 4 4-4a7 7 0 0 1-9 9L6 22l-4-4 7-7a7 7 0 0 1 9-9z',
  persona: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M4 21v-2a8 8 0 0 1 16 0v2',
  salir: 'M10 4H4v16h6 M9 12h12 M17 8l4 4-4 4',
  menu: 'M4 6h16 M4 12h16 M4 18h16',
  cerrar: 'M6 6l12 12 M18 6L6 18',
  flecha: 'M5 12h14 M14 7l5 5-5 5',
}

function Icono({ nombre, className = '' }) {
  return (
    <svg className={`icono ${className}`} viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.65" strokeLinecap="round"
      strokeLinejoin="round" aria-hidden="true" focusable="false">
      <path d={TRAZOS[nombre] || TRAZOS.herramienta} />
    </svg>
  )
}

function Marca({ clara = false }) {
  return (
    <div className={`marca${clara ? ' marca-clara' : ''}`}>
      <span className="marca-simbolo"><Icono nombre="herramienta" /></span>
      <div><strong>Taller mecánico</strong><span>Sistema de gestión</span></div>
    </div>
  )
}

async function solicitar(url, opciones = {}) {
  const respuesta = await fetch(url, {
    ...opciones,
    credentials: 'include',
    headers: { Accept: 'application/json', ...opciones.headers },
  })

  if (respuesta.status === 204) return null
  const esJson = respuesta.headers.get('content-type')?.includes('application/json')
  const datos = esJson ? await respuesta.json() : null

  if (!respuesta.ok) {
    const detalle = datos?.detail
    const campos = datos
      ? Object.entries(datos).map(([campo, mensajes]) => (
        `${campo}: ${Array.isArray(mensajes) ? mensajes.join(' ') : String(mensajes)}`
      )).join(' ')
      : ''
    const error = new Error(detalle || campos || `Error en la solicitud (${respuesta.status}).`)
    error.estado = respuesta.status
    throw error
  }

  if (!datos) throw new Error('El servidor no devolvió una respuesta JSON.')
  return datos
}

export default function App() {
  const [sesion, setSesion] = useState(null)
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [mostrarRegistro, setMostrarRegistro] = useState(false)
  const [mostrarClave, setMostrarClave] = useState(false)
  const [modulo, setModulo] = useState('inicio')
  const [ordenInicial, setOrdenInicial] = useState(null)
  const [vehiculoInicial, setVehiculoInicial] = useState(null)
  const [entradaOrdenes, setEntradaOrdenes] = useState(null)
  const [apertura, setApertura] = useState(0)
  const [menuAbierto, setMenuAbierto] = useState(false)
  const contenidoRef = useRef(null)

  useEffect(() => {
    let activo = true
    solicitar('/api/auth/sesion/')
      .then((datos) => { if (activo) setSesion(datos) })
      .catch((err) => { if (activo) setError(err.message) })
    return () => { activo = false }
  }, [])

  async function iniciarSesion(evento) {
    evento.preventDefault()
    if (ocupado) return
    const formulario = evento.currentTarget
    const datos = new FormData(formulario)
    setError('')
    setOcupado(true)

    try {
      const actual = await solicitar('/api/auth/sesion/')
      const resultado = await solicitar('/api/auth/login/', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': actual.csrfToken },
        body: JSON.stringify({ username: datos.get('username'), password: datos.get('password') }),
      })
      formulario.reset()
      setModulo('inicio')
      setOrdenInicial(null)
      setVehiculoInicial(null)
      setEntradaOrdenes(null)
      setMostrarRegistro(false)
      setMostrarClave(false)
      setMenuAbierto(false)
      setSesion(resultado)
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupado(false)
    }
  }

  async function cerrarSesion() {
    if (ocupado) return
    setError('')
    setOcupado(true)
    try {
      const actual = await solicitar('/api/auth/sesion/')
      const resultado = await solicitar('/api/auth/logout/', {
        method: 'POST',
        headers: { 'X-CSRFToken': actual.csrfToken },
      })
      setModulo('inicio')
      setOrdenInicial(null)
      setVehiculoInicial(null)
      setEntradaOrdenes(null)
      setMostrarRegistro(false)
      setMostrarClave(false)
      setMenuAbierto(false)
      setSesion(resultado)
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupado(false)
    }
  }

  function navegar(clave, orden = null, vehiculo = null, opciones = null) {
    setModulo(clave)
    setOrdenInicial(clave === 'ordenes' ? orden : null)
    setVehiculoInicial(clave === 'ordenes' ? vehiculo : null)
    setEntradaOrdenes(clave === 'ordenes' ? opciones : null)
    if (orden || vehiculo || opciones) setApertura((n) => n + 1)
    setMenuAbierto(false)
    contenidoRef.current?.focus({ preventScroll: true })
    window.scrollTo({ top: 0, behavior: 'instant' })
  }

  if (sesion === null) {
    return (
      <main className="pantalla-carga">
        <div className="tarjeta-carga">
          <Marca />
          <h1>Preparando tu espacio</h1>
          {error ? (
            <><p role="alert">{error}</p><button type="button" onClick={() => window.location.reload()}>Reintentar</button></>
          ) : <p role="status">Comprobando sesión…</p>}
        </div>
      </main>
    )
  }

  if (!sesion.autenticado) {
    return (
      <main className="acceso">
        <div className="acceso-presentacion">
          <Marca clara />
          <div className="acceso-mensaje">
            <span className="sobrelinea">GESTIÓN DEL TALLER</span>
            <h1>Tu taller,<br />en orden.</h1>
            <p>De la primera cita al último detalle de la reparación. Toda la información en un solo lugar.</p>
            <div className="acceso-funciones">
              <div><Icono nombre="orden" /><span>Órdenes y seguimiento</span></div>
              <div><Icono nombre="cajas" /><span>Refacciones e inventario</span></div>
              <div><Icono nombre="compra" /><span>Compras y pagos</span></div>
            </div>
          </div>
          <p className="acceso-pie">Organización para cada día de trabajo.</p>
        </div>

        <div className="acceso-formulario">
          <div className="acceso-caja">
            {mostrarRegistro ? (
              <Registro solicitar={solicitar} onVolver={() => {
                setMostrarRegistro(false)
                setError('')
              }} />
            ) : (
              <>
                <span className="sobrelinea">BIENVENIDO</span>
                <h2>Iniciar sesión</h2>
                <p className="texto-secundario">Ingresa tus datos para acceder al taller.</p>
                {error && <p role="alert">{error}</p>}
                <form onSubmit={iniciarSesion}>
                  <fieldset disabled={ocupado}>
                    <legend className="solo-lectores">Datos de acceso</legend>
                    <p><label htmlFor="username">Usuario</label>
                      <input id="username" name="username" autoComplete="username" maxLength={150} required />
                    </p>
                    <p><label htmlFor="password">Contraseña</label>
                      <span className="campo-clave">
                        <input id="password" name="password" type={mostrarClave ? 'text' : 'password'} autoComplete="current-password" required />
                        <button type="button" aria-pressed={mostrarClave} aria-controls="password" onClick={() => setMostrarClave((actual) => !actual)}>
                          {mostrarClave ? 'Ocultar' : 'Mostrar'}
                        </button>
                      </span>
                    </p>
                    <button className="boton-ingreso" type="submit">
                      {ocupado ? 'Ingresando…' : 'Entrar al taller'}<Icono nombre="flecha" />
                    </button>
                  </fieldset>
                </form>
                {sesion.registro_publico !== false && <div className="acceso-registro">
                  <span>¿Aún no tienes una cuenta?</span>
                  <button className="boton-texto" type="button" disabled={ocupado} onClick={() => { setError(''); setMostrarRegistro(true) }}>Crear una cuenta</button>
                </div>}
              </>
            )}
          </div>
        </div>
      </main>
    )
  }

  const actual = MODULOS.find((item) => item.clave === modulo) || MODULOS.find((item) => item.clave === 'inicio')
  const Modulo = actual.componente
  const inicial = String(sesion.usuario || 'U').charAt(0).toUpperCase()

  return (
    <div className="aplicacion">
      <a className="saltar-contenido" href="#contenido-principal">Saltar al contenido</a>
      <aside className={`barra-lateral${menuAbierto ? ' menu-abierto' : ''}`}>
        <div className="barra-marca">
          <Marca clara />
          <button className="boton-menu" type="button" aria-label={menuAbierto ? 'Cerrar menú' : 'Abrir menú'} aria-expanded={menuAbierto} aria-controls="navegacion-taller" onClick={() => setMenuAbierto((abierto) => !abierto)}>
            <Icono nombre={menuAbierto ? 'cerrar' : 'menu'} />
          </button>
        </div>
        <nav id="navegacion-taller" className="navegacion" aria-label="Módulos del taller" onKeyDown={(evento) => { if (evento.key === 'Escape') setMenuAbierto(false) }}>
          {GRUPOS.map((grupo) => (
            <div className="grupo-menu" key={grupo}>
              <p className="grupo-titulo">{grupo}</p>
              {MODULOS.filter((item) => item.grupo === grupo).map((item) => (
                <button key={item.clave} type="button" aria-pressed={modulo === item.clave} disabled={ocupado} onClick={() => navegar(item.clave)}>
                  <Icono nombre={item.icono} /><span>{item.titulo}</span>
                </button>
              ))}
            </div>
          ))}
        </nav>
        <div className="barra-pie"><span className="punto-marca" />Gestión del taller</div>
      </aside>

      <div className="espacio-trabajo">
        <header className="barra-superior">
          <div className="ruta-modulo"><span>Taller</span><span aria-hidden="true">/</span><strong>{actual.titulo}</strong></div>
          <BuscadorGlobal solicitar={solicitar} onAbrir={(resultado) => {
            if (resultado.tipo === 'orden') navegar('ordenes', { id_orden: resultado.id, seccion: 'resumen' })
            else navegar('ordenes', null, resultado)
          }} />
          <div className="sesion-usuario">
            <span className="avatar" aria-hidden="true">{inicial}</span>
            <span className="nombre-usuario">{sesion.usuario}</span>
            <button className="boton-salir" type="button" onClick={cerrarSesion} disabled={ocupado}>
              <Icono nombre="salir" /><span>{ocupado ? 'Procesando…' : 'Cerrar sesión'}</span>
            </button>
          </div>
        </header>

        <main id="contenido-principal" ref={contenidoRef} tabIndex={-1} className="contenido-principal">
          <div className="cabecera-pagina">
            <div><span className="sobrelinea">{actual.grupo}</span><h1>{actual.titulo}</h1><p>{actual.descripcion}</p></div>
            <span className="distintivo-modulo" aria-hidden="true"><Icono nombre={actual.icono} /></span>
          </div>
          {error && <p role="alert">{error}</p>}
          <div className="modulo-contenedor"><Modulo key={`${modulo}-${ordenInicial?.id_orden || ''}-${vehiculoInicial?.id_vehiculo || ''}-${entradaOrdenes?.vista || ''}-${Boolean(entradaOrdenes?.recibir)}-${apertura}`} solicitar={solicitar} sesion={sesion} ordenInicial={ordenInicial}
            vehiculoInicial={vehiculoInicial} onQuitarFiltro={() => navegar('ordenes')}
            vistaInicial={entradaOrdenes?.vista} recibirInicial={entradaOrdenes?.recibir}
            onRecibir={() => navegar('ordenes', null, null, { recibir: true })}
            onVerOrdenes={(vista) => navegar('ordenes', null, null, { vista })}
            onAbrirOrden={(orden) => navegar('ordenes', orden)} /></div>
          <footer className="pie-contenido">Taller mecánico<span>Gestión y seguimiento</span></footer>
        </main>
      </div>
    </div>
  )
}
