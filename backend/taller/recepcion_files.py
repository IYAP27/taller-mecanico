"""Validación de imágenes y diario durable para compensar fallos de dos recursos."""
from io import BytesIO
import logging
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework.exceptions import ValidationError

from .recepcion_uploads import MAX_BYTES, MAX_PIXELS, MAX_SIDE

logger = logging.getLogger(__name__)


def prepare_photo(upload, description):
    if upload.size > MAX_BYTES:
        raise ValidationError({"fotos": "Cada fotografía debe ocupar como máximo 5 MB."})
    raw = upload.read(MAX_BYTES + 1)
    if not raw or len(raw) > MAX_BYTES:
        raise ValidationError({"fotos": "Archivo vacío o mayor de 5 MB."})
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as image:
                fmt = image.format
                width, height = image.size
                if (width < 1 or height < 1 or max(width, height) > MAX_SIDE
                    or width * height > MAX_PIXELS or getattr(image, "n_frames", 1) != 1):
                    raise ValidationError({"fotos": "Usa fotografías estáticas de hasta 8192 píxeles por lado y 24 megapíxeles."})
                image.verify()
            # Verificar estructura y decodificar todos los píxeles, no solo cabecera.
            with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as image:
                image.load()
                oriented = ImageOps.exif_transpose(image)
                mode = "RGBA" if fmt != "JPEG" and ("A" in oriented.getbands() or "transparency" in oriented.info) else "RGB"
                # Una imagen nueva evita propagar EXIF/GPS, comentarios y payloads anexos.
                clean = Image.new(mode, oriented.size)
                clean.paste(oriented.convert(mode))
                output = BytesIO()
                clean.save(output, format=fmt, **({"quality":90} if fmt in ("JPEG", "WEBP") else {}))
                data = output.getvalue()
                width, height = clean.size
                clean.close()
                if len(data) > MAX_BYTES:
                    raise ValidationError({"fotos": "La imagen validada supera 5 MB; reduce su resolución."})
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError,
            Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ValidationError({"fotos": "El contenido no es una fotografía JPEG, PNG o WebP válida."}) from None
    extension, mime = {"JPEG":("jpg","image/jpeg"),"PNG":("png","image/png"),"WEBP":("webp","image/webp")}[fmt]
    return {"data":data,"extension":extension,"tipo":mime,"ancho":width,"alto":height,"descripcion":description}


# El diario durable de la versión nube se confirma en PostgreSQL.
from .recepcion_journal_db import create as create_journal, recover as recover_journal, clear  # noqa: E402


def clear_journal(journal):
    try:
        clear(journal)
    except Exception:
        logger.warning("Diario de recepción pendiente de revisar: %s", journal.stem)


def compensate(journal):
    try:
        return recover_journal(journal)
    except Exception:
        logger.error("Limpieza de fotografías pendiente. Operación: %s", journal.stem)
        return False
