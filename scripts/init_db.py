#!/usr/bin/env python
"""
init_db.py - Aplica schema.sql contra la base de datos configurada.

Uso local (apuntando a Railway mediante la URL pública):
    set DATABASE_URL=mysql://root:password@host.proxy.rlwy.net:PORT/railway
    python scripts/init_db.py

También acepta MYSQL_URL o las variables individuales DB_HOST/DB_PORT/etc.
En Railway, habilita "Public Access" en el servicio MySQL para obtener
MYSQL_PUBLIC_URL y poder ejecutar este script desde tu computadora.
"""
import sys
from pathlib import Path

import pymysql

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from db_config import build_pymysql_kwargs, load_db_settings  # noqa: E402


def split_sql_statements(sql):
    """Divide el archivo SQL en sentencias terminadas en punto y coma."""
    statements = []
    buffer = []

    for line in sql.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith('--'):
            continue
        buffer.append(line)
        if stripped.endswith(';'):
            statement = '\n'.join(buffer).strip()
            if statement:
                statements.append(statement[:-1].strip())
            buffer = []

    if buffer:
        remaining = '\n'.join(buffer).strip()
        if remaining:
            statements.append(remaining)

    return statements


def main():
    schema_path = ROOT / 'schema.sql'
    if not schema_path.exists():
        raise SystemExit(f'[ERROR] No se encontró el archivo {schema_path}')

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
        statements = split_sql_statements(schema_path.read_text(encoding='utf-8'))
        with conn.cursor() as cur:
            for statement in statements:
                cur.execute(statement)
        conn.commit()
        print(f'[OK] Esquema aplicado correctamente ({len(statements)} sentencias).')
    finally:
        conn.close()


if __name__ == '__main__':
    main()
