import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
const css = (await Promise.all(['index.css', 'App.css'].map((p) => readFile(new URL(`../src/${p}`, import.meta.url), 'utf8')))).join('\n')
const vars = Object.fromEntries([...css.matchAll(/(--[\w-]+):\s*(#[0-9a-f]{3,6});/gi)].map((m) => [m[1], m[2]]))
function luminancia(color) {
  let hex = color.slice(1)
  if (hex.length === 3) hex = hex.split('').map((c) => c + c).join('')
  return [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4).reduce((sum, c, i) => sum + c * [.2126, .7152, .0722][i], 0)
}
const ratio = (a, b) => (Math.max(luminancia(a), luminancia(b)) + .05) / (Math.min(luminancia(a), luminancia(b)) + .05)
const pairs = []
for (const bg of ['#ffffff', '#f9fafb', '#fcfcfd', '#f3f4f6', '#f4f5f7', '#fcf8f9', '#fdf0f1', '#f8f9fb', '#eef0f3']) {
  for (const fg of [vars['--texto'], vars['--secundario']]) pairs.push([fg, bg])
}
for (const bg of [vars['--primario'], vars['--primario-hover']]) pairs.push(['#ffffff', bg])
pairs.push(['#5f6773', '#ffffff'], ['#626b79', '#f8f9fb'], [vars['--secundario'], '#eef0f3'], [vars['--primario'], '#ffffff'], [vars['--primario'], vars['--primario-suave']], ['#166347', '#eef9f3'], ['#166347', '#f4f5f7'], ['#881b2b', '#fff1f3'])
for (const fg of ['#cdd1dc', '#a7adbd', '#b7bcc9']) pairs.push([fg, '#1e2029'])
for (const fg of ['#ffffff', '#c7c5ce', '#ede9ef', '#b4aebc', '#f0b1ba']) pairs.push([fg, '#25212a'])
for (const bg of ['#2c2f3b', '#343744']) pairs.push(['#ffffff', bg])
for (const bg of ['#ffffff', '#f3f4f6', '#fcf8f9']) pairs.push(['#374151', bg])
test('la paleta compartida mantiene contraste mínimo 4.5:1, incluidos botones y estados', () => {
  for (const [fg, bg] of pairs) assert.ok(ratio(fg, bg) >= 4.5, `${fg} sobre ${bg}: ${ratio(fg, bg).toFixed(2)}:1`)
  console.log(`Contraste de ${pairs.length} pares: mínimo ${Math.min(...pairs.map(([a, b]) => ratio(a, b))).toFixed(2)}:1. Blanco/carmesí: ${ratio('#ffffff', vars['--primario']).toFixed(2)}:1; hover: ${ratio('#ffffff', vars['--primario-hover']).toFixed(2)}:1.`)
})
