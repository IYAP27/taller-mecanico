// Solo formato; no comprueba inscripción ni situación fiscal ante el SAT.
export const PATRON_RFC = '[A-ZÑ&]{3,4}[0-9]{2}(0[1-9]|1[0-2])(0[1-9]|[12][0-9]|3[01])[A-Z0-9]{3}'
export const normalizarRFC = valor => String(valor ?? '').trim().toUpperCase()
export function rfcValido(valor) {
  const rfc = normalizarRFC(valor)
  return !rfc || new RegExp(`^(?:${PATRON_RFC})$`).test(rfc)
}
