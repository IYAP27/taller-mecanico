import { useEffect, useRef } from 'react'
import { enfocarPanel } from './enfocarPanel.js'

// La clave solo cambia al abrir otro registro, no al actualizar sus datos.
export default function useEnfocarPanel(clave, listo = true) {
  const encabezado = useRef(null)
  useEffect(() => {
    if (!listo) return
    const frame = requestAnimationFrame(() => enfocarPanel(encabezado.current))
    return () => cancelAnimationFrame(frame)
  }, [clave, listo])
  return encabezado
}
