// Un único desplazamiento: enfocar no debe mover la ventana por su cuenta.
export function enfocarPanel(elemento) {
  if (!elemento || elemento.closest('[hidden]')) return
  const ventana = elemento.ownerDocument.defaultView
  let margen = 16
  for (const barra of elemento.ownerDocument.querySelectorAll('.barra-superior, .barra-marca')) {
    const posicion = ventana.getComputedStyle(barra).position
    const rectangulo = barra.getBoundingClientRect()
    if (['fixed', 'sticky'].includes(posicion) && rectangulo.top <= 0 && rectangulo.bottom > 0) {
      margen = Math.max(margen, rectangulo.bottom + 16)
    }
  }
  elemento.style.scrollMarginTop = `${margen}px`
  elemento.focus({ preventScroll: true })
  elemento.scrollIntoView({
    block: 'start', inline: 'nearest',
    behavior: ventana.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth',
  })
}
