"""Guardas compartidas para operaciones explícitas sobre la copia de pruebas."""

from pathlib import Path
import os
import re
import sys

ROOT = Path(__file__).resolve().parents[1]


class UnsafeDatabase(Exception):
    pass


def test_configuration():
    from dotenv import dotenv_values

    expected = dotenv_values(ROOT / "backend/.env.pruebas").get("DB_TEST_NAME", "")
    if not expected or not re.fullmatch(r"taller_pruebas_[a-z0-9_]+", expected) or len(expected) > 63:
        raise UnsafeDatabase("Falta un destino válido en backend/.env.pruebas.")
    if os.environ.get("DB_TEST_NAME", expected) != expected:
        raise UnsafeDatabase("DB_TEST_NAME del entorno difiere de .env.pruebas; operación cancelada.")

    sys.path.insert(0, str(ROOT / "backend"))
    from config import settings as original
    from config import settings_test

    cfg = settings_test.DATABASES["default"]
    original_name = original.DATABASES["default"]["NAME"]
    if cfg["NAME"] != expected or expected == original_name:
        raise UnsafeDatabase("La configuración no identifica una copia independiente de pruebas.")
    return cfg, expected, original_name


def verify_destination(connection):
    cfg, expected, original_name = test_configuration()
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_database()")
        actual = cursor.fetchone()[0]
    if actual != expected or actual == original_name:
        raise UnsafeDatabase("La conexión efectiva no corresponde a .env.pruebas.")
    return actual
