export default function FormularioRegistro({ panel, titulo, children }) {
  const { abierto, id, referenciarEncabezado } = panel
  if (!abierto) return <section id={id} hidden />
  return <section id={id} className="formulario-registro" aria-labelledby={`${id}-titulo`}>
    <h2 id={`${id}-titulo`} ref={referenciarEncabezado} tabIndex={-1} className="destino-panel">{titulo}</h2>
    {children}
  </section>
}
