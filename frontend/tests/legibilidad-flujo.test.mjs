import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { transformWithOxc } from 'vite'
import { accionPrincipalOrden } from '../src/accionPrincipalOrden.js'

// Renderiza el JSX real y sus formularios compartidos con datos ficticios, sin abrir conexiones.
const cache = new Map()
async function cargar(name) {
  if (cache.has(name)) return cache.get(name)
  const path = new URL(`../src/${name}.jsx`, import.meta.url)
  const { code } = await transformWithOxc(await readFile(path, 'utf8'), path.pathname, { lang: 'jsx', jsx: { runtime: 'automatic' } })
  let moduleCode = code
  for (const match of [...code.matchAll(/from (["'])([^"']+)\1/g)]) {
    const specifier = match[2]
    const target = specifier.startsWith('react') ? import.meta.resolve(specifier) : specifier.startsWith('./')
      ? specifier.endsWith('.js') ? new URL(specifier, path).href : await cargar(specifier.slice(2)) : specifier
    moduleCode = moduleCode.replace(match[0], `from ${JSON.stringify(target)}`)
  }
  const url = `data:text/javascript;base64,${Buffer.from(moduleCode).toString('base64')}`
  cache.set(name, url)
  return url
}
async function component(name) { return (await import(await cargar(name))).default }
const noRequest = async () => { throw new Error('No se permiten peticiones en la prueba de render.') }
const receiver = { consultar: true, crear: true }
const finance = { consultar: true }
const basic = { orden: { estado: 'Pendiente', id_mecanico: null }, resumen: { saldo_pendiente: '100.00', saldo_a_favor: '0.00' }, permisos: receiver, permisosCobros: finance }

test('la asignación pendiente tiene prioridad cuando la cuenta puede asignar', () => {
  assert.equal(accionPrincipalOrden(basic), 'asignar')
})
test('el cobro se destaca solo para quien puede consultar Cobros y tiene saldo por resolver', () => {
  const input = { ...basic, orden: { estado: 'Terminada', id_mecanico: 1 } }
  assert.equal(accionPrincipalOrden(input), 'cobros')
  assert.equal(accionPrincipalOrden({ ...input, permisosCobros: { consultar: false } }), null)
  assert.equal(accionPrincipalOrden({ ...input, resumen: { saldo_pendiente: '0.00', saldo_a_favor: '10.00' } }), 'cobros')
})
test('la entrega se destaca solo si la orden está cerrada y la API la permite; entregadas no tienen otra acción principal', () => {
  const input = { ...basic, orden: { estado: 'Cancelada', id_mecanico: null }, resumen: { saldo_pendiente: '0.00', saldo_a_favor: '0.00' }, ciclo: { acciones: { entregar: { disponible: true } } } }
  assert.equal(accionPrincipalOrden(input), 'entregar')
  assert.equal(accionPrincipalOrden({ ...input, ciclo: { ...input.ciclo, entregada: true } }), null)
  assert.equal(accionPrincipalOrden({ ...input, ciclo: { ...input.ciclo, historial: [{ tipo: 'entregar' }] } }), null)
  assert.equal(accionPrincipalOrden({ ...input, permisos: { consultar: true, crear: false } }), null)
})
test('el acceso financiero destacado tiene texto claro y respeta el permiso', async () => {
  const Component = await component('AccesosRevisionOrden')
  const html = renderToStaticMarkup(createElement(Component, { permisos: receiver, permisosCobros: finance, destacarCobros: true, onIrA() {} }))
  assert.match(html, /class="boton-primario"[^>]*>Ir a Cobros/)
})
test('Clientes reutiliza sus campos y validaciones en alta contextual sin tabla ni peticiones de listado', async () => {
  const Component = await component('Clientes')
  const html = renderToStaticMarkup(createElement(Component, { solicitar: noRequest, soloAlta: true, onGuardado() {}, onCancelar() {} }))
  for (const field of ['cliente-nombre', 'cliente-apellidos', 'cliente-telefono', 'cliente-codigo-postal']) assert.ok(html.includes(`id="${field}"`))
  assert.match(html, /pattern="\[0-9\]\{5\}"/)
  assert.match(html, /Volver al vehículo sin guardar cliente/)
  assert.doesNotMatch(html, /<table|Cargando clientes/)
})
test('alta de vehículo ofrece cliente y retorno; recepción permite dar de alta aun sin vehículos previos', async () => {
  const Vehicle = await component('Vehiculos')
  const html = renderToStaticMarkup(createElement(Vehicle, { solicitar: noRequest, soloAlta: true, onGuardado() {}, onCancelar() {} }))
  assert.match(html, /Registrar cliente/)
  assert.match(html, /Volver a recepción sin guardar vehículo/)
  assert.doesNotMatch(html, /<table/)
  const Reception = await component('RecibirVehiculo')
  const reception = renderToStaticMarkup(createElement(Reception, { vehiculos: [], solicitar: noRequest, onGuardada() {}, onCerrar() {} }))
  assert.match(reception, /<button type="button">Registrar vehículo<\/button>/)
  assert.match(reception, /recepcion-motivo/)
  assert.match(reception, /recepcion-fotos/)
})
