"""Ensayo HTTPS real sin Docker: proxy local de prueba, NO sustituye Caddy/Gunicorn."""
from contextlib import contextmanager
from functools import partial
import http.client
from http.cookiejar import CookieJar
from http.cookies import SimpleCookie
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import socket
import ssl
import subprocess
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPCookieProcessor, HTTPSHandler, ProxyHandler, Request, build_opener
import uuid
from wsgiref.simple_server import make_server, WSGIRequestHandler


class LoopbackHTTPSConnection(http.client.HTTPSConnection):
    def connect(self):
        if self.host != 'taller.localhost' or self.port != 8443:
            raise ValueError('La conexión local solo admite taller.localhost:8443.')
        raw = socket.create_connection(('127.0.0.1', self.port), self.timeout)
        self.sock = self._context.wrap_socket(raw, server_hostname=self.host)


class LoopbackHTTPSHandler(HTTPSHandler):
    def https_open(self, req):
        return self.do_open(LoopbackHTTPSConnection, req, context=self._context)


class Response:
    def __init__(self, response):
        self.status_code = response.code
        self.headers = response.headers
        self.content = response.read()
        self.cookies = SimpleCookie()
        for cookie in response.headers.get_all('Set-Cookie', []):
            self.cookies.load(cookie)
        response.close()

    def json(self):
        return json.loads(self.content)


class HTTPSClient:
    def __init__(self, origin, context, connect_localhost=False, **kwargs):
        self.origin = origin
        self.cookies = CookieJar()
        handler = LoopbackHTTPSHandler if connect_localhost else HTTPSHandler
        self.opener = build_opener(ProxyHandler({}), handler(context=context), HTTPCookieProcessor(self.cookies))

    def _send(self, method, route, data=None, **kwargs):
        headers = {key[5:].replace('_', '-'): value for key, value in kwargs.items() if key.startswith('HTTP_')}
        content = None
        if method == 'POST':
            if kwargs.get('format') == 'multipart':
                boundary = 'taller-ficticio-' + uuid.uuid4().hex
                parts = []
                for key, value in data.items():
                    parts.append(f'--{boundary}\r\n'.encode())
                    if hasattr(value, 'read'):
                        parts.append(f'Content-Disposition: form-data; name="{key}"; filename="ficticia.png"\r\nContent-Type: {value.content_type}\r\n\r\n'.encode())
                        parts.append(value.read())
                    else:
                        parts.append(f'Content-Disposition: form-data; name="{key}"\r\n\r\n{value}'.encode())
                    parts.append(b'\r\n')
                parts.append(f'--{boundary}--\r\n'.encode())
                content = b''.join(parts)
                headers['Content-Type'] = 'multipart/form-data; boundary=' + boundary
            else:
                content = json.dumps(data).encode()
                headers['Content-Type'] = 'application/json'
        elif data:
            route += ('&' if '?' in route else '?') + urlencode(data)
        request = Request(self.origin + route, data=content, headers=headers, method=method)
        try:
            response = self.opener.open(request, timeout=30)
        except HTTPError as error:
            response = error
        return Response(response)

    def get(self, route, data=None, **kwargs):
        return self._send('GET', route, data, **kwargs)

    def post(self, route, data=None, **kwargs):
        return self._send('POST', route, data, **kwargs)


class QuietWSGI(WSGIRequestHandler):
    def log_message(self, *args):
        pass


