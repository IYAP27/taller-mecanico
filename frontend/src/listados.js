const texto = (valor) => String(valor ?? '').replace(/#/g, '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleUpperCase('es-MX').trim()
const contenido = (valor) => Array.isArray(valor) ? valor.map(contenido).join(' ') : valor && typeof valor === 'object' ? Object.values(valor).map(contenido).join(' ') : texto(valor)
const opcion = (campo, etiqueta, valores) => ({ campo, etiqueta, valores })
const estados = ['Pendiente', 'En proceso', 'Terminada', 'Cancelada']
const clasificacion = opcion('clasificacion', 'Clasificación', [['universal', 'Universal'], ['especifica', 'Específica'], ['sin_clasificar', 'Sin clasificar']])
export const LISTADOS = {
  clientes: { id: 'id_cliente', ayuda: 'Nombre, apellidos, RFC, teléfonos, correo o domicilio', campos: ['nombre','apellidos','rfc','telefono','telefono_alternativo','correo','calle_numero','colonia','municipio','estado','codigo_postal'] },
  vehiculos: { id: 'id_vehiculo', ayuda: 'Placas, cliente, marca, modelo, año, motorización o serie del motor', campos: ['placas','cliente_nombre','marca','modelo','anio','motorizacion','numero_serie_motor'] },
  mecanicos: { id: 'id_mecanico', ayuda: 'Nombre, especialidad o teléfono', campos: ['nombre','especialidad','telefono'] },
  servicios: { id: 'id_servicio', ayuda: 'Descripción del servicio', campos: ['descripcion'] },
  proveedores: { id: 'id_proveedor', ayuda: 'Nombre, RFC o teléfono', campos: ['nombre','rfc','telefono'] },
  categorias: { id: 'id_categoria', ayuda: 'Nombre de la categoría', campos: ['nombre'] },
  refacciones: { id: 'id_refaccion', ayuda: 'Nombre, código, categoría, marca o modelo de aplicación', campos: ['nombre','codigo','categoria_nombre','aplicaciones'], filtros: [clasificacion] },
  compras: { id: 'id_compra', ayuda: 'Número de compra, proveedor, referencia o fecha', campos: ['id_compra','proveedor_nombre','referencia','fecha'] },
  ordenes: { id: 'id_orden', ayuda: 'Número de orden, placas, cliente, mecánico o motivo', campos: ['id_orden','vehiculo_placas','cliente_nombre','mecanico_nombre','motivo'], filtros: [opcion('estado', 'Estado de reparación', estados.map(v => [v,v]))] },
  citas: { id: 'id_cita', ayuda: 'Folio, número de cita, placas, cliente, motivo o fecha', campos: ['folio','id_cita','vehiculo_placas','cliente_nombre','motivo','fecha'], filtros: [opcion('estado', 'Estado de cita', ['Nueva','Atendida','En proceso','Concluida sin entregar','Concluida','Cancelada'].map(v => [v,v]))] },
  inventario: { id: 'id_refaccion', ayuda: 'Nombre, código, categoría, marca o modelo de aplicación', campos: ['nombre','codigo','categoria_nombre','aplicaciones'], filtros: [clasificacion, opcion('disponibilidad', 'Disponibilidad', [['disponible','Con disponibles'],['sin_stock','Sin disponibles'],['reponer','Requiere reposición'],['revisar','Revisar movimientos']])] },
  presentes: { id: 'id_orden', ayuda: 'Placas, número de orden, cliente, mecánico o estado', campos: ['placas','id_orden','cliente_nombre','mecanico_nombre','estado'] },
  areas: { id: 'id_area', ayuda: 'Área, descripción, placas, orden, cliente o mecánico presente', campos: ['nombre','descripcion','vehiculos'], filtros: [opcion('activo', 'Actividad', [['true','Activas'],['false','Inactivas']])] },
}
export function prepararListado(registros, configuracion, { busqueda = '', filtros = {}, pagina = 1, tamano = 10 } = {}) {
  const terminos = texto(busqueda).split(/\s+/).filter(Boolean)
  const filtrados = registros.filter((r) => {
    const cadena = configuracion.campos.map((c) => contenido(r[c])).join(' ')
    if (!terminos.every(t => cadena.includes(t) || cadena.replace(/[\s-]/g,'').includes(t.replace(/[\s-]/g,'')))) return false
    return Object.entries(filtros).every(([campo, valor]) => {
      if (!valor) return true
      if (campo === 'disponibilidad') return valor === 'disponible' ? r.disponible > 0 : valor === 'sin_stock' ? r.disponible === 0 : valor === 'reponer' ? r.requiere_reposicion : r.disponible < 0
      return String(r[campo]) === valor
    })
  }).sort((a,b) => Number(a[configuracion.id]) - Number(b[configuracion.id]))
  const limite = [10,25,50].includes(Number(tamano)) ? Number(tamano) : 10
  const paginas = Math.max(1, Math.ceil(filtrados.length / limite))
  const actual = Math.min(Math.max(1, pagina), paginas)
  return { registros: filtrados.slice((actual-1)*limite, actual*limite), total: filtrados.length, paginas, pagina: actual, tamano: limite }
}
