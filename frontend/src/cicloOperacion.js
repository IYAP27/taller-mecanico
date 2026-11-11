export { rechazoDefinitivo } from './ejecucionOperacion.js'
export function espacioCiclo(orden, usuario) { return `taller.ciclo.v1.${usuario}.${orden}` }
export function leerCiclo(storage, orden, usuario) {
  const raw = storage.getItem(espacioCiclo(orden, usuario))
  if (!raw) return null
  const op = JSON.parse(raw)
  if (!op || op.id_orden !== orden || !['terminar', 'cancelar', 'entregar'].includes(op.tipo) || !op.clave_operacion) {
    throw new Error('La operación pendiente no es válida. Conserva la clave y consulta al administrador.')
  }
  return op
}
export function guardarCiclo(storage, orden, usuario, op) {
  const key = espacioCiclo(orden, usuario)
  const previous = storage.getItem(key)
  const body = JSON.stringify(op)
  if (previous && previous !== body) throw new Error('Resuelve la operación pendiente antes de preparar otra.')
  storage.setItem(key, body)
}
export function borrarCiclo(storage, orden, usuario) { storage.removeItem(espacioCiclo(orden, usuario)) }
