"""Storage local privado. Las vistas usan open(), nunca una URL pública."""
from pathlib import Path
import re

from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation
from django.core.files.storage import FileSystemStorage

KEY_PATTERN = re.compile(r"recepciones/[1-9][0-9]*/[0-9a-f]{32}\.(jpg|png|webp)\Z")


def validate_key(name):
    if not isinstance(name, str) or not KEY_PATTERN.fullmatch(name):
        raise SuspiciousFileOperation("Referencia de fotografía no autorizada.")
    return name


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
