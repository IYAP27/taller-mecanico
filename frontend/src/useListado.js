import { useState } from 'react'
import { LISTADOS, prepararListado } from './listados.js'

export default function useListado(registros, modulo, contexto = '') {
  const [estado, setEstado] = useState({ busqueda: '', filtros: {}, pagina: 1, tamano: 10, contexto })
  const configuracion = LISTADOS[modulo]
  const vigente = estado.contexto === contexto ? estado : { ...estado, contexto, pagina: 1 }
  const resultado = prepararListado(registros, configuracion, vigente)
  // Ajuste condicionado al cambiar de contexto o perder la última página.
  // Conserva la página válida incluso si después se vuelve a ampliar la colección.
  if (estado.contexto !== contexto || estado.pagina !== resultado.pagina) {
    setEstado({ ...vigente, pagina: resultado.pagina })
  }
  return { ...resultado, busqueda: vigente.busqueda, filtros: vigente.filtros, configuracion,
    buscar: (busqueda) => setEstado({ ...vigente, busqueda, pagina: 1 }),
    filtrar: (campo, valor) => setEstado({ ...vigente, filtros: { ...vigente.filtros, [campo]: valor }, pagina: 1 }),
    cambiarTamano: (tamano) => setEstado({ ...vigente, tamano: Number(tamano), pagina: 1 }),
    irA: (pagina) => setEstado({ ...vigente, pagina }),
  }
}
