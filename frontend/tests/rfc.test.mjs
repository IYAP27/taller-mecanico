import {test} from 'node:test'
import assert from 'node:assert/strict'
import {normalizarRFC,rfcValido} from '../src/rfc.js'
import {LISTADOS,prepararListado} from '../src/listados.js'
test('RFC opcional, física, moral y genéricos; normaliza espacios exteriores y mayúsculas',()=>{
 for(const rfc of ['',null,'   ','GODE561231GR8','ABC010101AB1','XAXX010101000','XEXX010101000','A&A010101AAA','AÑ&A0101011A0'])assert.ok(rfcValido(rfc),String(rfc))
 assert.equal(normalizarRFC('  xaxx010101000  '),'XAXX010101000')
})
test('rechaza formato, longitud, espacios interiores y componentes de fecha fuera de rango',()=>{
 for(const rfc of ['ABC','XAXX01010100','XAXX0101010000','AB010101AAA','ABCDE010101AAA','XAXX011301000','XAXX010132000','XA XX010101000','XAXX01010100!'])assert.equal(rfcValido(rfc),false,rfc)
})
test('busca RFC y serie de motor sin limitarse a la página visible',()=>{
 const clientes=Array.from({length:20},(_,i)=>({id_cliente:i+1,nombre:'Ficticio',rfc:i===19?'XAXX010101000':null}))
 assert.equal(prepararListado(clientes,LISTADOS.clientes,{busqueda:'xaxx010101000'}).registros[0].id_cliente,20)
 const autos=clientes.map(c=>({id_vehiculo:c.id_cliente,numero_serie_motor:c.id_cliente===20?'MOTOR-20':null}))
 assert.equal(prepararListado(autos,LISTADOS.vehiculos,{busqueda:'motor20'}).registros[0].id_vehiculo,20)
})
