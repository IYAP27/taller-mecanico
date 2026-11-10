import { test } from 'node:test'
import assert from 'node:assert/strict'
import { leerOperacion, guardarOperacion, borrarOperacion, rechazoDefinitivo } from '../src/ejecucionOperacion.js'
function memoria() {
  const data = new Map()
  return { getItem: (key) => data.get(key) ?? null, setItem: (key, value) => data.set(key, value), removeItem: (key) => data.delete(key) }
}
const payload = { id_orden: 7, id_partida: 15, cantidad: 2, clave_operacion: '9227ba04-7b1a-4ce1-a7d8-2d169502bf14', confirmar_compatibilidad: true, observacion_compatibilidad: 'Prueba ficticia' }
test('recupera exactamente la petición y clave después de recrear la vista', () => {
  const storage = memoria()
  guardarOperacion(storage, 7, 4, payload)
  assert.deepEqual(leerOperacion(storage, 7, 4), payload)
  guardarOperacion(storage, 7, 4, leerOperacion(storage, 7, 4))
  assert.deepEqual(leerOperacion(storage, 7, 4), payload)
})
test('no reemplaza una operación pendiente por un segundo clic con otra clave o cantidad', () => {
  const storage = memoria(); guardarOperacion(storage, 7, 4, payload)
  assert.throws(() => guardarOperacion(storage, 7, 4, { ...payload, cantidad: 1 }))
  assert.throws(() => guardarOperacion(storage, 7, 4, { ...payload, clave_operacion: 'otra' }))
  assert.deepEqual(leerOperacion(storage, 7, 4), payload)
})
test('separa operaciones por orden y cuenta y solo limpia la confirmada', () => {
  const storage = memoria(); guardarOperacion(storage, 7, 4, payload)
  assert.equal(leerOperacion(storage, 7, 8), null); assert.equal(leerOperacion(storage, 8, 4), null)
  borrarOperacion(storage, 7, 8); assert.deepEqual(leerOperacion(storage, 7, 4), payload)
  borrarOperacion(storage, 7, 4); assert.equal(leerOperacion(storage, 7, 4), null)
})
test('un fallo de red, respuesta inválida, sesión o 500 se consideran inciertos', () => {
  for (const error of [new TypeError('Red'),new SyntaxError('JSON'),{ estado: 500 },{ estado: 401 },{ estado: 403 }]) assert.equal(rechazoDefinitivo(error), false)
  for (const estado of [400,404,409]) assert.equal(rechazoDefinitivo({ estado }), true)
})

test('conserva también un ajuste completo sin sustituirlo por una nueva ejecución', () => {
  const storage = memoria()
  const adjustment = { id_orden: 7, id_ejecucion: 12, tipo: 'devolucion_fisica', cantidad: 1, motivo: 'Ficticio', condicion: 'danada', clave_operacion: payload.clave_operacion }
  guardarOperacion(storage, 7, 4, adjustment)
  assert.deepEqual(leerOperacion(storage, 7, 4), adjustment)
  assert.throws(() => guardarOperacion(storage, 7, 4, payload))
  borrarOperacion(storage, 7, 4)
  guardarOperacion(storage, 7, 4, payload)
  assert.deepEqual(leerOperacion(storage, 7, 4), payload)
})
test('no interpreta una petición con dos orígenes como una operación válida', () => {
  const storage = memoria()
  guardarOperacion(storage, 7, 4, { ...payload, id_ejecucion: 12 })
  assert.throws(() => leerOperacion(storage, 7, 4))
})
