import { test } from 'node:test'
import assert from 'node:assert/strict'
import { LISTADOS, prepararListado } from '../src/listados.js'
const registros = Array.from({ length: 31 }, (_, i) => ({ id_cita: i+1, vehiculo_placas: `PR-${String(i+1).padStart(3,'0')}`, cliente_nombre: 'Cliente Ficticio', motivo: i===30 ? 'Diagnóstico especial' : 'Revisión', estado: i % 2 ? 'Cancelada' : 'Nueva' }))
test('busca en toda la colección y combina campos y filtros antes de paginar', () => {
  const r=prepararListado(registros,LISTADOS.citas,{busqueda:'pr031 diagnostico',filtros:{estado:'Nueva'},pagina:4})
  assert.equal(r.total,1);assert.equal(r.registros[0].id_cita,31);assert.equal(r.pagina,1)
  assert.equal(prepararListado(registros,LISTADOS.citas,{busqueda:'pr031',filtros:{estado:'Cancelada'}}).total,0)
})
test('ordena estable por identificador sin alterar la colección ni los datos de selectores', () => {
  const entrada=[...registros].reverse();const r=prepararListado(entrada,LISTADOS.citas)
  assert.deepEqual(r.registros.map(v=>v.id_cita),[1,2,3,4,5,6,7,8,9,10]);assert.equal(entrada[0].id_cita,31);assert.equal(entrada.length,31)
})
test('10 por defecto, 25 y 50; reduce a la última página válida al eliminar', () => {
  assert.equal(prepararListado(registros,LISTADOS.citas).paginas,4)
  assert.equal(prepararListado(registros,LISTADOS.citas,{tamano:25}).registros.length,25)
  assert.equal(prepararListado(registros,LISTADOS.citas,{tamano:50}).registros.length,31)
  const r=prepararListado(registros.slice(0,30),LISTADOS.citas,{pagina:4})
  assert.equal(r.pagina,3);assert.equal(r.registros.length,10)
  const vacio=prepararListado([],LISTADOS.citas,{pagina:10});assert.equal(vacio.pagina,1);assert.equal(vacio.total,0);assert.deepEqual(vacio.registros,[])
})
test('clasificación y disponibilidad se combinan sin confundir stock cero con negativo', () => {
  const entrada=[{id_refaccion:1,nombre:'Pieza',clasificacion:'universal',disponible:0,requiere_reposicion:true},{id_refaccion:2,nombre:'Pieza',clasificacion:'especifica',disponible:-1,requiere_reposicion:true}]
  assert.equal(prepararListado(entrada,LISTADOS.inventario,{filtros:{clasificacion:'universal',disponibilidad:'sin_stock'}}).total,1)
  assert.equal(prepararListado(entrada,LISTADOS.inventario,{filtros:{clasificacion:'especifica',disponibilidad:'sin_stock'}}).total,0)
})
test('búsqueda de áreas incluye vehículos presentes; el catálogo no se reduce', () => {
  const areas=[{id_area:1,nombre:'Bahía',activo:true,vehiculos:[{placas:'ABC-123',cliente_nombre:'Prueba'}]}]
  assert.equal(prepararListado(areas,LISTADOS.areas,{busqueda:'abc123',filtros:{activo:'true'}}).total,1)
  assert.equal(prepararListado(areas,LISTADOS.areas,{busqueda:'abc123',filtros:{activo:'false'}}).total,0)
})

test('una actualización fallida muestra error sin presentar un conteo como confirmado', async () => {
  const { createElement } = await import('react')
  const { renderToStaticMarkup } = await import('react-dom/server')
  const { cargarComponente } = await import('./cargar-componente.mjs')
  const Component=(await import(await cargarComponente('ControlesListado'))).default
  const listado={...prepararListado(registros,LISTADOS.citas),configuracion:LISTADOS.citas,busqueda:'',filtros:{}}
  const html=renderToStaticMarkup(createElement(Component,{listado,cargando:false,error:'Error en la solicitud (403).',onActualizar(){}}))
  assert.match(html,/role="alert"/);assert.match(html,/403/);assert.doesNotMatch(html,/Página 1 de|No hay resultados/)
})
