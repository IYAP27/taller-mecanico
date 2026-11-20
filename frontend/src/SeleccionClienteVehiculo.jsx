import { useEffect, useState } from 'react'

export default function SeleccionClienteVehiculo({ solicitar, vehiculos, cliente, vehiculo, onCliente, onVehiculo, prefijo, bloqueado = false, clientesNuevos = [], selectorRef }) {
  const [clientes, setClientes] = useState([])
  const [busqueda, setBusqueda] = useState('')
  const [carga, setCarga] = useState('cargando')
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    let activo = true
    solicitar('/api/clientes/').then(lista => { if (activo) { setClientes(lista); setCarga('') } })
      .catch(() => { if (activo) setCarga('error') })
    return () => { activo = false }
  }, [solicitar, revision, cliente])
  const todos = [...new Map([...clientes, ...clientesNuevos].map(c => [String(c.id_cliente), c])).values()]
  const normalizar = v => String(v ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\s+/g, '')
  const visibles = todos.filter(c => String(c.id_cliente) === cliente || normalizar([c.nombre,c.apellidos,c.telefono,c.telefono_alternativo].join(' ')).includes(normalizar(busqueda)))
  const propios = vehiculos.filter(v => String(v.id_cliente) === cliente)
  return <>
    {!bloqueado && <p><label htmlFor={`${prefijo}-buscar-cliente`}>Buscar cliente por nombre o teléfono</label><input id={`${prefijo}-buscar-cliente`} type="search" value={busqueda} onChange={e => setBusqueda(e.target.value)} /></p>}
    <p><label htmlFor={`${prefijo}-cliente`}>Cliente</label><select id={`${prefijo}-cliente`} value={cliente} disabled={bloqueado || Boolean(carga)} required onChange={e => onCliente(e.target.value)}>
      <option value="">{carga === 'cargando' ? 'Cargando clientes…' : 'Selecciona un cliente'}</option>
      {visibles.map(c => <option key={c.id_cliente} value={c.id_cliente}>{c.nombre} {c.apellidos || ''} — {c.telefono}</option>)}
    </select>{carga === 'error' && <><span role="alert">No se pudieron cargar los clientes.</span><button type="button" onClick={() => { setCarga('cargando'); setRevision(n => n+1) }}>Reintentar clientes</button></>}</p>
    <p><label htmlFor={`${prefijo}-vehiculo`}>Vehículo</label><select ref={selectorRef} id={`${prefijo}-vehiculo`} value={vehiculo} disabled={bloqueado || !cliente} required onChange={e => onVehiculo(e.target.value)}>
      <option value="">{cliente ? 'Selecciona un vehículo' : 'Primero selecciona un cliente'}</option>
      {propios.map(v => <option key={v.id_vehiculo} value={v.id_vehiculo}>{v.placas} — {v.marca} {v.modelo}</option>)}
    </select>{cliente && propios.length === 0 && <span>Este cliente no tiene vehículos registrados.</span>}</p>
  </>
}
