#!/usr/bin/env python3
"""Reutiliza las pruebas HTTPS/Storage con el perfil Render, sin red ni DB."""
import check_cloud_config
import sys

original = check_cloud_config.test_environment


def render_env():
    values = original()
    values.update(DJANGO_SETTINGS_MODULE='config.settings_render', DEMO_DOMAIN='',
                  RENDER_EXTERNAL_HOSTNAME='demo.example.invalid')
    return values


if __name__ == '__main__':
    check_cloud_config.test_environment = render_env
    sys.exit(check_cloud_config.main())
