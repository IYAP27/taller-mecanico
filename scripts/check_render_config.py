#!/usr/bin/env python3
"""Reutiliza las pruebas HTTPS/Storage con el perfil Render, sin red ni DB."""
import check_demo_config
import sys

original = check_demo_config.demo_env


def render_env():
    values = original()
    values.update(DJANGO_SETTINGS_MODULE='config.settings_render', DEMO_DOMAIN='',
                  RENDER_EXTERNAL_HOSTNAME='demo.example.invalid')
    return values


if __name__ == '__main__':
    check_demo_config.demo_env = render_env
    sys.exit(check_demo_config.main())
