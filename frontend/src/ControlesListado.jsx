import { useId, useRef } from 'react'

export default function ControlesListado({ listado, cargando, ocupado = false, onActualizar, error = '' }) {
  const id = useId()
  const enviando = useRef(false)
  // El bloqueo inmediato evita dos actualizaciones antes del siguiente render.
  function actualizar() {
    if (enviando.current || cargando || ocupado) return
    enviando.current = true
    onActualizar()
    queueMicrotask(() => { enviando.current = false })
  }
  return <div className="controles-listado" aria-label="Búsqueda y páginas del listado">
    <div className="listado-herramientas">
      <p className="listado-busqueda"><label htmlFor={`${id}-buscar`}>Buscar en este módulo</label>
        <input id={`${id}-buscar`} type="search" value={listado.busqueda} onChange={(e) => listado.buscar(e.target.value)} aria-describedby={`${id}-ayuda`} />
</p>
      {listado.configuracion.filtros?.map(({ campo, etiqueta, valores }) => <p key={campo}>
        <label htmlFor={`${id}-${campo}`}>{etiqueta}</label>
        <select id={`${id}-${campo}`} value={listado.filtros[campo] || ''} onChange={(e) => listado.filtrar(campo,e.target.value)}>
          <option value="">Todos</option>{valores.map(([valor, nombre]) => <option key={valor} value={valor}>{nombre}</option>)}
        </select>
      </p>)}
      <p className="listado-tamano"><label htmlFor={`${id}-tamano`}>Registros por página</label><select id={`${id}-tamano`} value={listado.tamano} onChange={(e) => listado.cambiarTamano(e.target.value)}>
        {[10,25,50].map((n) => <option key={n} value={n}>{n}</option>)}
      </select></p>
      <button type="button" disabled={cargando || ocupado} onClick={actualizar}>{cargando ? 'Actualizando…' : 'Actualizar listado'}</button>
    </div>
    <small id={`${id}-ayuda`}>{listado.configuracion.ayuda}. Se busca en todos los registros accesibles.</small>
    {cargando && <p role="status">Consultando listado…</p>}
    {error && <p role="alert">No se pudo actualizar el listado. {error}</p>}
    {!cargando && !error && <nav className="listado-paginas" aria-label="Páginas del listado">
      <button type="button" disabled={ocupado || listado.pagina === 1} onClick={() => listado.irA(listado.pagina-1)}>Anterior</button>
      <span aria-live="polite">Página {listado.pagina} de {listado.paginas} · {listado.total} registros</span>
      <button type="button" disabled={ocupado || listado.pagina === listado.paginas} onClick={() => listado.irA(listado.pagina+1)}>Siguiente</button>
      {listado.total === 0 && <p>No hay resultados para esta búsqueda y filtros.</p>}
    </nav>}
  </div>
}
