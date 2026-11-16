import json

from django.contrib.auth import authenticate, login, logout
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST
from django.db import IntegrityError, transaction
from .forms import RegistroForm
from django.conf import settings
from .cobros import financial_permissions


def permisos_recepcion(usuario):
    consultar = (getattr(settings, "RECEPCIONES_ENABLED", False)
                 and usuario.is_authenticated and usuario.has_perm("taller.view_recepciones"))
    return {"consultar": bool(consultar), "crear": bool(consultar and usuario.has_perm("taller.add_recepciones"))}

@require_GET
def sesion(request):
    usuario = request.user

    return JsonResponse({
        "autenticado": usuario.is_authenticated,
        "usuario": usuario.get_username() if usuario.is_authenticated else None,
        "id_usuario": usuario.pk if usuario.is_authenticated else None,
        "csrfToken": get_token(request),
        "permisos_recepcion": permisos_recepcion(usuario),
        "permisos_cobros": financial_permissions(usuario),
        "registro_publico": getattr(settings, 'PUBLIC_REGISTRATION_ENABLED', True),
    })


@require_POST
@csrf_protect
def iniciar_sesion(request):
    try:
        datos = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"detail": "JSON inválido."}, status=400)

    if not isinstance(datos, dict):
        return JsonResponse({"detail": "Datos inválidos."}, status=400)

    nombre = datos.get("username")
    clave = datos.get("password")

    if (
        not isinstance(nombre, str)
        or not isinstance(clave, str)
        or not nombre.strip()
        or not clave
    ):
        return JsonResponse(
            {"detail": "Completa el usuario y la contraseña."},
            status=400,
        )

    usuario = authenticate(
        request,
        username=nombre.strip(),
        password=clave,
    )

    if usuario is None:
        return JsonResponse(
            {"detail": "Usuario o contraseña incorrectos."},
            status=401,
        )

    login(request, usuario)

    return JsonResponse({
        "autenticado": True,
        "usuario": usuario.get_username(),
        "id_usuario": usuario.pk,
        "csrfToken": get_token(request),
        "permisos_recepcion": permisos_recepcion(usuario),
        "permisos_cobros": financial_permissions(usuario),
        "registro_publico": getattr(settings, 'PUBLIC_REGISTRATION_ENABLED', True),
    })


@require_POST
@csrf_protect
def cerrar_sesion(request):
    logout(request)

    return JsonResponse({
        "autenticado": False,
        "csrfToken": get_token(request),
        "registro_publico": getattr(settings, 'PUBLIC_REGISTRATION_ENABLED', True),
    })

@require_POST
@csrf_protect
def registrar_usuario(request):
    if not getattr(settings, 'PUBLIC_REGISTRATION_ENABLED', True):
        return JsonResponse({'detail': 'Las cuentas de demo las crea el administrador.'}, status=403)
    try:
        datos = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"detail": "JSON inválido."}, status=400)

    if not isinstance(datos, dict):
        return JsonResponse({"detail": "Datos inválidos."}, status=400)

    campos = ["username", "email", "password1", "password2"]

    if any(not isinstance(datos.get(campo), str) for campo in campos):
        return JsonResponse(
            {"detail": "Completa todos los campos del registro."},
            status=400,
        )

    formulario = RegistroForm({
        campo: datos[campo]
        for campo in campos
    })

    if not formulario.is_valid():
        errores = formulario.errors.get_json_data(escape_html=False)

        mensajes = [
            error["message"]
            for errores_campo in errores.values()
            for error in errores_campo
        ]

        return JsonResponse(
            {
                "detail": " ".join(mensajes),
                "errores": errores,
            },
            status=400,
        )

    try:
        with transaction.atomic():
            usuario = formulario.save()
    except IntegrityError:
        return JsonResponse(
            {"detail": "No se pudo crear el usuario. El nombre puede estar ocupado."},
            status=400,
        )

    return JsonResponse(
        {
            "detail": "Usuario creado. Ya puedes iniciar sesión.",
            "usuario": usuario.get_username(),
        },
        status=201,
    )
