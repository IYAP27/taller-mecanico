import { useEffect, useState } from 'react'
import CompatibilidadRefaccion from './CompatibilidadRefaccion'

export default function Inventario({ solicitar }) {
  const [refacciones, setRefacciones] = useState([])
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    let activo = true

    solicitar('/api/refacciones/inventario/')
      .then((datos) => {
        if (activo) setRefacciones(datos)
      })
      .catch((err) => {
        if (activo) setError(err.message)
      })
      .finally(() => {
        if (activo) setCargando(false)
      })

    return () => {
      activo = false
    }
  }, [solicitar, revision])

  function actualizar() {
    setError('')
    setCargando(true)
    setRevision((actual) => actual + 1)
  }

  function estado(refaccion) {
    if (refaccion.disponible < 0) return 'Revisar movimientos'
    if (refaccion.disponible === 0) return 'Sin disponibles'
    if (refaccion.requiere_reposicion) return 'Reponer'
    return 'Disponible'
  }

  return (
    <section>
      <header>
        <h2>Inventario de refacciones</h2>

        <button
          type="button"
          onClick={actualizar}
          disabled={cargando}
        >
          {cargando ? 'Actualizando…' : 'Actualizar inventario'}
        </button>
      </header>

      <p>
        Disponible = unidades compradas menos unidades asignadas
        a órdenes no canceladas, más reintegros aptos por corrección o devolución. Las piezas dañadas o no reutilizables no aumentan disponibles.
      </p>

      {error && <p role="alert">{error}</p>}
      {cargando && <p role="status">Consultando existencias…</p>}

      {!cargando && !error && refacciones.length === 0 && (
        <p>No hay refacciones registradas.</p>
      )}

      {!cargando && !error && refacciones.length > 0 && (
        <table>
          <thead>
            <tr>
              <th scope="col">Código</th>
              <th scope="col">Refacción</th>
              <th scope="col">Categoría</th>
              <th scope="col">Clasificación y aplicaciones</th>
              <th scope="col">Compradas</th>
              <th scope="col">Asignadas históricas</th>
              <th scope="col">Reintegradas disponibles</th>
              <th scope="col">Devueltas no reutilizables</th>
              <th scope="col">Disponibles</th>
              <th scope="col">Mínimo</th>
              <th scope="col">Estado</th>
            </tr>
          </thead>

          <tbody>
            {refacciones.map((refaccion) => (
              <tr key={refaccion.id_refaccion}>
                <td>{refaccion.codigo}</td>
                <td>{refaccion.nombre}</td>
                <td>{refaccion.categoria_nombre}</td>
                <td><CompatibilidadRefaccion refaccion={refaccion} /></td>
                <td>{refaccion.entradas_compras}</td>
                <td>{refaccion.unidades_asignadas}</td>
                <td>{refaccion.unidades_reintegradas}</td>
                <td>{refaccion.unidades_no_reutilizables}</td>
                <td><strong>{refaccion.disponible}</strong></td>
                <td>{refaccion.stock_minimo}</td>
                <td>{estado(refaccion)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <p>
        Para registrar entradas, utiliza Compras.
        Para asignar refacciones, utiliza Órdenes.
        Después pulsa Actualizar inventario.
      </p>
    </section>
  )
}