@contextmanager
def live_demo(root, temporary):
    from django.conf import settings
    from django.core.management import call_command
    from django.core.wsgi import get_wsgi_application
    root, temporary = Path(root), Path(temporary)
    dist = root / 'frontend/dist'
    if not (dist / 'index.html').is_file():
        raise RuntimeError('Compila React con npm --prefix frontend run build antes del ensayo HTTP.')
    cert, key = temporary / 'localhost.crt', temporary / 'localhost.key'
    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
        '-keyout', str(key), '-out', str(cert), '-subj', '/CN=localhost',
        '-addext', 'subjectAltName=IP:127.0.0.1,DNS:localhost'], check=True, capture_output=True)
    key.chmod(0o600)
    call_command('collectstatic', interactive=False, verbosity=0)
    backend = make_server('127.0.0.1', 0, get_wsgi_application(), handler_class=QuietWSGI)
    backend_port = backend.server_port

    class Proxy(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            path = urlsplit(self.path).path
            if path.startswith(('/api/', '/admin/')):
                return self.proxy()
            if path.startswith(('/media/', '/private_media/', '/.env')):
                self.send_error(404)
                return
            return super().do_GET()

        def do_POST(self):
            if urlsplit(self.path).path.startswith('/api/'):
                return self.proxy()
            self.send_error(404)

        def translate_path(self, path):
            plain = urlsplit(path).path
            if plain.startswith('/static/'):
                relative = plain.removeprefix('/static/')
                target = (Path(settings.STATIC_ROOT) / relative).resolve()
                if not target.is_relative_to(Path(settings.STATIC_ROOT).resolve()):
                    return str(temporary / 'no-existe')
                return str(target)
            return super().translate_path(path)

        def proxy(self):
            size = int(self.headers.get('Content-Length', 0))
            if size > 55 * 1024 * 1024:
                self.send_error(413)
                return
            body = self.rfile.read(size) if size else None
            headers = {name: value for name, value in self.headers.items()
                       if name.lower() not in ('connection', 'transfer-encoding', 'x-forwarded-proto')}
            headers['X-Forwarded-Proto'] = 'https'
            connection = http.client.HTTPConnection('127.0.0.1', backend_port, timeout=30)
            try:
                connection.request(self.command, self.path, body=body, headers=headers)
                response = connection.getresponse()
                payload = response.read()
                self.send_response(response.status)
                for name, value in response.getheaders():
                    if name.lower() not in ('connection', 'transfer-encoding', 'content-length', 'server'):
                        self.send_header(name, value)
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            finally:
                connection.close()

    frontend = ThreadingHTTPServer(('127.0.0.1', 0), partial(Proxy, directory=str(dist)))
    origin = f'https://127.0.0.1:{frontend.server_port}'
    settings.DEMO_DOMAIN = '127.0.0.1:' + str(frontend.server_port)
    settings.ALLOWED_HOSTS = ['127.0.0.1']
    settings.CSRF_TRUSTED_ORIGINS = [origin]
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    frontend.socket = tls.wrap_socket(frontend.socket, server_side=True)
    client_context = ssl.create_default_context(cafile=str(cert))
    threads = [Thread(target=server.serve_forever, daemon=True) for server in [backend, frontend]]
    for thread in threads:
        thread.start()
    try:
        client = HTTPSClient(origin, client_context)
        page = client.get('/')
        assert page.status_code == 200 and b'<div id="root"></div>' in page.content, 'React no se sirve por HTTPS.'
        assets = re.findall(rb'(?:src|href)="(/assets/[^"]+)"', page.content)
        responses = [client.get(asset.decode()) for asset in assets]
        assert assets and all(response.status_code == 200 for response in responses), 'No se sirven los assets compilados.'
        private_values = [settings.SECRET_KEY, settings.DATABASES['default']['PASSWORD'], settings.SUPABASE_STORAGE_KEY]
        public_bytes = [page.content] + [response.content for response in responses]
        assert all(secret.encode() not in body for secret in private_values for body in public_bytes), 'Un secreto aparece en los archivos públicos.'
        assert client.get('/api/auth/sesion/').status_code == 200, 'La API no responde bajo el mismo origen.'
        assert client.get('/static/admin/css/base.css').status_code == 200, 'No se sirven los estáticos de Django.'
        assert client.get('/.env').status_code == 404, 'Un archivo privado es accesible.'
        print(json.dumps({'live_https_react_and_assets': True, 'api_same_origin': True,
                          'django_static_files': True, 'certificate_verified': True,
                          'backend_secrets_absent_from_public_assets': True,
                          'container_images_used': False}))
        yield partial(HTTPSClient, origin, client_context)
    finally:
        for server in [frontend, backend]:
            server.shutdown()
            server.server_close()
        for thread in threads:
            thread.join(timeout=5)
