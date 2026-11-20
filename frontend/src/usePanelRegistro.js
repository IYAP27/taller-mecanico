import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { enfocarPanel } from './enfocarPanel.js'

export default function usePanelRegistro(inicial = false) {
  const [estado, setEstado] = useState({ abierto: inicial, apertura: 0 })
  const encabezado = useRef(null)
  const disparador = useRef(null)
  const anterior = useRef(false)
  const id = useId()
  const referenciarEncabezado = useCallback((elemento) => { encabezado.current = elemento }, [])
  const referenciarDisparador = useCallback((elemento) => { disparador.current = elemento }, [])

  useEffect(() => {
    if (!estado.abierto && !anterior.current) return
    anterior.current = estado.abierto
    const destino = estado.abierto ? encabezado : disparador
    const frame = requestAnimationFrame(() => enfocarPanel(destino.current))
    return () => cancelAnimationFrame(frame)
  }, [estado])

  return {
    abierto: estado.abierto, referenciarEncabezado, referenciarDisparador, id,
    abrir: () => setEstado((actual) => ({ abierto: true, apertura: actual.apertura + 1 })),
    cerrar: () => setEstado((actual) => actual.abierto ? { ...actual, abierto: false } : actual),
  }
}
