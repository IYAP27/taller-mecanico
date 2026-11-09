from django.core.files.uploadhandler import FileUploadHandler, StopUpload

MAX_PHOTOS = 10
MAX_BYTES = 5 * 1024 * 1024
MAX_SIDE = 8192
MAX_PIXELS = 24_000_000


class ReceptionUploadLimits(FileUploadHandler):
    """Limitar el cuerpo recibido antes de validar/decodificar imágenes."""
    def __init__(self, request=None):
        super().__init__(request)
        self.active = bool(request and request.path.startswith("/api/recepciones/"))
        self.count = 0
        self.current_bytes = 0
        self.total_bytes = 0

    def reject(self, message):
        self.request.recepcion_upload_error = message
        raise StopUpload(connection_reset=False)

    def new_file(self, *args, **kwargs):
        super().new_file(*args, **kwargs)
        self.current_bytes = 0
        self.count += 1
        if self.active and self.count > MAX_PHOTOS:
            self.reject("Selecciona como máximo 10 fotografías.")

    def receive_data_chunk(self, raw_data, start):
        if self.active:
            self.current_bytes += len(raw_data)
            self.total_bytes += len(raw_data)
            if self.current_bytes > MAX_BYTES or self.total_bytes > MAX_PHOTOS * MAX_BYTES:
                self.reject("Cada fotografía debe ocupar como máximo 5 MB.")
        return raw_data

    def file_complete(self, file_size):
        return None
