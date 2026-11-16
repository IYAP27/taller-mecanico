export function accionPrincipalOrden({ orden, resumen, ciclo, permisos, permisosCobros }) {
  if (ciclo?.entregada || ciclo?.historial?.some((evento) => evento.tipo === 'entregar')) return null
  const abierta = ['Pendiente', 'En proceso'].includes(orden.estado)
  if (abierta && !orden.id_mecanico && permisos?.crear) return 'asignar'
  if ((Number(resumen.saldo_pendiente) > 0 || Number(resumen.saldo_a_favor) > 0) && permisosCobros?.consultar) return 'cobros'
  if (!abierta && permisos?.crear && ciclo?.acciones?.entregar?.disponible) return 'entregar'
  return null
}
