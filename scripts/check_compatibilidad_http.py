#!/usr/bin/env python3
"""Desde SQL 006, comprobar compatibilidad al usar piezas a través de Ejecución."""
import sys
from check_ejecucion_http import main

if __name__ == "__main__":
    try:main()
    except Exception as exc:
        print(f"Verificación detenida: {type(exc).__name__}; detalles sensibles omitidos.",file=sys.stderr)
        sys.exit(1)
