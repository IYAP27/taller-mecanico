export default function AccesosRevisionOrden({ permisos, permisosCobros, onIrA, destacarCobros = false }) {
  if (!permisos?.consultar && !permisosCobros?.consultar) return null
  return <nav className="orden-secciones" aria-label="Revisar información de la orden">
    {permisos?.consultar && <button type="button" onClick={() => onIrA('ejecucion')}>Revisar Ejecución</button>}
    {permisosCobros?.consultar && <button type="button" className={destacarCobros ? 'boton-primario' : undefined} onClick={() => onIrA('pagos')}>{destacarCobros ? 'Ir a Cobros' : 'Revisar Cobros'}</button>}
    {permisos?.consultar && <button type="button" onClick={() => onIrA('ubicacion')}>Revisar Ubicación</button>}
  </nav>
}
