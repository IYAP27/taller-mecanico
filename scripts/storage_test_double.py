"""Doble de Storage privado para regresiones; solo escribe en un TemporaryDirectory."""
from pathlib import Path
from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.core.exceptions import SuspiciousFileOperation
from taller.recepcion_storage import validate_key

class PrivateReceptionStorage(FileSystemStorage):
    def __init__(self, **kwargs):
        super().__init__(location=settings.RECEPCIONES_PRIVATE_ROOT,
                         file_permissions_mode=0o600, directory_permissions_mode=0o700,
                         allow_overwrite=False, **kwargs)

    def path(self, name):
        validate_key(name)
        path = Path(super().path(name))
        if not path.resolve().is_relative_to(Path(self.location).resolve()):
            raise SuspiciousFileOperation("La fotografía está fuera del almacenamiento autorizado.")
        return str(path)

    def get_available_name(self, name, max_length=None):
        validate_key(name)
        if self.exists(name):
            raise FileExistsError("La referencia ya existe; no se sobrescribe.")
        return name

    def url(self, name):
        raise NotImplementedError("Las fotografías se consultan mediante la API autenticada.")
