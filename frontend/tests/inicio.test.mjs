import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { Children, createElement, isValidElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { transformWithOxc } from 'vite'

const path = new URL('../src/Inicio.jsx', import.meta.url)
const { code } = await transformWithOxc(await readFile(path, 'utf8'), path.pathname, { lang: 'jsx', jsx: { runtime: 'automatic' } })
const source = code.replace(/from (["'])(react(?:\/jsx-runtime)?)\1/g,
  (_, _quote, name) => `from ${JSON.stringify(import.meta.resolve(name))}`)
const { default: Inicio, AccesosInicio } = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`)
const datos = {
  recibir_vehiculo: { permitido: true },
  en_curso: { permitido: true, cantidad: 3, motivo: '' },
  listos_entrega: { permitido: true, cantidad: 2, motivo: '' },
}
function botones(node) {
  if (!isValidElement(node)) return []
  return [node.type === 'button' ? [node] : [], ...Children.toArray(node.props.children).map(botones)].flat()
}
function render(overrides = {}) {
  return renderToStaticMarkup(createElement(AccesosInicio, { datos, cargando: false, onRecibir() {}, onVerOrdenes() {}, ...overrides }))
}

test('las tarjetas conservan sus conteos y abren el filtro correspondiente', () => {
  const visitas = []
  const tree = AccesosInicio({ datos, cargando: false, onRecibir: () => visitas.push('recibir'), onVerOrdenes: (filtro) => visitas.push(filtro) })
  const actions = botones(tree)
  assert.equal(actions.length, 3)
  for (const button of actions) { assert.equal(button.props.disabled, false); button.props.onClick() }
  assert.deepEqual(visitas, ['recibir', 'en_curso', 'listos_entrega'])
  assert.match(render(), /Órdenes en curso: 3/)
  assert.match(render(), /Vehículos listos para entregar: 2/)
})
test('una cuenta limitada ve el motivo y no recibe un cero ficticio para entrega', () => {
  const limited = { ...datos, recibir_vehiculo: { permitido: false }, listos_entrega: { permitido: false, cantidad: null, motivo: 'Necesitas permiso de consulta de recepción.' } }
  const actions = botones(AccesosInicio({ datos: limited, cargando: false }))
  assert.deepEqual(actions.map((button) => button.props.disabled), [true, false, true])
  const html = render({ datos: limited })
  assert.match(html, /Necesitas permiso de consulta de recepción/)
  assert.match(html, /inicio-cantidad">—/)
  assert.doesNotMatch(html, /listos para entregar: 0/)
})
test('la consulta de entrega no habilita recibir vehículos', () => {
  const readonly = { ...datos, recibir_vehiculo: { permitido: false } }
  assert.deepEqual(botones(AccesosInicio({ datos: readonly, cargando: false })).map((b) => b.props.disabled), [true, false, false])
})
test('los conteos vacíos reales se muestran como cero y permiten abrir el listado', () => {
  const empty = { ...datos, en_curso: { permitido: true, cantidad: 0 }, listos_entrega: { permitido: true, cantidad: 0 } }
  assert.match(render({ datos: empty }), /Órdenes en curso: 0/)
  assert.match(render({ datos: empty }), /listos para entregar: 0/)
  assert.equal(botones(AccesosInicio({ datos: empty, cargando: false })).some((b) => b.props.disabled), false)
})
test('la carga no inventa conteos ni duplica el título Inicio de la página', () => {
  const html = renderToStaticMarkup(createElement(Inicio, { solicitar() { throw new Error('No consultar datos al renderizar') } }))
  assert.match(html, /role="status"/)
  assert.match(html, /Consultando órdenes/)
  assert.doesNotMatch(html, /<h[12]/)
  assert.doesNotMatch(html, /listos para entregar: 0/)
  assert.equal(botones(AccesosInicio({ datos: null, cargando: true })).every((b) => b.props.disabled), true)
})
