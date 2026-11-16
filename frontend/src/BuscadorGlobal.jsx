import { useEffect, useId, useRef, useState } from 'react'

export default function BuscadorGlobal({ solicitar, onAbrir }) {
  const [consulta, setConsulta] = useState('')
  const [respuesta, setRespuesta] = useState(null)
  const [abierto, setAbierto] = useState(false)
  const [activo, setActivo] = useState(-1)
  const [revision, setRevision] = useState(0)
  const contenedor = useRef(null)
  const input = useRef(null)
  const id = useId()
  const query = consulta.trim()
  const estado = !query ? 'inicio' : respuesta?.query !== query ? 'cargando' : respuesta.estado
  const resultados = estado === 'correcto' ? respuesta.resultados : []

  useEffect(() => {
    if (!query) return
    const controller = new AbortController()
    const timer = setTimeout(() => {
      solicitar(`/api/buscar/?q=${encodeURIComponent(query)}`, { signal: controller.signal })
        .then((datos) => {
          if (!Array.isArray(datos?.resultados)) throw new Error('La respuesta de búsqueda no es válida.')
          if (!controller.signal.aborted) setRespuesta({ query, estado: 'correcto', resultados: datos.resultados })
        })
        .catch((error) => {
          if (!controller.signal.aborted) setRespuesta({ query, estado: 'error', error: error.message })
        })
    }, 250)
    return () => { clearTimeout(timer); controller.abort() }
  }, [query, revision, solicitar])

  useEffect(() => {
    function cerrar(evento) {
      if (!contenedor.current?.contains(evento.target)) setAbierto(false)
    }
    document.addEventListener('pointerdown', cerrar)
    return () => document.removeEventListener('pointerdown', cerrar)
  }, [])

  function seleccionar(resultado) {
    setAbierto(false)
    setActivo(-1)
    onAbrir(resultado)
  }

  function teclado(evento) {
    if (evento.key === 'Escape') { setAbierto(false); setActivo(-1); return }
    if (evento.key === 'ArrowDown' || evento.key === 'ArrowUp') {
      evento.preventDefault()
      setAbierto(true)
      if (resultados.length) {
        const next = evento.key === 'ArrowDown'
          ? (activo + 1) % resultados.length : (activo <= 0 ? resultados.length - 1 : activo - 1)
        setActivo(next)
        document.getElementById(`${id}-${next}`)?.scrollIntoView({ block: 'nearest' })
      }
    }
    if (evento.key === 'Enter') {
      evento.preventDefault()
      if (abierto && resultados.length) seleccionar(resultados[activo < 0 ? 0 : activo])
      else setAbierto(true)
    }
  }

  return <div ref={contenedor} className="buscador-global" role="search" aria-label="Búsqueda del taller"
    onKeyDown={(evento) => { if (evento.key === 'Escape') { setAbierto(false); setActivo(-1) } }}
    onBlur={(evento) => { if (!evento.currentTarget.contains(evento.relatedTarget)) setAbierto(false) }}>
    <label htmlFor={`${id}-entrada`}>Buscar placa o folio</label>
    <div className="buscador-campo">
      <input ref={input} id={`${id}-entrada`} type="text" role="combobox" autoComplete="off" maxLength={64}
        placeholder="Placa, orden # o recepción" value={consulta} aria-expanded={abierto}
        aria-controls={abierto ? `${id}-lista` : undefined} aria-autocomplete="list" aria-describedby={abierto ? `${id}-ayuda` : undefined}
        aria-activedescendant={abierto && activo >= 0 && resultados[activo] ? `${id}-${activo}` : undefined}
        onChange={(evento) => { setConsulta(evento.target.value); setRespuesta(null); setAbierto(true); setActivo(-1) }}
        onFocus={() => setAbierto(true)} onKeyDown={teclado} />
      {consulta && <button type="button" aria-label="Limpiar búsqueda" onClick={() => {
        setConsulta(''); setRespuesta(null); setActivo(-1); setAbierto(true); input.current?.focus()
      }}>×</button>}
    </div>
    {abierto && <div className="buscador-panel">
      <p id={`${id}-ayuda`} className="buscador-ayuda">Usa ↑ y ↓ para elegir, Enter para abrir y Esc para cerrar.</p>
      <div role="status" aria-live="polite">
        {estado === 'inicio' && <p>Escribe una placa completa o parcial, un número de orden o un folio de recepción.</p>}
        {estado === 'cargando' && <p>Buscando…</p>}
        {estado === 'correcto' && <p>{resultados.length ? `${resultados.length} resultados (máximo 8).` : 'Sin resultados para esta búsqueda.'}</p>}
      </div>
      {estado === 'error' && <>
        <p role="alert">No se pudo buscar. {respuesta.error}</p>
        <button type="button" onClick={() => { setRespuesta(null); setActivo(-1); setRevision((n) => n + 1) }}>Reintentar búsqueda</button>
      </>}
      <ul id={`${id}-lista`} role="listbox" aria-label="Resultados de búsqueda" aria-busy={estado === 'cargando'}>
        {resultados.map((resultado, indice) => <li key={`${resultado.tipo}-${resultado.id}`} role="presentation">
          <button id={`${id}-${indice}`} type="button" role="option" tabIndex={-1} aria-selected={activo === indice}
            onMouseDown={(evento) => evento.preventDefault()} onMouseEnter={() => setActivo(indice)} onClick={() => seleccionar(resultado)}>
            <strong>{resultado.placas} · {resultado.folio || 'Vehículo'}</strong>
            <span>{resultado.vehiculo}</span>
            {resultado.folio_recepcion && <span>Recepción {resultado.folio_recepcion}</span>}
            {resultado.estado && <span>Reparación: {resultado.estado}</span>}
            <span className="buscador-destino">{resultado.tipo === 'orden' ? 'Abrir detalle de la orden' : 'Consultar órdenes del vehículo'}</span>
          </button>
        </li>)}
      </ul>
    </div>}
  </div>
}
