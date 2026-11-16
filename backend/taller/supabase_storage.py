"""Storage privado por REST; ninguna URL o credencial se devuelve al navegador."""
from io import BytesIO
import json
import mimetypes
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.files.base import File
from django.core.files.storage import Storage

from .recepcion_storage import validate_key
from .recepcion_uploads import MAX_BYTES


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class SupabasePrivateStorage(Storage):
    def __init__(self):
        url = settings.SUPABASE_URL.rstrip('/')
        parsed = urlsplit(url)
        if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
                or parsed.path or parsed.query or parsed.fragment or parsed.port not in (None, 443)):
            raise ImproperlyConfigured('SUPABASE_URL debe ser el origen HTTPS del proyecto, sin ruta.')
        self.bucket = settings.SUPABASE_STORAGE_BUCKET
        if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,62}', self.bucket):
            raise ImproperlyConfigured('Nombre de bucket privado inválido.')
        self.base_url = url + '/storage/v1'
        self.secret = settings.SUPABASE_STORAGE_KEY
        self.legacy_jwt = self.secret.startswith('eyJ') and self.secret.count('.') == 2
        if not self.secret.startswith('sb_secret_') and not self.legacy_jwt:
            raise ImproperlyConfigured('Storage requiere una secret key de backend o una service_role JWT legada.')
        self.opener = build_opener(NoRedirect())

    def _request(self, method, route, body=None, content_type=None, limit=MAX_BYTES):
        headers = {'apikey': self.secret, 'x-upsert': 'false', 'Cache-Control': 'no-store'}
        if self.legacy_jwt:
            headers['Authorization'] = 'Bearer ' + self.secret
        if content_type:
            headers['Content-Type'] = content_type
        request = Request(self.base_url + route, data=body, headers=headers, method=method)
        try:
            with self.opener.open(request, timeout=20) as response:
                data = response.read(limit + 1)
                if len(data) > limit:
                    raise OSError('La respuesta de Storage supera el tamaño permitido.')
                return data
        except HTTPError as error:
            status = error.code
            try:
                detail = json.loads(error.read(4096))
                missing = str(detail.get('statusCode')) == '404' or str(detail.get('error', '')).lower() in ('not_found', 'not found')
            except (ValueError, AttributeError):
                missing = False
            if status == 404 or missing:
                raise FileNotFoundError('Fotografía no disponible en Storage.') from None
            if status == 409:
                raise FileExistsError('La referencia de fotografía ya existe.') from None
            raise OSError('Storage rechazó la operación; consulta su configuración privada.') from None
        except (URLError, TimeoutError):
            raise OSError('No fue posible completar la operación con Storage.') from None

    def _object(self, name, prefix='/object/'):
        validate_key(name)
        return prefix + quote(self.bucket, safe='') + '/' + quote(name, safe='/')

    def check_private_bucket(self):
        try:
            data = json.loads(self._request('GET', '/bucket/' + self.bucket, limit=65536))
        except (ValueError, TypeError):
            raise OSError('No se pudo verificar la privacidad del bucket.') from None
        if not isinstance(data, dict) or data.get('public') is not False:
            raise OSError('El bucket debe existir y ser privado; no se permiten fotos públicas.')

    def _open(self, name, mode='rb'):
        validate_key(name)
        if mode != 'rb':
            raise ValueError('Las fotografías son de solo lectura después de guardarse.')
        self.check_private_bucket()
        return File(BytesIO(self._request('GET', self._object(name, '/object/authenticated/'))), name=name)

    def _save(self, name, content):
        validate_key(name)
        self.check_private_bucket()
        data = content.read(MAX_BYTES + 1)
        if not data or len(data) > MAX_BYTES:
            raise ValueError('Tamaño de fotografía inválido.')
        mime = mimetypes.guess_type(name)[0]
        if mime not in ('image/jpeg', 'image/png', 'image/webp'):
            raise ValueError('Formato de fotografía inválido.')
        self._request('POST', self._object(name), data, mime, limit=65536)
        return name

    def get_available_name(self, name, max_length=None):
        validate_key(name)
        if max_length and len(name) > max_length:
            raise ValueError('Referencia demasiado larga.')
        if self.exists(name):
            raise FileExistsError('La fotografía existente no se sobrescribe.')
        return name

    def exists(self, name):
        try:
            # GET conserva el error JSON de objeto ausente; HEAD puede responder
            # 400 sin cuerpo y no permite distinguirlo de otros errores.
            self._request('GET', self._object(name, '/object/info/'), limit=65536)
            return True
        except FileNotFoundError:
            return False

    def delete(self, name):
        try:
            self._request('DELETE', self._object(name), limit=65536)
        except FileNotFoundError:
            pass

    def url(self, name):
        raise NotImplementedError('Usa la API de fotos con sesión; no hay enlaces públicos ni firmados.')
