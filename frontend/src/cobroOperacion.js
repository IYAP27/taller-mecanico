import { rechazoDefinitivo } from './ejecucionOperacion.js'
export { rechazoDefinitivo }
export const rutasCobro = { cobro: '/api/pagos/', anulacion: '/api/anulaciones-pago/', reembolso: '/api/reembolsos/' }
export function espacioCobro(orden, usuario) { return `taller.cobros.v1.${usuario}.${orden}` }
export function leerCobro(storage, orden, usuario) {
  const raw = storage.getItem(espacioCobro(orden, usuario))
  if (!raw) return null
  const op = JSON.parse(raw)
  if (!op || !Object.hasOwn(rutasCobro, op.tipo) || op.payload?.id_orden !== orden || !op.payload.clave_operacion) {
    throw new Error('La operación financiera pendiente no es válida. Conserva la clave y consulta al administrador.')
  }
  return op
}
export function guardarCobro(storage, orden, usuario, op) {
  const key = espacioCobro(orden, usuario)
  const before = storage.getItem(key)
  const serialized = JSON.stringify(op)
  if (before && before !== serialized) throw new Error('Resuelve la operación financiera pendiente antes de registrar otra.')
  storage.setItem(key, serialized)
}
export function borrarCobro(storage, orden, usuario) { storage.removeItem(espacioCobro(orden, usuario)) }
// Solo para la vista previa/formulario. Los límites y cálculos definitivos son del servidor.
export function centavos(text) {
  if (!/^\d+(\.\d{1,2})?$/.test(String(text))) throw new Error('Indica un importe con hasta dos decimales.')
  const [whole, fraction = ''] = String(text).split('.')
  const value = Number(whole) * 100 + Number(fraction.padEnd(2, '0'))
  if (!Number.isSafeInteger(value)) throw new Error('Importe fuera del rango admitido por el formulario.')
  return value
}
export function importeAplicaciones(aplicaciones) {
  const sum = aplicaciones.reduce((total, a) => total + centavos(a.monto), 0)
  if (!Number.isSafeInteger(sum) || sum <= 0) throw new Error('Vincula al menos un pago con importe positivo.')
  return `${Math.floor(sum / 100)}.${String(sum % 100).padStart(2, '0')}`
}
