// Una solicitud persistida conserva exactamente su clave y cuerpo al reintentar.
export function espacioOperacion(orden, usuario) { return `taller.ejecucion.v1.${usuario}.${orden}` }
export function leerOperacion(storage, orden, usuario) {
  const raw = storage.getItem(espacioOperacion(orden, usuario))
  if (!raw) return null
  const operation = JSON.parse(raw)
  if (operation.id_orden !== orden || !operation.clave_operacion || (!operation.id_partida && !operation.id_ejecucion) || (operation.id_partida && operation.id_ejecucion) || !operation.cantidad) {
    throw new Error('La operación pendiente no es válida. Conserva la clave y consulta al administrador.')
  }
  return operation
}
export function guardarOperacion(storage, orden, usuario, payload) {
  const key = espacioOperacion(orden, usuario)
  const existing = storage.getItem(key)
  const serialized = JSON.stringify(payload)
  if (existing && existing !== serialized) throw new Error('Resuelve la operación pendiente antes de registrar otra.')
  storage.setItem(key, serialized)
}
export function borrarOperacion(storage, orden, usuario) { storage.removeItem(espacioOperacion(orden, usuario)) }
export function rechazoDefinitivo(error) { return [400, 404, 405, 409, 422].includes(error.estado) }
