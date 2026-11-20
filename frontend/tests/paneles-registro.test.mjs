import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { cargarComponente } from './cargar-componente.mjs'
import { enfocarPanel } from '../src/enfocarPanel.js'

const noRequest = async () => { throw new Error('La prueba no debe conectarse a una API.') }

test('los módulos empiezan con el acceso específico de alta y sin formulario', async () => {
  for (const [nombre, boton] of [
    ['Clientes', 'Nuevo cliente'], ['Vehiculos', 'Registrar vehículo'], ['Mecanicos', 'Nuevo mecánico'],
    ['Servicios', 'Nuevo servicio'], ['Proveedores', 'Nuevo proveedor'], ['Categorias', 'Nueva categoría'],
    ['Refacciones', 'Nueva refacción'], ['Compras', 'Nueva compra'], ['AreasTaller', 'Nueva área'],
    ['Ordenes', 'Nueva orden'], ['Citas', 'Nueva cita'],
  ]) {
    const Component = (await import(await cargarComponente(nombre))).default
    const html = renderToStaticMarkup(createElement(Component, {
      solicitar: noRequest, sesion: { permisos_recepcion: { crear: true, consultar: true } },
    }))
    assert.ok(html.includes(`>${boton}</button>`), nombre)
    assert.doesNotMatch(html, /<form[ >]/, nombre)
    assert.match(html, /aria-expanded="false"/, nombre)
  }
})

test('el permiso de áreas se conserva al presentar el acceso de registro', async () => {
  const Component = (await import(await cargarComponente('AreasTaller'))).default
  const html = renderToStaticMarkup(createElement(Component, { solicitar: noRequest, sesion: { permisos_recepcion: { crear: false } } }))
  assert.doesNotMatch(html, /Nueva área|<form[ >]/)
})

test('las altas internas de cliente y vehículo siguen visibles', async () => {
  for (const nombre of ['Clientes', 'Vehiculos']) {
    const Component = (await import(await cargarComponente(nombre))).default
    const html = renderToStaticMarkup(createElement(Component, { solicitar: noRequest, soloAlta: true }))
    assert.match(html, /<form[ >]/)
    assert.match(html, /tabindex="-1"/)
  }
})

function destino({ reducido = false, oculto = false } = {}) {
  const llamadas = []
  const elemento = {
    style: {}, closest: () => oculto,
    focus: (opciones) => llamadas.push(['foco', opciones]),
    scrollIntoView: (opciones) => llamadas.push(['desplazamiento', opciones]),
    ownerDocument: {
      defaultView: {
        getComputedStyle: () => ({ position: 'sticky' }),
        matchMedia: () => ({ matches: reducido }),
      },
      querySelectorAll: () => [{ getBoundingClientRect: () => ({ top: 0, bottom: 90 }) }],
    },
  }
  return { elemento, llamadas }
}

test('enfoca sin salto adicional y deja margen para una barra fija', () => {
  const { elemento, llamadas } = destino()
  enfocarPanel(elemento)
  assert.equal(elemento.style.scrollMarginTop, '106px')
  assert.deepEqual(llamadas, [
    ['foco', { preventScroll: true }],
    ['desplazamiento', { block: 'start', inline: 'nearest', behavior: 'smooth' }],
  ])
})

test('respeta movimiento reducido y no enfoca paneles ocultos', () => {
  const { elemento, llamadas } = destino({ reducido: true })
  enfocarPanel(elemento)
  assert.equal(llamadas[1][1].behavior, 'instant')
  const oculto = destino({ oculto: true })
  enfocarPanel(oculto.elemento)
  enfocarPanel(null)
  assert.deepEqual(oculto.llamadas, [])
})
