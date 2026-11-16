#!/usr/bin/env python3
"""Genera el DDL nuevo sin conectarse a ninguna base."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from taller.demo_schema import business_schema  # noqa: E402

if __name__ == '__main__':
    target = ROOT / 'database/demo_schema.sql'
    target.write_text(business_schema((ROOT / 'database/schema.sql').read_text()))
    print('database/demo_schema.sql generado sin conexión ni datos.')
