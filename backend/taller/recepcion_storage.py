"""Validación compartida de referencias relativas de fotografías privadas."""
import re
from django.core.exceptions import SuspiciousFileOperation

KEY_PATTERN = re.compile(r"recepciones/[1-9][0-9]*/[0-9a-f]{32}\.(jpg|png|webp)\Z")


def validate_key(name):
    if not isinstance(name, str) or not KEY_PATTERN.fullmatch(name):
        raise SuspiciousFileOperation("Referencia de fotografía no autorizada.")
    return name
