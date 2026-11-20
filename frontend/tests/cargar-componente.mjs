import { readFile } from 'node:fs/promises'
import { existsSync } from 'node:fs'
import { transformWithOxc } from 'vite'

const cache = new Map()
export async function cargarComponente(nombre) {
  if (cache.has(nombre)) return cache.get(nombre)
  const path = new URL(`../src/${nombre}.jsx`, import.meta.url)
  const { code } = await transformWithOxc(await readFile(path, 'utf8'), path.pathname, {
    lang: 'jsx', jsx: { runtime: 'automatic' },
  })
  let resultado = code
  for (const match of code.matchAll(/from (["'])([^"']+)\1/g)) {
    const entrada = match[2]
    const destino = entrada.startsWith('react') ? import.meta.resolve(entrada)
      : entrada.startsWith('./') ? entrada.endsWith('.js') ? new URL(entrada, path).href
        : existsSync(new URL(`${entrada}.js`, path)) ? new URL(`${entrada}.js`, path).href
        : await cargarComponente(entrada.slice(2)) : entrada
    resultado = resultado.replace(match[0], `from ${JSON.stringify(destino)}`)
  }
  const url = `data:text/javascript;base64,${Buffer.from(resultado).toString('base64')}`
  cache.set(nombre, url)
  return url
}
