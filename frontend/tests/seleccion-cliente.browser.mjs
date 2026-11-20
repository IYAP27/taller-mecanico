const pausa=(ms=80)=>new Promise(r=>setTimeout(r,ms))
const assert=(v,m)=>{if(!v)throw new Error(m)}
const visible=e=>e?.getClientRects().length>0
const boton=(t,root=document)=>[...root.querySelectorAll('button')].filter(visible).find(b=>b.textContent.trim()===t)
const modulo=()=>document.querySelector('.modulo-contenedor')
async function esperar(fn,m){for(let i=0;i<100;i++){if(fn())return;await pausa(50)}throw new Error(m)}
function valor(id,v){const e=typeof id==='string'?document.getElementById(id):id;const T=e.tagName==='SELECT'?HTMLSelectElement:e.tagName==='TEXTAREA'?HTMLTextAreaElement:HTMLInputElement;Object.getOwnPropertyDescriptor(T.prototype,'value').set.call(e,v);e.dispatchEvent(new Event(e.tagName==='SELECT'?'change':'input',{bubbles:true}))}
async function navegar(nombre){const m=document.querySelector('[aria-label="Abrir menú"]');if(visible(m))m.click();await pausa();boton(nombre,document.querySelector('.navegacion')).click();await pausa();await esperar(()=>document.querySelector('.cabecera-pagina h1')?.textContent===nombre&&boton('Actualizar listado',modulo())&&!boton('Actualizar listado',modulo()).disabled,'No cargó '+nombre)}
async function enviar(id){await pausa();document.getElementById(id).closest('form').requestSubmit();await pausa()}
const json=async(path)=>await(await fetch(path)).json()
const fila=(nombre)=>[...modulo().querySelectorAll('table tbody tr')].find(r=>r.textContent.includes(nombre))
export async function probarFormularios(){
 assert(location.origin==='http://localhost:5179','Solo entorno local temporal')
 const post=async(url,data)=>{const s=await json('/api/auth/sesion/');const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json','X-CSRFToken':s.csrfToken},body:JSON.stringify(data)});assert(r.ok,'Fixture temporal');return r.json()}
 const tag=crypto.randomUUID().slice(0,7)
 const c=await post('/api/clientes/',{nombre:'FICTICIO Selector '+tag,telefono:'NO CONTACTAR'})
 await navegar('Citas');boton('Nueva cita').click();await pausa()
 assert(document.getElementById('cita-vehiculo').disabled,'Vehículo debe esperar cliente')
 valor('cita-buscar-cliente',tag);await pausa();valor('cita-cliente',String(c.id_cliente));await pausa()
 assert(modulo().textContent.includes('no tiene vehículos'),'Cero vehículos')
 valor('cita-buscar-cliente','');await pausa();valor('cita-cliente','1');await pausa();assert(document.getElementById('cita-vehiculo').options.length===2,'Un vehículo')
 valor('cita-vehiculo','1');await pausa();valor('cita-cliente',String(c.id_cliente));await pausa();assert(!document.getElementById('cita-vehiculo').value,'Cambio limpia vehículo')
 boton('Cancelar',modulo()).click();await pausa()
 await navegar('Órdenes de trabajo');boton('Recibir vehículo').click();await pausa()
 valor('recepcion-cliente',String(c.id_cliente));await pausa();valor('recepcion-motivo','CAPTURA '+tag)
 const dt=new DataTransfer();dt.items.add(new File([Uint8Array.from(atob('iVBORw0KGgoAAAANSUhEUgAAABAAAAAMCAIAAADkharWAAAAF0lEQVR4nGNkYPjPQApgIkn1qIYRpAEAZLEBF1xzSw4AAAAASUVORK5CYII='),c=>c.charCodeAt(0))],'FICTICIA.png',{type:'image/png'}));document.getElementById('recepcion-fotos').files=dt.files;document.getElementById('recepcion-fotos').dispatchEvent(new Event('change',{bubbles:true}));await pausa()
 const preview=modulo().querySelector('.recepcion-foto img').src
 boton('Registrar vehículo',modulo()).click();await pausa();assert(document.getElementById('vehiculo-cliente').value===String(c.id_cliente),'Precarga cliente')
 valor('vehiculo-placas','SEL-'+tag);valor('vehiculo-marca','Ficticia');valor('vehiculo-modelo','Temporal');valor('vehiculo-anio','2024');await enviar('vehiculo-placas');await esperar(()=>visible(document.getElementById('recepcion-vehiculo')),'Retorna a recepción')
 assert(document.getElementById('recepcion-vehiculo').value,'Selecciona vehículo nuevo');assert(document.getElementById('recepcion-motivo').value==='CAPTURA '+tag&&modulo().querySelector('.recepcion-foto img').src===preview,'Conserva datos y foto')
 const vid=document.getElementById('recepcion-vehiculo').value
 boton('Nuevo cliente',modulo()).click();await pausa();valor('cliente-nombre','FICTICIO Encadenado '+tag);valor('cliente-telefono','NO CONTACTAR');await enviar('cliente-nombre');await esperar(()=>visible(document.getElementById('recepcion-vehiculo')),'Alta cliente vuelve');assert(!document.getElementById('recepcion-vehiculo').value,'Cliente nuevo limpia vehículo');assert(modulo().querySelector('.recepcion-foto img').src===preview,'Alta cliente conserva foto')
 valor('recepcion-cliente',String(c.id_cliente));await pausa();valor('recepcion-vehiculo',vid);valor('recepcion-entrega','Persona ficticia');valor('recepcion-kilometraje','1');valor('recepcion-combustible','1/2');await enviar('recepcion-motivo');await esperar(()=>document.querySelector('.orden-detalle'),'Recepción directa real')
 await post('/api/vehiculos/',{id_cliente:c.id_cliente,placas:'SE2-'+tag,marca:'Ficticia',modelo:'Segundo',anio:2024})
 await navegar('Citas');boton('Nueva cita').click();await pausa();valor('cita-cliente',String(c.id_cliente));await pausa();assert(document.getElementById('cita-vehiculo').options.length===3,'Varios vehículos');valor('cita-vehiculo',vid);valor('cita-motivo','CITA '+tag);await enviar('cita-motivo');await esperar(()=>!document.getElementById('cita-motivo'),'Crea cita')
 valor(modulo().querySelector('input[type=search]'),tag);await pausa();boton('Editar',modulo()).click();await pausa();assert(document.getElementById('cita-cliente').value===String(c.id_cliente)&&document.getElementById('cita-vehiculo').value===vid,'Edición precargada');boton('Cancelar edición',modulo()).click();await pausa()
 boton('Recibir vehículo',modulo()).click();await pausa();assert(document.getElementById('recepcion-cliente').disabled&&document.getElementById('recepcion-vehiculo').disabled&&document.getElementById('recepcion-vehiculo').value===vid,'Cita vínculo fijo');assert(!boton('Nuevo cliente',modulo()),'Cita sin cambio accidental')
 await navegar('Clientes');const controls=modulo().querySelector('.listado-herramientas');const rects=[controls.querySelector('input'),controls.querySelector('[id$="-tamano"]'),boton('Actualizar listado',controls)].map(e=>e.getBoundingClientRect());assert(rects.every(r=>Math.abs(r.height-48)<1),'Altura de controles');if(innerWidth>600)assert(Math.max(...rects.map(r=>r.top))-Math.min(...rects.map(r=>r.top))<2,'Alineación escritorio');else assert(rects[0].top<rects[1].top&&rects[1].top<rects[2].top,'Apilado móvil');assert(document.documentElement.scrollWidth<=innerWidth+1,'Sin desbordamiento')
 return {correcto:true,pruebas:'Cliente cero/uno/varios; cambio; búsqueda; altas encadenadas y foto; recepción directa; cita y edición; vínculo fijo; controles alineados'}
}
