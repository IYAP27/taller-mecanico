import { useState } from 'react'

export default function Registro({ solicitar, onVolver }) {
  const [error, setError] = useState('')
  const [creado, setCreado] = useState(false)
  const [ocupado, setOcupado] = useState(false)

  async function registrar(evento) {
    evento.preventDefault()
    if (ocupado) return

    const formulario = evento.currentTarget
    const datos = new FormData(formulario)

    setError('')

    if (datos.get('password1') !== datos.get('password2')) {
      setError('Las contraseñas no coinciden.')
      return
    }

    setOcupado(true)

    try {
      const sesion = await solicitar('/api/auth/sesion/')

      await solicitar('/api/auth/registro/', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': sesion.csrfToken,
        },
        body: JSON.stringify({
          username: datos.get('username'),
          email: datos.get('email'),
          password1: datos.get('password1'),
          password2: datos.get('password2'),
        }),
      })

      formulario.reset()
      setCreado(true)
    } catch (error) {
      setError(error.message)
    } finally {
      setOcupado(false)
    }
  }

  if (creado) {
    return (
      <section>
        <h2>Cuenta creada</h2>
        <p role="status">Ya puedes iniciar sesión con tu nuevo usuario.</p>
        <button onClick={onVolver}>Ir al inicio de sesión</button>
      </section>
    )
  }

  return (
    <section>
      <h2>Crear cuenta</h2>

      {error && <p role="alert">{error}</p>}

      <form onSubmit={registrar}>
        <fieldset disabled={ocupado}>
          <p>
            <label htmlFor="registro-usuario">Usuario</label>
            <br />
            <input
              id="registro-usuario"
              name="username"
              autoComplete="username"
              maxLength={150}
              required
            />
          </p>

          <p>
            <label htmlFor="registro-correo">Correo</label>
            <br />
            <input
              id="registro-correo"
              name="email"
              type="email"
              autoComplete="email"
              maxLength={254}
              required
            />
          </p>

          <p>
            <label htmlFor="registro-clave">Contraseña</label>
            <br />
            <input
              id="registro-clave"
              name="password1"
              type="password"
              autoComplete="new-password"
              minLength={8}
              required
            />
          </p>

          <p>
            <label htmlFor="registro-confirmacion">
              Confirmar contraseña
            </label>
            <br />
            <input
              id="registro-confirmacion"
              name="password2"
              type="password"
              autoComplete="new-password"
              minLength={8}
              required
            />
          </p>

          <p>
            Usa al menos 8 caracteres y evita contraseñas comunes,
            solo números o similares a tus datos personales.
          </p>

          <button type="submit">
            {ocupado ? 'Creando cuenta…' : 'Crear cuenta'}
          </button>
        </fieldset>
      </form>

      <button type="button" onClick={onVolver} disabled={ocupado}>
        Volver al inicio de sesión
      </button>
    </section>
  )
}