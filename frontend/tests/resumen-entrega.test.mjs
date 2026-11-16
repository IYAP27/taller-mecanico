import { test } from 'node:test'
import assert from 'node:assert/strict'
import { Buffer } from 'node:buffer'
import { readFile } from 'node:fs/promises'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { transformWithOxc } from 'vite'

async function cargarComponente(name) {
  const path = new URL(`../src/${name}.jsx`, import.meta.url)
  const { code } = await transformWithOxc(await readFile(path, 'utf8'), path.pathname, {
    lang: 'jsx', jsx: { runtime: 'automatic' },
  })
  const moduleCode = code.replace(/from (["'])([^"']+)\1/g, (match, _quote, specifier) => {
    if (specifier.startsWith('react')) return `from ${JSON.stringify(import.meta.resolve(specifier))}`
    if (specifier.startsWith('./')) return `from ${JSON.stringify(new URL(`${specifier}.js`, path).href)}`
    return match
  })
  return (await import(`data:text/javascript;base64,${Buffer.from(moduleCode).toString('base64')}`)).default
}
const CicloOrden = await cargarComponente('CicloOrden')
const AccesosRevisionOrden = await cargarComponente('AccesosRevisionOrden')
const entrega = {
  clave_operacion: 'entrega-ficticia', tipo: 'entregar', fecha: '2026-11-10T18:30:00Z',
  usuario: 1, estado_anterior: 'Terminada', estado_resultante: 'Terminada',
  recibe_nombre: 'Persona Ficticia', observacion: '', motivo: '', id_salida: 7,
  contexto: { salida_generada: true, pendientes_sin_ejecutar: [] },
}
const base = {
  id_orden: 1, usuario_actual: 1, estado_orden: 'Terminada', entregada: true,
  avisos: [], ubicacion: { situacion: 'fuera' }, pendientes_autorizados: [], historial: [entrega],
  siguiente_paso: 'Entrega registrada. Consulta su historial; no se requiere otra salida física.',
  acciones: Object.fromEntries(['terminar', 'cancelar', 'entregar'].map((tipo) => [tipo, {
    disponible: false, motivos: ['La entrega ya está registrada; no se repite ni se reabre la orden.'],
  }])),
}
const render = (datos) => renderToStaticMarkup(createElement(CicloOrden, {
  datos, solicitar: async () => { throw new Error('La comprobación de render no debe enviar peticiones.') }, onActualizado() {},
}))

test('orden entregada muestra un único aviso con fecha y receptor, sin acciones terminales ni bloqueos', () => {
  const html = render(base)
  assert.equal((html.match(/Entrega registrada/g) || []).length, 1)
  assert.match(html, /role="status"/)
  assert.ok(html.includes(new Date(entrega.fecha).toLocaleString('es-MX')))
  assert.match(html, /Recibió: .*Persona Ficticia/)
  assert.doesNotMatch(html, /<button[^>]*>(Terminar reparación|Cancelar orden|Registrar entrega)<\/button>/)
  assert.doesNotMatch(html, /La entrega ya está registrada|Siguiente paso:/)
  assert.match(html, /Historial de cierre y entrega/)
})

test('una entrega presente en el historial oculta las acciones aunque el indicador llegue desactualizado', () => {
  const html = render({ ...base, entregada: false })
  assert.equal((html.match(/Entrega registrada/g) || []).length, 1)
  assert.doesNotMatch(html, /ciclo-acciones|Entrega: sin registrar/)
})

test('orden pendiente de entrega conserva saldo pendiente y los motivos para avanzar', () => {
  const html = render({
    ...base, entregada: false, historial: [], ubicacion: { situacion: 'en_taller', area: 'Área Ficticia' },
    siguiente_paso: 'Revisar Cobros para resolver el saldo.',
    acciones: {
      terminar: { disponible: false, motivos: ['Asigna un mecánico antes de terminar la reparación.'] },
      cancelar: { disponible: false, motivos: ['Hay cargos netos por resolver. Revisa Ejecución.'] },
      entregar: { disponible: false, motivos: ['Hay saldo pendiente: revisa Cobros antes de entregar.'] },
    },
  })
  assert.doesNotMatch(html, /Entrega registrada/)
  assert.match(html, /Siguiente paso:/)
  assert.match(html, /Asigna un mecánico/)
  assert.match(html, /Hay saldo pendiente: revisa Cobros antes de entregar/)
  for (const label of ['Terminar reparación', 'Cancelar orden', 'Registrar entrega']) {
    assert.ok(html.includes(`<button type="button" disabled="">${label}</button>`))
  }
})

test('Recepción conserva accesos a ejecución y ubicación sin mostrar Cobros sin permiso', () => {
  const html = renderToStaticMarkup(createElement(AccesosRevisionOrden, {
    permisos: { consultar: true }, permisosCobros: { consultar: false }, onIrA() {},
  }))
  assert.match(html, /Revisar Ejecución/)
  assert.match(html, /Revisar Ubicación/)
  assert.doesNotMatch(html, /Revisar Cobros/)
})

test('Cobros puede revisar sus pagos sin recibir enlaces a ejecución o ubicación', () => {
  const html = renderToStaticMarkup(createElement(AccesosRevisionOrden, {
    permisos: { consultar: false }, permisosCobros: { consultar: true }, onIrA() {},
  }))
  assert.match(html, /Revisar Cobros/)
  assert.doesNotMatch(html, /Revisar Ejecución|Revisar Ubicación/)
})

test('cuenta con ambos permisos ve los tres accesos; sin permisos no se muestran', () => {
  const all = renderToStaticMarkup(createElement(AccesosRevisionOrden, {
    permisos: { consultar: true }, permisosCobros: { consultar: true }, onIrA() {},
  }))
  assert.equal((all.match(/<button /g) || []).length, 3)
  assert.equal(renderToStaticMarkup(createElement(AccesosRevisionOrden, { onIrA() {} })), '')
})
