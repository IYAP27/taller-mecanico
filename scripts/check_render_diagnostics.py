#!/usr/bin/env python3
"""Errores de configuración y logs seguros; no conecta a ninguna base/Storage."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from check_cloud_config import test_environment

ROOT=Path(__file__).resolve().parents[1]
DOMAIN='taller-mecanico-etzt.onrender.com'


def configuration():
    values=test_environment()
    values.update(DEMO_DOMAIN='',RENDER_EXTERNAL_HOSTNAME=DOMAIN)
    return values


class DiagnosticsTests(unittest.TestCase):
    def command(self, values, script='render-command.py', command='check'):
        env={**os.environ,**values}
        for key in configuration():
            if key not in values:env.pop(key,None)
        args=[sys.executable,'-B',str(ROOT/'deploy'/script)]
        if script=='render-command.py':args.append(command)
        result=subprocess.run(args,cwd=ROOT/'backend',env=env,capture_output=True,text=True,timeout=15)
        # No mostrar valores ni siquiera si falla una aserción.
        for key in ['DJANGO_SECRET_KEY','DEMO_DB_PASSWORD','SUPABASE_STORAGE_KEY']:
            value=values.get(key)
            assert not value or value not in result.stdout+result.stderr, 'Valor privado filtrado por el diagnóstico.'
        return result

    def test_public_domain_without_override(self):
        result=self.command(configuration())
        self.assertEqual(result.returncode,0)
        self.assertEqual(json.loads(result.stdout)['status'],'ok')
        self.assertFalse(result.stderr)

    def test_blank_domain_falls_back_to_render(self):
        values=configuration();values['DEMO_DOMAIN']='   '
        result=self.command(values)
        self.assertEqual(result.returncode,0)
        self.assertEqual(json.loads(result.stdout)['status'],'ok')

    def test_missing_variables_are_named_without_values(self):
        for key in ['TALLER_DEMO_ENABLED','TALLER_DEMO_ID','DJANGO_SECRET_KEY','DEMO_DB_HOST','DEMO_DB_NAME','DEMO_DB_USER','DEMO_DB_PASSWORD','SUPABASE_URL','SUPABASE_STORAGE_KEY','SUPABASE_STORAGE_BUCKET']:
            with self.subTest(variable=key):
                values=configuration();values.pop(key)
                result=self.command(values)
                self.assertEqual(result.returncode,1)
                report=json.loads(result.stdout)
                self.assertEqual(report['category'],'CONFIG_MISSING')
                self.assertEqual(report['variables'],[key])
                self.assertFalse(result.stderr)

    def test_invalid_configuration_does_not_echo_values(self):
        for key,value,category in [('TALLER_DEMO_ID','invalid-private-id','CONFIG_INVALID'),('DJANGO_SECRET_KEY','short-private-key','CONFIG_WEAK'),('DEMO_DOMAIN','https://invalid.example/path','CONFIG_INVALID'),('DEMO_DB_PORT','6543','CONFIG_INVALID'),('TALLER_DEMO_ENABLED','false','CONFIG_INVALID')]:
            with self.subTest(variable=key):
                values=configuration();values[key]=value
                result=self.command(values)
                report=json.loads(result.stdout)
                self.assertEqual(result.returncode,1)
                self.assertEqual(report['category'],category)
                self.assertEqual(report['variables'],[key])
                assert value not in result.stdout+result.stderr, 'Se filtró el valor inválido.'
                self.assertFalse(result.stderr)

    def test_parent_start_reports_first_stage(self):
        values=configuration();values.pop('DJANGO_SECRET_KEY')
        result=self.command(values,script='start-render.py')
        self.assertEqual(result.returncode,1)
        report=json.loads(result.stdout)
        self.assertEqual(report['stage'],'check')
        self.assertEqual(report['variables'],['DJANGO_SECRET_KEY'])
        self.assertNotIn('Traceback',result.stderr)

    def test_classification_never_includes_raw_exceptions(self):
        os.environ.update(configuration())
        os.environ['DJANGO_SETTINGS_MODULE']='config.settings_render'
        sys.path.insert(0,str(ROOT/'backend'))
        import django;django.setup()
        spec=importlib.util.spec_from_file_location('render_command',ROOT/'deploy/render-command.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        from django.db import OperationalError
        from django.core.management.base import SystemCheckError
        sentinel='private-payload-do-not-log'
        errors=[OperationalError('password authentication failed '+sentinel),OperationalError('could not translate host '+sentinel),OperationalError('Network is unreachable '+sentinel),SystemCheckError('(models.E001) '+sentinel),RuntimeError(sentinel)]
        for error in errors:
            report=module.classify(error)
            assert sentinel not in json.dumps(report), 'Texto de excepción filtrado.'
        self.assertEqual(module.classify(errors[0])['category'],'DATABASE_AUTH')
        self.assertEqual(module.classify(errors[3])['check_ids'],['models.E001'])


if __name__=='__main__':unittest.main(verbosity=2)
