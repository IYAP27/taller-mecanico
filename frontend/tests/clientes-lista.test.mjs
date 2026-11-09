import { test } from 'node:test'
import assert from 'node:assert/strict'
import { Buffer } from 'node:buffer'
import { readFile } from 'node:fs/promises'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { transformWithOxc } from 'vite'

// Compilar el JSX real sin arrancar otro Vite ni abrir puertos.
const sourcePath = new URL('../src/Clientes.jsx', import.meta.url)
const { code } = await transformWithOxc(await readFile(sourcePath, 'utf8'), sourcePath.pathname, {
  lang: 'jsx', jsx: { runtime: 'automatic' },
})
const moduleCode = code.replace(/from (["'])(react(?:\/jsx-runtime)?)\1/g,
  (_, _quote, name) => `from ${JSON.stringify(import.meta.resolve(name))}`)
const { ListaClientes } = await import(`data:text/javascript;base64,${Buffer.from(moduleCode).toString('base64')}`)

function render(props) {
  return renderToStaticMarkup(createElement(ListaClientes, {
    clientes: [], ocupado: false, onReintentar() {}, onEditar() {}, onEliminar() {},
    ...props,
  }))
}

test('una carga fallida muestra el error y reintento, sin afirmar que no hay clientes', () => {
  const html = render({ estado: 'error', error: 'Error en la solicitud (500).' })
  assert.match(html, /role="alert"/)
  assert.match(html, /Error en la solicitud \(500\)/)
  assert.match(html, /Reintentar/)
  assert.doesNotMatch(html, /No hay clientes registrados|<table/)
})

test('la carga pendiente no se presenta como un resultado vacío', () => {
  const html = render({ estado: 'cargando' })
  assert.match(html, /Cargando clientes/)
  assert.doesNotMatch(html, /No hay clientes registrados/)
})

test('solo una consulta exitosa sin resultados muestra el mensaje de lista vacía', () => {
  assert.match(render({ estado: 'correcta' }), /No hay clientes registrados/)
})

test('una consulta exitosa con resultados muestra los datos ficticios', () => {
  const html = render({
    estado: 'correcta',
    clientes: [{ id_cliente: 1, nombre: 'Cliente Ficticio', telefono: '5550000000' }],
  })
  assert.match(html, /<table/)
  assert.match(html, /Cliente Ficticio/)
  assert.doesNotMatch(html, /No hay clientes registrados|role="alert"/)
})

test('un fallo de recarga se muestra aunque hubiera resultados anteriores', () => {
  const html = render({
    estado: 'error', error: 'Error en la solicitud (500).',
    clientes: [{ id_cliente: 1, nombre: 'Cliente Ficticio', telefono: '5550000000' }],
  })
  assert.match(html, /Error en la solicitud \(500\)/)
  assert.doesNotMatch(html, /<table|No hay clientes registrados/)
})
