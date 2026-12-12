"""
db_config.py - Resolución centralizada de la configuración de conexión a MySQL.

Soporta dos formas de configuración:
1. Variables individuales: DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME.
2. Una URL de conexión: DATABASE_URL o MYSQL_URL (formato Railway/Aiven).

En Railway la URL privada (mysql://...@mysql.railway.internal:3306/railway)
no usa TLS, por lo que DB_SSL se fuerza a false para esos hosts (incluidos
los proxies TCP *.rlwy.net / *.railway.app). DB_SSL solo se respeta para
hosts externos, como Aiven.
"""
import os
from urllib.parse import unquote, urlsplit

from dotenv import load_dotenv

load_dotenv()


def _env_bool(name, default=False):
    """Lee un booleano desde una variable de entorno, con fallback."""
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in ('true', '1', 't', 'yes', 'required', 'require')


def _is_railway_host(host):
    """Detecta hosts internos o proxies TCP de Railway."""
    hostname = (host or '').strip().lower()
    return (
        hostname.endswith('.railway.internal')
        or hostname.endswith('.rlwy.net')
        or hostname.endswith('.railway.app')
    )


def _parse_port(parsed, default=3306):
    """Extrae el puerto de una URL sin romper si viene vacío o inválido."""
    try:
        return parsed.port or default
    except ValueError:
        return default


def load_db_settings():
    """
    Devuelve un dict con host, port, user, password, name, timeout, ssl y url.

    Si DATABASE_URL o MYSQL_URL están definidas, tienen prioridad sobre las
    variables individuales DB_*. La contraseña y el usuario se decodifican
    (porcentaje) para admitir caracteres especiales.
    """
    raw_url = (os.getenv('DATABASE_URL') or os.getenv('MYSQL_URL') or '').strip()

    if raw_url:
        parsed = urlsplit(raw_url)
        host = parsed.hostname or 'localhost'
        port = _parse_port(parsed)
        user = unquote(parsed.username) if parsed.username else 'root'
        password = unquote(parsed.password) if parsed.password else ''
        db_name = unquote((parsed.path or '').lstrip('/').split('/', 1)[0])
        db_name = db_name or os.getenv('DB_NAME', 'serv_comunitario')

        # Railway no expone TLS en la red privada ni en el proxy TCP público:
        # se fuerza a false para evitar fallos de conexión. DB_SSL solo aplica
        # a hosts externos (por ejemplo Aiven).
        if _is_railway_host(host):
            ssl_enabled = False
        else:
            ssl_enabled = _env_bool('DB_SSL', True)

        return {
            'host': host,
            'port': port,
            'user': user,
            'password': password,
            'name': db_name,
            'timeout': float(os.getenv('DB_TIMEOUT', '5.0')),
            'ssl': ssl_enabled,
            'url': raw_url,
        }

    host = (os.getenv('DB_HOST') or 'localhost').strip()
    if _is_railway_host(host):
        ssl_enabled = False
    else:
        ssl_enabled = _env_bool('DB_SSL', host not in ('localhost', '127.0.0.1'))
    return {
        'host': host,
        'port': int(os.getenv('DB_PORT', '3306')),
        'user': os.getenv('DB_USER', 'root'),
        'password': os.getenv('DB_PASSWORD', ''),
        'name': os.getenv('DB_NAME', 'serv_comunitario'),
        'timeout': float(os.getenv('DB_TIMEOUT', '5.0')),
        'ssl': ssl_enabled,
        'url': None,
    }


def build_pymysql_kwargs(settings=None):
    """Construye los kwargs compatibles con pymysql.connect()."""
    settings = settings or load_db_settings()
    kwargs = {
        'host': settings['host'],
        'port': settings['port'],
        'user': settings['user'],
        'password': settings['password'],
        'database': settings['name'],
        'charset': 'utf8mb4',
        'connect_timeout': settings['timeout'],
        'read_timeout': settings['timeout'],
        'write_timeout': settings['timeout'],
    }
    if settings['ssl']:
        kwargs['ssl'] = {'ssl_mode': 'REQUIRED'}
    return kwargs
