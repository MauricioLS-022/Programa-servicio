"""
Tests para la configuración de base de datos basada en URL:
- Parseo de DATABASE_URL / MYSQL_URL (host, puerto, usuario, contraseña y base).
- Decodificación de credenciales con caracteres especiales.
- Prioridad de DATABASE_URL sobre MYSQL_URL.
- Desactivación automática de SSL en hosts de Railway.
- Fallback a variables individuales DB_*.
"""
import os
import unittest
from unittest.mock import patch

from db_config import build_pymysql_kwargs, load_db_settings


class TestDatabaseUrlParsing(unittest.TestCase):

    def test_parse_mysql_url(self):
        env = {'DATABASE_URL': 'mysql://root:s3cret@mysql.railway.internal:3306/railway'}
        with patch.dict(os.environ, env, clear=True):
            settings = load_db_settings()

        self.assertEqual(settings['host'], 'mysql.railway.internal')
        self.assertEqual(settings['port'], 3306)
        self.assertEqual(settings['user'], 'root')
        self.assertEqual(settings['password'], 's3cret')
        self.assertEqual(settings['name'], 'railway')
        self.assertFalse(settings['ssl'], 'La red privada de Railway no usa TLS')

    def test_percent_encoded_credentials(self):
        env = {'MYSQL_URL': 'mysql://admin:p%40ss%3Aword@db.example.com:3307/defaultdb'}
        with patch.dict(os.environ, env, clear=True):
            settings = load_db_settings()

        self.assertEqual(settings['user'], 'admin')
        self.assertEqual(settings['password'], 'p@ss:word')
        self.assertEqual(settings['port'], 3307)
        self.assertEqual(settings['name'], 'defaultdb')
        self.assertTrue(settings['ssl'], 'Un host externo mantiene SSL por defecto')

    def test_database_url_precedes_mysql_url(self):
        env = {
            'DATABASE_URL': 'mysql://a:b@primary:3306/primary_db',
            'MYSQL_URL': 'mysql://c:d@secondary:3306/secondary_db',
        }
        with patch.dict(os.environ, env, clear=True):
            settings = load_db_settings()

        self.assertEqual(settings['host'], 'primary')
        self.assertEqual(settings['name'], 'primary_db')

    def test_railway_host_forces_ssl_disabled(self):
        env = {
            'DATABASE_URL': 'mysql://root:pass@mysql.railway.internal:3306/railway',
            'DB_SSL': 'true',
        }
        with patch.dict(os.environ, env, clear=True):
            settings = load_db_settings()

        self.assertFalse(settings['ssl'], 'Railway no soporta TLS; DB_SSL no debe forzarlo')

    def test_public_proxy_host_disables_ssl(self):
        for host in ('roundhouse.proxy.rlwy.net:12345', 'containers-us-west-1.railway.app:5432'):
            env = {'DATABASE_URL': f'mysql://root:pass@{host}/railway', 'DB_SSL': 'true'}
            with self.subTest(host=host), patch.dict(os.environ, env, clear=True):
                settings = load_db_settings()
                self.assertFalse(settings['ssl'])

    def test_fallback_to_individual_variables(self):
        env = {
            'DB_HOST': 'localhost',
            'DB_PORT': '3308',
            'DB_USER': 'root',
            'DB_PASSWORD': 'localpass',
            'DB_NAME': 'serv_comunitario',
            'DB_SSL': 'false',
        }
        with patch.dict(os.environ, env, clear=True):
            settings = load_db_settings()

        self.assertEqual(settings['host'], 'localhost')
        self.assertEqual(settings['port'], 3308)
        self.assertEqual(settings['name'], 'serv_comunitario')
        self.assertFalse(settings['ssl'])
        self.assertIsNone(settings['url'])

    def test_build_pymysql_kwargs_without_ssl(self):
        settings = {
            'host': 'localhost',
            'port': 3306,
            'user': 'root',
            'password': '',
            'name': 'serv_comunitario',
            'timeout': 5.0,
            'ssl': False,
            'url': None,
        }
        kwargs = build_pymysql_kwargs(settings)

        self.assertEqual(kwargs['host'], 'localhost')
        self.assertEqual(kwargs['database'], 'serv_comunitario')
        self.assertNotIn('ssl', kwargs)

    def test_build_pymysql_kwargs_with_ssl(self):
        settings = {
            'host': 'db.example.com',
            'port': 3306,
            'user': 'user',
            'password': 'secret',
            'name': 'db',
            'timeout': 5.0,
            'ssl': True,
            'url': None,
        }
        kwargs = build_pymysql_kwargs(settings)

        self.assertEqual(kwargs['ssl'], {'ssl_mode': 'REQUIRED'})


if __name__ == '__main__':
    unittest.main()
