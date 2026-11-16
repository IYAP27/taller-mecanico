"""Errores estructurados que nunca incorporan el valor de una variable."""
from django.core.exceptions import ImproperlyConfigured


VARIABLES = frozenset({
    'TALLER_DEMO_ENABLED', 'TALLER_DEMO_ID', 'DJANGO_SECRET_KEY', 'DEMO_DOMAIN',
    'RENDER_EXTERNAL_HOSTNAME', 'DEMO_DB_HOST', 'DEMO_DB_PORT', 'DEMO_DB_NAME',
    'DEMO_DB_USER', 'DEMO_DB_PASSWORD', 'SUPABASE_URL', 'SUPABASE_STORAGE_KEY',
    'SUPABASE_STORAGE_BUCKET',
})


class DemoConfigurationError(ImproperlyConfigured):
    def __init__(self, variable, reason):
        self.variable = variable if variable in VARIABLES else None
        self.reason = reason if reason in {'MISSING', 'INVALID', 'WEAK', 'UNSAFE_TARGET'} else 'INVALID'
        super().__init__(f'Configuración de demo: {self.variable or "variable"} ({self.reason}).')
