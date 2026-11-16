"""Validación de imágenes y diario durable para compensar fallos de dos recursos."""
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError
from django.conf import settings
from django.core.files.storage import storages
from django.db import connection, transaction
from rest_framework.exceptions import ValidationError

from .models import FotosRecepcion
from .recepcion_permissions import verify_test_database
from .recepcion_storage import validate_key
from .recepcion_uploads import MAX_BYTES, MAX_PHOTOS, MAX_PIXELS, MAX_SIDE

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


def create_journal(operation, lock_token, keys):
    if getattr(settings, 'RECEPCIONES_JOURNAL_DATABASE', False):
        from .recepcion_journal_db import create
        return create(operation, lock_token, keys)
    Path(settings.RECEPCIONES_PRIVATE_ROOT).mkdir(parents=True, exist_ok=True, mode=0o700)
    root = Path(settings.RECEPCIONES_OPERATIONS_ROOT)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if root.is_symlink():
        raise OSError("El directorio de operaciones no admite enlaces simbólicos.")
    path = root / f"{operation}.json"
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        record = {"version":1,"database":connection.settings_dict["NAME"],"lock":lock_token,"keys":keys}
        if getattr(settings, 'TALLER_ENVIRONMENT', None) == 'demo':
            record['environment_id'] = settings.TALLER_DEMO_ID
        json.dump(record, out)
        out.flush()
        os.fsync(out.fileno())
    return path


def clear_journal(path):
    from .recepcion_journal_db import DatabaseJournal, clear
    try:
        if isinstance(path, DatabaseJournal):
            clear(path)
        else:
            path.unlink(missing_ok=True)
    except Exception:
        # La recuperación comprobará que los archivos sí tienen referencia y los conservará.
        logger.warning("Diario de recepción pendiente de revisar: %s", path.stem)


def recover_journal(path):
    """Eliminar solo archivos sin referencia, sin interferir con cargas en curso."""
    from .recepcion_journal_db import DatabaseJournal, recover
    if isinstance(path, DatabaseJournal):
        return recover(path)
    root = Path(settings.RECEPCIONES_OPERATIONS_ROOT).resolve()
    path = Path(path)
    if path.is_symlink() or path.resolve().parent != root:
        raise ValueError("Diario fuera del directorio autorizado.")
    record = json.loads(path.read_text())
    keys = record["keys"]
    if not isinstance(keys, list) or len(keys) > MAX_PHOTOS or not isinstance(record["lock"], int):
        raise ValueError("Diario inválido.")
    for key in keys:
        validate_key(key)
    with transaction.atomic():
        verify_test_database()
        if record.get("database") != connection.settings_dict["NAME"]:
            raise ValueError("El diario pertenece a otra base; se requiere revisión antes de limpiar.")
        if (getattr(settings, 'TALLER_ENVIRONMENT', None) == 'demo'
                and record.get('environment_id') != settings.TALLER_DEMO_ID):
            raise ValueError('El diario pertenece a otra demo; no se eliminan fotografías.')
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_try_advisory_xact_lock(%s,%s)", [74202, record["lock"]])
            if not cursor.fetchone()[0]:
                return False
        referenced = set(FotosRecepcion.objects.filter(clave__in=keys).values_list("clave", flat=True))
        storage = storages["recepciones"]
        for key in keys:
            if key not in referenced:
                storage.delete(key)
    path.unlink(missing_ok=True)
    return True


def compensate(path):
    try:
        return recover_journal(path)
    except Exception:
        # El diario se conserva: nunca se pierde la referencia de limpieza.
        logger.error("Limpieza de fotografías pendiente. Operación: %s", path.stem)
        return False
