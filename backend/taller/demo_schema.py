"""Derivación determinista del DDL de negocio; Django administra auth/django_* ."""
import hashlib
import re
import sqlparse


def business_schema(source):
    text = re.sub(r'^\\(?:un)?restrict[^\n]*$', '', source, flags=re.MULTILINE)
    statements = []
    for statement in sqlparse.split(text):
        clean = sqlparse.format(statement, strip_comments=True).strip()
        if not clean or clean.startswith(('SET ', 'SELECT pg_catalog.set_config')):
            continue
        patterns = [
            r'^CREATE (?:TABLE|FUNCTION|SEQUENCE|VIEW) public\.([a-z0-9_]+)',
            r'^ALTER (?:TABLE (?:ONLY )?|SEQUENCE )public\.([a-z0-9_]+)',
            r'^CREATE (?:UNIQUE )?INDEX .*? ON public\.([a-z0-9_]+)',
            r'^CREATE TRIGGER .*? ON public\.([a-z0-9_]+)',
        ]
        match = next((m for pattern in patterns if (m := re.match(pattern, clean, re.DOTALL))), None)
        if match is None:
            raise ValueError('Sentencia no reconocida en el esquema; requiere revisión antes de generar la demo.')
        if not match[1].startswith(('auth_', 'django_')):
            statements.append(clean)
    if not statements:
        raise ValueError('El esquema de negocio no puede estar vacío.')
    digest = hashlib.sha256(source.encode()).hexdigest()
    return (f'-- Generado desde database/schema.sql SHA256 {digest}\n'
            '-- Incluye cambios 001-010. NO volver a aplicarlos. Sin datos ni tablas auth_/django_.\n'
            '-- Instalar solamente con bootstrap_demo, dentro de su transacción y en una base nueva.\n\n'
            + '\n\n'.join(statements) + '\n')
