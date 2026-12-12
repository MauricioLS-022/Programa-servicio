#!/usr/bin/env python
"""
create_admin.py - Crea o actualiza un usuario administrador de forma segura.

Uso:
    python scripts/create_admin.py --username admin --nombre Mauricio --apellido Leal
    python scripts/create_admin.py --username admin --password "MiClaveSegura123"

La contraseña también puede definirse con ADMIN_PASSWORD. Si no se indica,
se solicita por consola de forma oculta. La contraseña debe cumplir la
política del proyecto: mínimo 8 caracteres, mayúscula, minúscula y número.

Para ejecutarlo desde tu PC contra Railway, habilita "Public Access" en el
servicio MySQL y define DATABASE_URL con MYSQL_PUBLIC_URL.
"""
import argparse
import getpass
import os
import sys
import uuid
from pathlib import Path

import pymysql
from werkzeug.security import generate_password_hash

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from db_config import build_pymysql_kwargs, load_db_settings  # noqa: E402
from utils.validators import (  # noqa: E402
    validate_password_strength,
    validate_person_name,
    validate_username,
)


def parse_args():
    parser = argparse.ArgumentParser(description='Crea o actualiza un administrador.')
    parser.add_argument(
        '--username',
        default=os.getenv('ADMIN_USERNAME', 'admin'),
        help='Nombre de usuario (por defecto: admin)',
    )
    parser.add_argument(
        '--nombre',
        default=os.getenv('ADMIN_NOMBRE', 'Administrador'),
        help='Nombre(s) del administrador',
    )
    parser.add_argument(
        '--apellido',
        default=os.getenv('ADMIN_APELLIDO', 'Vino Nuevo'),
        help='Apellido(s) del administrador',
    )
    parser.add_argument(
        '--password',
        default=os.getenv('ADMIN_PASSWORD'),
        help='Contraseña (si se omite, se solicita por consola)',
    )
    return parser.parse_args()


def main():
    args = parse_args()

    ok, username = validate_username(args.username)
    if not ok:
        raise SystemExit(f'[ERROR] Usuario inválido: {username}')

    ok, nombre = validate_person_name(args.nombre, 'Nombre')
    if not ok:
        raise SystemExit(f'[ERROR] {nombre}')

    ok, apellido = validate_person_name(args.apellido, 'Apellido')
    if not ok:
        raise SystemExit(f'[ERROR] {apellido}')

    password = args.password
    if not password:
        password = getpass.getpass('Contraseña del admin: ')
        confirm = getpass.getpass('Repite la contraseña: ')
        if password != confirm:
            raise SystemExit('[ERROR] Las contraseñas no coinciden.')

    ok, message = validate_password_strength(password)
    if not ok:
        raise SystemExit(f'[ERROR] Contraseña insegura: {message}')

    settings = load_db_settings()
    print(
        f"[*] Conectando a {settings['user']}@{settings['host']}:"
        f"{settings['port']}/{settings['name']} (SSL={settings['ssl']})"
    )

    conn = pymysql.connect(
        cursorclass=pymysql.cursors.DictCursor,
        **build_pymysql_kwargs(settings),
    )
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT id FROM usuario WHERE username = %s', (username,))
            existing = cur.fetchone()
            password_hash = generate_password_hash(password)

            if existing:
                cur.execute(
                    """
                    UPDATE usuario
                       SET password = %s,
                           tipo_usuario = 'admin',
                           is_active = 1,
                           nombre = %s,
                           apellido = %s
                     WHERE id = %s
                    """,
                    (password_hash, nombre, apellido, existing['id']),
                )
                print(f'[OK] Administrador "{username}" actualizado correctamente.')
            else:
                cur.execute(
                    """
                    INSERT INTO usuario
                        (id, username, password, tipo_usuario, is_active, nombre, apellido)
                    VALUES
                        (%s, %s, %s, 'admin', 1, %s, %s)
                    """,
                    (str(uuid.uuid4()), username, password_hash, nombre, apellido),
                )
                print(f'[OK] Administrador "{username}" creado correctamente.')
        conn.commit()
    finally:
        conn.close()


if __name__ == '__main__':
    main()
