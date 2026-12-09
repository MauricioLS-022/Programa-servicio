"""
db_queries.py - Consultas reales a la base de datos para el dashboard.
Cada función recibe una conexión PyMySQL y retorna un dict con la
estructura exacta que espera el template dashboard_admin.html.

Si la consulta no retorna datos (tablas vacías), retorna valores por
defecto (0, listas vacías) en lugar de mock.
"""

from datetime import date, timedelta, datetime
import uuid

from pymysql.cursors import Cursor


def formatear_hora(valor) -> str:
    """Formatea valores de hora (timedelta, time, datetime, str) al formato estándar HH:MM."""
    if not valor:
        return ''
    # PyMySQL entrega campos TIME como datetime.timedelta
    if isinstance(valor, timedelta) or hasattr(valor, 'total_seconds'):
        total_segundos = int(valor.total_seconds()) % 86400
        horas = total_segundos // 3600
        minutos = (total_segundos % 3600) // 60
        return f"{horas:02d}:{minutos:02d}"
    if hasattr(valor, 'strftime'):
        return valor.strftime("%H:%M")

    val_str = str(valor).strip()
    if ':' in val_str:
        partes = val_str.split(':')
        if len(partes) >= 2 and partes[0].isdigit() and partes[1].isdigit():
            return f"{int(partes[0]):02d}:{int(partes[1]):02d}"
    return val_str[:5] if len(val_str) >= 5 else val_str


def formatear_horario_cdp(hr_val, fecha_val) -> str:
    """
    Formatea el horario en formato amigable 'Día · h:mm AM/PM'.
    Si no hay datos, retorna el estándar institucional 'Miércoles · 7:00 PM'.
    """
    from datetime import datetime
    dias_semana = {0: 'Lunes', 1: 'Martes', 2: 'Miércoles', 3: 'Jueves', 4: 'Viernes', 5: 'Sábado', 6: 'Domingo'}

    # 1. Determinar día de la semana
    dia_txt = 'Miércoles'
    if fecha_val:
        if isinstance(fecha_val, str):
            try:
                f_obj = datetime.strptime(fecha_val[:10], '%Y-%m-%d')
                dia_txt = dias_semana.get(f_obj.weekday(), 'Miércoles')
            except Exception:
                pass
        elif hasattr(fecha_val, 'weekday'):
            dia_txt = dias_semana.get(fecha_val.weekday(), 'Miércoles')

    # 2. Determinar y convertir hora a formato 12h (AM/PM)
    if not hr_val:
        return f"{dia_txt} · 7:00 PM"

    hora_24 = formatear_hora(hr_val)
    if not hora_24 or ':' not in hora_24:
        return f"{dia_txt} · 7:00 PM"

    try:
        partes = hora_24.split(':')
        h = int(partes[0])
        m = int(partes[1])
        suffix = 'AM' if h < 12 else 'PM'
        h12 = h % 12
        if h12 == 0:
            h12 = 12
        return f"{dia_txt} · {h12}:{m:02d} {suffix}"
    except Exception:
        return f"{dia_txt} · {hora_24}"


def get_usuarios(conn, search='', rol='', page=1, per_page=5):
    """Obtiene usuarios paginados para el directorio administrativo."""
    offset = (page - 1) * per_page if per_page is not None else 0
    filters = []
    params = []

    if search:
        filters.append("(u.nombre LIKE %s OR u.apellido LIKE %s OR u.username LIKE %s)")
        search_value = f"%{search}%"
        params.extend([search_value, search_value, search_value])
    if rol:
        filters.append("u.tipo_usuario = %s")
        params.append(rol)

    where_clause = f"WHERE {' AND '.join(filters)}" if filters else ''
    cur = conn.cursor()
    cur.execute(f"SELECT COUNT(*) AS total FROM usuario u {where_clause}", params)
    total = int(cur.fetchone()['total'])

    pagination_clause = "LIMIT %s OFFSET %s" if per_page is not None else ""
    pagination_params = [per_page, offset] if per_page is not None else []
    cur.execute(f"""
        SELECT u.id, u.username, u.nombre, u.apellido, u.tipo_usuario AS rol, u.is_active,
               (SELECT r.nombre FROM red r WHERE r.supervisor_id = u.id LIMIT 1) AS red_nombre,
               (SELECT c.codigo FROM cdp c WHERE c.usuario_id = u.id LIMIT 1) AS cdp_codigo
        FROM usuario u
        {where_clause}
        ORDER BY u.nombre IS NULL, u.nombre, u.apellido IS NULL, u.apellido, u.username
        {pagination_clause}
    """, [*params, *pagination_params])
    usuarios = cur.fetchall() or []

    cur.execute("SELECT COUNT(*) AS total FROM usuario WHERE is_active = 1")
    total_activos = int(cur.fetchone()['total'])
    cur.close()
    return usuarios, total, total_activos


def get_lideres(conn, search='', rol='', red_id='', cdp_id='', supervisor_red_id=None, page=1, per_page=10):
    """Obtiene líderes paginados junto con las opciones de sus filtros."""
    offset = (page - 1) * per_page if per_page is not None else 0
    filters = []
    params = []

    if search:
        filters.append("(CONCAT(l.nombre, ' ', l.apellido) LIKE %s OR l.telefono LIKE %s)")
        search_value = f"%{search}%"
        params.extend([search_value, search_value])
    if rol:
        filters.append("l.rol = %s")
        params.append(rol)
    if red_id:
        filters.append("c.red_id = %s")
        params.append(red_id)
    if cdp_id:
        filters.append("l.cdp_id = %s")
        params.append(cdp_id)
    if supervisor_red_id is not None:
        filters.append("c.red_id = %s")
        params.append(supervisor_red_id)

    where_clause = f"WHERE {' AND '.join(filters)}" if filters else ''
    cur = conn.cursor()
    cur.execute(f"""
        SELECT COUNT(*) AS total
        FROM lider l
        JOIN cdp c ON c.id = l.cdp_id
        {where_clause}
    """, params)
    total = int(cur.fetchone()['total'])

    pagination_clause = "LIMIT %s OFFSET %s" if per_page is not None else ""
    pagination_params = [per_page, offset] if per_page is not None else []
    cur.execute(f"""
        SELECT l.id, l.nombre, l.apellido, l.rol, l.telefono, l.is_active,
               c.id AS cdp_id, c.codigo AS cdp_nombre, c.is_active AS cdp_is_active,
               r.id AS red_id, r.nombre AS red_nombre
        FROM lider l
        JOIN cdp c ON c.id = l.cdp_id
        LEFT JOIN red r ON r.id = c.red_id
        {where_clause}
        ORDER BY l.nombre, l.apellido
        {pagination_clause}
    """, [*params, *pagination_params])
    lideres = cur.fetchall() or []

    cur.execute("SELECT id, nombre FROM red ORDER BY nombre")
    redes = cur.fetchall() or []
    cur.execute("SELECT id, codigo AS nombre, red_id FROM cdp ORDER BY codigo")
    casas = cur.fetchall() or []
    cur.close()
    return lideres, total, redes, casas


# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------
def _asistencia_fila(row):
    """Calcula la asistencia total de un registro de reporte."""
    return (
        (row.get('nro_regulares') or 0)
        + (row.get('nro_niños') or 0)
        + (row.get('nro_visitas') or 0)
        + (row.get('nro_comprometidos') or 0)
    )


def _semana_label(fecha):
    """Retorna una etiqueta legible tipo 'Sem 1' a partir de una fecha."""
    dia = fecha.day
    if dia <= 7:
        return 'Sem 1'
    elif dia <= 14:
        return 'Sem 2'
    elif dia <= 21:
        return 'Sem 3'
    else:
        return 'Sem 4'


def formatear_fecha_corta(fecha_val) -> str:
    """Formatea una fecha como fecha corta legible en español (ej. '28 Ago', '04 Sep')."""
    if not fecha_val:
        return ''
    meses_abr = {
        1: 'Ene', 2: 'Feb', 3: 'Mar', 4: 'Abr', 5: 'May', 6: 'Jun',
        7: 'Jul', 8: 'Ago', 9: 'Sep', 10: 'Oct', 11: 'Nov', 12: 'Dic'
    }
    if isinstance(fecha_val, str):
        f_str = fecha_val.strip()
        try:
            fecha_val = date.fromisoformat(f_str[:10])
        except Exception:
            for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%Y/%m/%d', '%d-%m-%Y'):
                try:
                    fecha_val = datetime.strptime(f_str[:10], fmt).date()
                    break
                except Exception:
                    continue
            else:
                return f_str
    if hasattr(fecha_val, 'day') and hasattr(fecha_val, 'month'):
        return f"{fecha_val.day:02d} {meses_abr.get(fecha_val.month, '')}"
    return str(fecha_val)


def formatear_mes_nombre(fecha_val) -> str:
    """Formatea una fecha retornando el nombre abreviado del mes en español (ej. 'Ene', 'Feb')."""
    if not fecha_val:
        return ''
    meses_abr = {
        1: 'Ene', 2: 'Feb', 3: 'Mar', 4: 'Abr', 5: 'May', 6: 'Jun',
        7: 'Jul', 8: 'Ago', 9: 'Sep', 10: 'Oct', 11: 'Nov', 12: 'Dic'
    }
    if isinstance(fecha_val, str):
        f_str = fecha_val.strip()
        try:
            fecha_val = date.fromisoformat(f_str[:10])
        except Exception:
            try:
                fecha_val = datetime.strptime(f_str[:10], '%Y-%m-%d').date()
            except Exception:
                return f_str
    if hasattr(fecha_val, 'month'):
        return meses_abr.get(fecha_val.month, '')
    return str(fecha_val)


def _obtener_rango_periodo(periodo='semana', mes=None, anio=None):
    """Retorna (fecha_inicio, fecha_fin) para el período solicitado según el calendario natural."""
    hoy = date.today()
    try:
        target_year = int(anio) if anio is not None and str(anio).isdigit() else hoy.year
    except Exception:
        target_year = hoy.year

    if periodo == 'mes':
        try:
            target_month = int(mes) if mes is not None and str(mes).isdigit() and 1 <= int(mes) <= 12 else hoy.month
        except Exception:
            target_month = hoy.month
        inicio = date(target_year, target_month, 1)
        if target_month == 12:
            fin = date(target_year, 12, 31)
        else:
            fin = date(target_year, target_month + 1, 1) - timedelta(days=1)
        return inicio, fin
    elif periodo == 'anio':
        return date(target_year, 1, 1), date(target_year, 12, 31)
    return hoy - timedelta(days=7), hoy


def _obtener_metadatos_periodo(periodo='semana', fecha_desde=None, fecha_hasta=None, mes=None, anio=None):
    """Genera etiquetas amigables del período para títulos y subtítulos del dashboard."""
    hoy = date.today()
    target_year = fecha_desde.year if (fecha_desde and hasattr(fecha_desde, 'year')) else hoy.year
    target_month = fecha_desde.month if (fecha_desde and hasattr(fecha_desde, 'month')) else hoy.month
    meses_completos = ['', 'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']

    if periodo == 'mes':
        nombre_m = meses_completos[target_month]
        return {
            'periodo_nombre': f"{nombre_m} {target_year}",
            'nombre_mes': nombre_m,
            'mes_numero': target_month,
            'anio': target_year,
        }
    elif periodo == 'anio':
        return {
            'periodo_nombre': f"Año {target_year}",
            'nombre_mes': '',
            'mes_numero': None,
            'anio': target_year,
        }
    return {
        'periodo_nombre': 'Esta Semana',
        'nombre_mes': '',
        'mes_numero': None,
        'anio': target_year,
    }


def _periodo_a_fecha(periodo='semana', mes=None, anio=None):
    """Convierte un período ('semana', 'mes', 'anio') a la fecha límite desde."""
    return _obtener_rango_periodo(periodo, mes=mes, anio=anio)[0]


# ---------------------------------------------------------------------------
# Vista General
# ---------------------------------------------------------------------------
_currency_columns_checked = False


def _ensure_currency_columns(cursor):
    """Asegura que las columnas ofrendas_bs y ofrendas_usd existan en la tabla reporte una sola vez en el ciclo de la app."""
    global _currency_columns_checked
    if _currency_columns_checked:
        return
    try:
        cursor.execute("SHOW COLUMNS FROM reporte LIKE 'ofrendas_bs'")
        if not cursor.fetchone():
            cursor.execute("ALTER TABLE reporte ADD COLUMN ofrendas_bs DECIMAL(10,2) NOT NULL DEFAULT 0.00")
        cursor.execute("SHOW COLUMNS FROM reporte LIKE 'ofrendas_usd'")
        if not cursor.fetchone():
            cursor.execute("ALTER TABLE reporte ADD COLUMN ofrendas_usd DECIMAL(10,2) NOT NULL DEFAULT 0.00")
        _currency_columns_checked = True
    except Exception:
        pass


def get_metricas_generales(conn, periodo='semana', include_alertas=True, mes=None, anio=None):
    """Query real de métricas generales de toda la iglesia según el período ('semana', 'mes', 'anio')."""
    cur = conn.cursor()
    _ensure_currency_columns(cur)

    hoy = date.today()
    fecha_desde, fecha_hasta = _obtener_rango_periodo(periodo, mes=mes, anio=anio)
    periodo_meta = _obtener_metadatos_periodo(periodo, fecha_desde, fecha_hasta, mes=mes, anio=anio)

    # --- KPIs principales (filtrados por el período analizado) ---
    try:
        cur.execute("""
            SELECT
                COALESCE(SUM(rep.nro_regulares + rep.nro_niños + rep.nro_visitas + rep.nro_comprometidos), 0) AS total_asistencia,
                COALESCE(SUM(rep.nro_regulares), 0) AS regulares,
                COALESCE(SUM(rep.nro_niños), 0) AS ninos,
                COALESCE(SUM(rep.nro_visitas), 0) AS visitas,
                COALESCE(SUM(rep.nro_comprometidos), 0) AS comprometidos,
                COALESCE(SUM(rep.ofrendas_usd), 0) AS ofrendas_usd,
                COALESCE(SUM(rep.ofrendas_bs), 0) AS ofrendas_bs,
                COALESCE(SUM(rep.confesiones), 0) AS conversiones,
                COALESCE(SUM(rep.reconciliaciones), 0) AS reconciliaciones,
                COALESCE(SUM(rep.cesta_amor), 0) AS cestas_amor,
                COALESCE(SUM(rep.nro_visitas), 0) AS total_visitas,
                COUNT(DISTINCT rep.cdp_id) AS reportes_enviados
            FROM reporte rep
            JOIN cdp c ON rep.cdp_id = c.id
            WHERE c.is_active = 1 AND rep.fecha BETWEEN %s AND %s
        """, (fecha_desde, fecha_hasta))
        kpis = cur.fetchone() or {}
    except Exception:
        kpis = {}

    # Total casas activas como base de cálculo
    cur.execute("SELECT COUNT(*) AS total FROM cdp WHERE is_active = 1")
    total_casas = cur.fetchone()['total']

    # Cumplimiento: casas activas con reporte en el período analizado / total casas activas
    con_reporte = int(kpis.get('reportes_enviados', 0) or 0)
    cumplimiento = round((con_reporte / total_casas * 100) if total_casas > 0 else 0)
    casas_pendientes = max(total_casas - con_reporte, 0)
    total_sin_reporte_7d = casas_pendientes

    # Lista de casas activas sin reporte en el período analizado
    cur.execute("""
        SELECT c.id, c.codigo
        FROM cdp c
        WHERE c.is_active = 1
          AND NOT EXISTS (
              SELECT 1 FROM reporte r
              WHERE r.cdp_id = c.id AND r.fecha BETWEEN %s AND %s
          )
        ORDER BY c.codigo
    """, (fecha_desde, fecha_hasta))
    faltantes_global = cur.fetchall() or []
    casas_sin_reporte_ids = [f['id'] for f in faltantes_global]
    casas_sin_reporte_codigos = [f['codigo'] for f in faltantes_global]

    # --- Distribución del período (coherente con total_asistencia y donut) ---
    distribucion = {
        'regulares': int(kpis.get('regulares', 0) or 0),
        'ninos': int(kpis.get('ninos', 0) or 0),
        'visitas': int(kpis.get('visitas', 0) or 0),
        'comprometidos': int(kpis.get('comprometidos', 0) or 0),
    }

    # --- Tendencia adaptada al período ---
    if periodo == 'anio':
        # Agrupación mensual en el año (rango continuo entre primer y último mes con reportes)
        cur.execute("""
            SELECT
                MONTH(rep.fecha) AS num_mes,
                COALESCE(SUM(rep.nro_regulares + rep.nro_niños + rep.nro_visitas + rep.nro_comprometidos), 0) AS asistencia
            FROM reporte rep
            JOIN cdp c ON rep.cdp_id = c.id
            WHERE c.is_active = 1 AND rep.fecha BETWEEN %s AND %s
            GROUP BY num_mes
            HAVING asistencia > 0
            ORDER BY num_mes ASC
        """, (fecha_desde, fecha_hasta))
        rows = cur.fetchall() or []
        asist_map = {int(r['num_mes']): int(r['asistencia'] or 0) for r in rows}
        meses_con_asistencia = [int(r['num_mes']) for r in rows if (r.get('asistencia') or 0) > 0]

        meses_nombres = ['', 'Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']
        meses_completos = ['', 'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']

        if meses_con_asistencia:
            min_mes = min(meses_con_asistencia)
            max_mes = max(meses_con_asistencia)
            tendencia = [
                {
                    'semana': meses_nombres[m],
                    'num_mes': m,
                    'asistencia': asist_map.get(m, 0),
                    'porcentaje': 0,
                    'fecha_completa': f"{meses_completos[m]} {fecha_desde.year}",
                }
                for m in range(min_mes, max_mes + 1)
            ]
        else:
            m_curr = fecha_desde.month if fecha_desde else hoy.month
            tendencia = [
                {
                    'semana': meses_nombres[m_curr],
                    'num_mes': m_curr,
                    'asistencia': 0,
                    'porcentaje': 0,
                    'fecha_completa': f"{meses_completos[m_curr]} {fecha_desde.year if fecha_desde else hoy.year}",
                }
            ]
        max_asistencia = max((item['asistencia'] for item in tendencia), default=0)
        for item in tendencia:
            item['porcentaje'] = round(item['asistencia'] / max_asistencia * 100) if max_asistencia > 0 else 0
    elif periodo == 'mes':
        # Agrupación semanal en el mes calendario analizado (Semanas 1 a 4/5)
        cur.execute("""
            SELECT
                CASE
                    WHEN DAYOFMONTH(rep.fecha) BETWEEN 1 AND 7 THEN 1
                    WHEN DAYOFMONTH(rep.fecha) BETWEEN 8 AND 14 THEN 2
                    WHEN DAYOFMONTH(rep.fecha) BETWEEN 15 AND 21 THEN 3
                    WHEN DAYOFMONTH(rep.fecha) BETWEEN 22 AND 28 THEN 4
                    ELSE 5
                END AS num_semana,
                COALESCE(SUM(rep.nro_regulares + rep.nro_niños + rep.nro_visitas + rep.nro_comprometidos), 0) AS asistencia
            FROM reporte rep
            JOIN cdp c ON rep.cdp_id = c.id
            WHERE c.is_active = 1 AND rep.fecha BETWEEN %s AND %s
            GROUP BY num_semana
            ORDER BY num_semana ASC
        """, (fecha_desde, fecha_hasta))
        semanas_map = {row['num_semana']: int(row['asistencia'] or 0) for row in (cur.fetchall() or [])}
        num_dias_mes = fecha_hasta.day
        total_semanas_mes = 5 if num_dias_mes > 28 else 4
        tendencia = []
        for w in range(1, total_semanas_mes + 1):
            dia_ini = 1 + (w - 1) * 7
            dia_fin = min(w * 7, num_dias_mes)
            d_ini = date(fecha_desde.year, fecha_desde.month, dia_ini)
            d_fin = date(fecha_desde.year, fecha_desde.month, dia_fin)
            tendencia.append({
                'semana': f"Sem {w}",
                'rango_fecha': f"{d_ini.strftime('%d')}-{formatear_fecha_corta(d_fin)}",
                'asistencia': semanas_map.get(w, 0),
                'porcentaje': 0,
                'fecha_completa': f"Semana {w} ({formatear_fecha_corta(d_ini)} - {formatear_fecha_corta(d_fin)})",
            })
        max_asistencia = max((item['asistencia'] for item in tendencia), default=0)
        for item in tendencia:
            item['porcentaje'] = round(item['asistencia'] / max_asistencia * 100) if max_asistencia > 0 else 0
    else:
        # Período semanal: Desglose individual de asistencia por cada Red en esta semana
        cur.execute("""
            SELECT
                r.id,
                r.nombre AS nombre_red,
                COALESCE(SUM(rep.nro_regulares + rep.nro_niños + rep.nro_visitas + rep.nro_comprometidos), 0) AS asistencia
            FROM red r
            LEFT JOIN cdp c ON c.red_id = r.id AND c.is_active = 1
            LEFT JOIN reporte rep ON rep.cdp_id = c.id AND rep.fecha BETWEEN %s AND %s
            GROUP BY r.id, r.nombre
            ORDER BY r.id ASC
        """, (fecha_desde, fecha_hasta))
        rows_tendencia = cur.fetchall() or []
        max_asistencia = max((int(r['asistencia'] or 0) for r in rows_tendencia), default=0)
        tendencia = [
            {
                'semana': r['nombre_red'],
                'asistencia': int(r['asistencia'] or 0),
                'porcentaje': round(int(r['asistencia'] or 0) / max_asistencia * 100) if max_asistencia > 0 else 0,
                'fecha_completa': f"{r['nombre_red']} · Esta semana",
            }
            for r in rows_tendencia
        ]
    promedio_tendencia = round(sum(item['asistencia'] for item in tendencia) / len(tendencia)) if tendencia else 0

    # --- Ranking de redes (Base: Casas activas, Ventana: período analizado) restringido al Top 3 ---
    cur.execute("""
        SELECT
            r.nombre AS nombre,
            COUNT(DISTINCT c.id) AS total_casas,
            COUNT(DISTINCT CASE WHEN rep.fecha BETWEEN %s AND %s THEN rep.cdp_id END) AS casas_reportadas,
            COALESCE(SUM(CASE WHEN rep.fecha BETWEEN %s AND %s THEN rep.nro_regulares + rep.nro_niños + rep.nro_visitas + rep.nro_comprometidos ELSE 0 END), 0) AS asistencia_semana,
            COALESCE(SUM(rep.nro_regulares + rep.nro_niños + rep.nro_visitas + rep.nro_comprometidos), 0) AS asistencia_total,
            ROUND(
                COUNT(DISTINCT CASE WHEN rep.fecha BETWEEN %s AND %s THEN rep.cdp_id END)
                / GREATEST(COUNT(DISTINCT c.id), 1) * 100
            ) AS cumplimiento,
            COALESCE(CONCAT(u.nombre, ' ', u.apellido), 'Sin supervisor') AS supervisor
        FROM red r
        LEFT JOIN cdp c ON c.red_id = r.id AND c.is_active = 1
        LEFT JOIN reporte rep ON rep.cdp_id = c.id
        LEFT JOIN usuario u ON r.supervisor_id = u.id
        GROUP BY r.id, r.nombre, u.nombre, u.apellido
        ORDER BY cumplimiento DESC, asistencia_semana DESC, asistencia_total DESC
    """, (fecha_desde, fecha_hasta, fecha_desde, fecha_hasta, fecha_desde, fecha_hasta))
    ranking = cur.fetchall() or []
    for r in ranking:
        n_clean = (r['nombre'] or '').lower().strip()
        if 'sur' in n_clean:
            r['color_class'] = 'sur'
        elif 'central' in n_clean:
            r['color_class'] = 'central'
        elif 'hebr' in n_clean or 'cielo' in n_clean:
            r['color_class'] = 'hebron'
        else:
            r['color_class'] = 'default'

        r['asistencia_semana'] = int(r.get('asistencia_semana', 0) or 0)
        r['asistencia_total'] = int(r.get('asistencia_total', 0) or 0)
        r['asistencia'] = r['asistencia_semana']
        r['casas_reportadas'] = int(r.get('casas_reportadas', 0) or 0)
        r['total_casas'] = int(r.get('total_casas', 0) or 0)
        r['cumplimiento'] = int(r.get('cumplimiento', 0) or 0)

    # Restringir ranking de redes al podio de los 3 primeros
    ranking = ranking[:3]

    # --- Alertas: casas activas sin reporte en 14+ días (umbral fijo por regla institucional) ---
    if include_alertas:
        cur.execute("""
            SELECT
                c.codigo,
                c.anfitrion AS nombre,
                r.nombre AS red,
                DATEDIFF(CURDATE(), MAX(rep.fecha)) AS dias_sin_reporte,
                COALESCE(
                    (SELECT CONCAT(l.nombre, ' ', l.apellido) FROM lider l WHERE l.cdp_id = c.id AND l.rol = 'Lider' LIMIT 1),
                    (SELECT CONCAT(l.nombre, ' ', l.apellido) FROM lider l WHERE l.cdp_id = c.id LIMIT 1),
                    'Sin asignar'
                ) AS lider,
                COALESCE(c.telefono, (SELECT l.telefono FROM lider l WHERE l.cdp_id = c.id AND l.telefono IS NOT NULL LIMIT 1), '') AS telefono
            FROM cdp c
            LEFT JOIN reporte rep ON rep.cdp_id = c.id
            LEFT JOIN red r ON c.red_id = r.id
            LEFT JOIN usuario u ON c.usuario_id = u.id
            WHERE c.is_active = 1
            GROUP BY c.id, c.codigo, c.anfitrion, c.telefono, r.nombre, u.nombre, u.apellido
            HAVING dias_sin_reporte > 14 OR dias_sin_reporte IS NULL
            ORDER BY dias_sin_reporte DESC
        """)
        alertas_raw = cur.fetchall() or []
        alertas = [
            {
                'nombre': a['nombre'] or a['codigo'],
                'codigo': a['codigo'],
                'red': a['red'] or '',
                'dias_sin_reporte': a['dias_sin_reporte'] if a['dias_sin_reporte'] else 999,
                'motivo': 'Sin reporte reciente' if a['dias_sin_reporte'] is None else f"{a['dias_sin_reporte']} días sin reporte",
                'lider': a['lider'] or 'Sin asignar',
                'telefono': a['telefono'] or '',
            }
            for a in alertas_raw
        ]
    else:
        alertas = []

    cur.close()

    return {
        'total_asistencia': int(kpis.get('total_asistencia', 0) or 0),
        'cumplimiento': cumplimiento,
        'ofrendas_usd': float(kpis.get('ofrendas_usd', 0.0) or 0.0),
        'ofrendas_bs': float(kpis.get('ofrendas_bs', 0.0) or 0.0),
        'conversiones': int(kpis.get('conversiones', 0) or 0),
        'reconciliaciones': int(kpis.get('reconciliaciones', 0) or 0),
        'cestas_amor': int(kpis.get('cestas_amor', 0) or 0),
        'total_visitas': int(kpis.get('total_visitas', 0) or 0),
        'total_casas': total_casas,
        'casas_con_reporte': con_reporte,
        'casas_pendientes': casas_pendientes,
        'total_sin_reporte_7d': total_sin_reporte_7d,
        'casas_sin_reporte_ids': casas_sin_reporte_ids,
        'casas_sin_reporte_codigos': casas_sin_reporte_codigos,
        'casas_sin_reporte_7d': casas_sin_reporte_codigos,
        'reportes_enviados': con_reporte,
        'distribucion': distribucion,
        'tendencia': tendencia,
        'tendencia_semanas': tendencia,
        'promedio_tendencia': promedio_tendencia,
        'ranking_redes': ranking,
        'alertas': alertas,
        'periodo': periodo,
        **periodo_meta,
    }


# ---------------------------------------------------------------------------
# Vista Red
# ---------------------------------------------------------------------------
def get_metricas_red(conn, red_id, periodo='semana', mes=None, anio=None):
    """Query real de métricas para una red específica según el período ('semana', 'mes', 'anio')."""
    cur = conn.cursor()

    # --- Datos de la red + supervisor ---
    cur.execute("""
        SELECT
            r.nombre AS nombre_red,
            COALESCE(CONCAT(u.nombre, ' ', u.apellido), 'Sin asignar') AS supervisor
        FROM red r
        LEFT JOIN usuario u ON r.supervisor_id = u.id
        WHERE r.id = %s
    """, (red_id,))
    red_info = cur.fetchone()
    if not red_info:
        cur.close()
        return None
    nombre_red = red_info['nombre_red']
    supervisor = red_info['supervisor'] or ''

    # --- Total casas activas de la red ---
    cur.execute("SELECT COUNT(*) AS total FROM cdp WHERE red_id = %s AND is_active = 1", (red_id,))
    casas_activas_row = cur.fetchone()
    casas_activas = int(casas_activas_row['total']) if casas_activas_row else 0

    # --- KPIs de la red (Base: Casas activas, Ventana: período analizado) ---
    hoy = date.today()
    fecha_desde, fecha_hasta = _obtener_rango_periodo(periodo, mes=mes, anio=anio)
    periodo_meta = _obtener_metadatos_periodo(periodo, fecha_desde, fecha_hasta, mes=mes, anio=anio)
    try:
        cur.execute("""
            SELECT
                COALESCE(SUM(rep.nro_regulares + rep.nro_niños + rep.nro_visitas + rep.nro_comprometidos), 0) AS asistencia_total,
                COALESCE(SUM(rep.nro_regulares), 0) AS regulares,
                COALESCE(SUM(rep.nro_niños), 0) AS ninos,
                COALESCE(SUM(rep.nro_visitas), 0) AS visitas,
                COALESCE(SUM(rep.nro_comprometidos), 0) AS comprometidos,
                COALESCE(SUM(rep.confesiones), 0) AS conversiones,
                COALESCE(SUM(rep.ofrendas_usd), 0) AS ofrendas_usd,
                COALESCE(SUM(rep.ofrendas_bs), 0) AS ofrendas_bs,
                COUNT(DISTINCT rep.cdp_id) AS casas_con_reporte
            FROM reporte rep
            JOIN cdp c ON rep.cdp_id = c.id
            WHERE c.red_id = %s AND c.is_active = 1 AND rep.fecha BETWEEN %s AND %s
        """, (red_id, fecha_desde, fecha_hasta))
        kpis = cur.fetchone() or {}
    except Exception:
        kpis = {}

    asistencia_total = int(kpis.get('asistencia_total', 0) or 0)
    promedio_casa = round(asistencia_total / casas_activas) if casas_activas > 0 else 0

    # --- Distribución consolidada de la red en el período activo ---
    distribucion = {
        'regulares': int(kpis.get('regulares', 0) or 0),
        'ninos': int(kpis.get('ninos', 0) or 0),
        'visitas': int(kpis.get('visitas', 0) or 0),
        'comprometidos': int(kpis.get('comprometidos', 0) or 0),
    }

    # --- Lista de casas con estado ---
    cur.execute("""
        SELECT
            c.id,
            c.codigo,
            c.anfitrion,
            c.telefono,
            c.is_active,
            COALESCE(SUM(CASE WHEN rep.fecha BETWEEN %s AND %s THEN rep.nro_regulares + rep.nro_niños + rep.nro_visitas + rep.nro_comprometidos ELSE 0 END), 0) AS asistencia_semana,
            COALESCE(SUM(CASE WHEN rep.fecha BETWEEN %s AND %s THEN rep.nro_visitas ELSE 0 END), 0) AS visitas_semana,
            COALESCE(SUM(rep.nro_regulares + rep.nro_niños + rep.nro_visitas + rep.nro_comprometidos), 0) AS asistencia_total_cdp,
            MAX(rep.fecha) AS ultimo_reporte,
            COALESCE(
                (SELECT CONCAT(l.nombre, ' ', l.apellido) FROM lider l WHERE l.cdp_id = c.id AND l.rol = 'Lider' LIMIT 1),
                (SELECT CONCAT(l.nombre, ' ', l.apellido) FROM lider l WHERE l.cdp_id = c.id LIMIT 1),
                'Sin asignar'
            ) AS lider,
            DATEDIFF(CURDATE(), MAX(rep.fecha)) AS dias_desde_reporte
        FROM cdp c
        LEFT JOIN reporte rep ON rep.cdp_id = c.id
        LEFT JOIN usuario u ON c.usuario_id = u.id
        WHERE c.red_id = %s
        GROUP BY c.id, c.codigo, c.anfitrion, c.telefono, c.is_active, u.nombre, u.apellido
        ORDER BY c.codigo
    """, (fecha_desde, fecha_hasta, fecha_desde, fecha_hasta, red_id))
    casas_raw = cur.fetchall() or []

    dias_limite = 30 if periodo == 'mes' else (365 if periodo == 'anio' else 7)
    casas = []
    for c in casas_raw:
        is_act = bool(c.get('is_active', 1)) if c.get('is_active') is not None else True
        dias = c['dias_desde_reporte']
        rep_periodo = (dias is not None and dias <= dias_limite)
        if not is_act:
            estado = 'pausada'
        elif rep_periodo:
            estado = 'verde'
        elif dias is not None and dias <= 14:
            estado = 'amarillo'
        else:
            estado = 'rojo'

        asist = int(c.get('asistencia_semana', 0) or 0)
        vis = int(c.get('visitas_semana', 0) or 0)

        casas.append({
            'id': c.get('id'),
            'nombre': c.get('anfitrion') or f"Casa {c['codigo']}",
            'codigo': c['codigo'],
            'asistencia': asist,
            'estado': estado,
            'is_active': is_act,
            'reporte_reciente_7d': (dias is not None and dias <= 7),
            'reporte_reciente_periodo': rep_periodo,
            'lider': c['lider'] or 'Sin asignar',
            'visitas': vis,
            'telefono': c.get('telefono') or '',
        })

    # --- Alertas zonal: solo casas activas con >14 días sin reporte (umbral fijo institucional) ---
    alertas_zonal = [
        {
            'nombre': c.get('anfitrion') or f"Casa {c['codigo']}",
            'codigo': c['codigo'],
            'dias_sin_reporte': c['dias_desde_reporte'] if c['dias_desde_reporte'] else 999,
            'motivo': 'Sin reporte reciente' if c['dias_desde_reporte'] is None else f"{c['dias_desde_reporte']} días sin reporte",
            'lider': c['lider'] or 'Sin asignar',
            'telefono': c.get('telefono') or '',
        }
        for c in casas_raw
        if bool(c.get('is_active', 1)) and (c['dias_desde_reporte'] is None or c['dias_desde_reporte'] > 14)
    ]

    # --- Top crecimiento: casa con mayor asistencia reciente ---
    top_growth = {}
    if casas:
        best = max(casas, key=lambda x: (x['asistencia'], x['visitas']))
        top_growth = {
            'nombre': best['nombre'],
            'codigo': best['codigo'],
            'tasa': f"+{best['asistencia']}",
            'visitas': best['visitas'],
            'lider': best['lider'],
        }

    # --- Cumplimiento de la red en el período analizado (Base: Casas activas) ---
    con_reporte = int(kpis.get('casas_con_reporte', 0) or 0)
    cumplimiento = round((con_reporte / casas_activas * 100) if casas_activas > 0 else 0)
    casas_pendientes = max(casas_activas - con_reporte, 0)
    total_sin_reporte_7d = casas_pendientes

    cur.execute("""
        SELECT c.id, c.codigo
        FROM cdp c
        WHERE c.red_id = %s AND c.is_active = 1
          AND NOT EXISTS (
              SELECT 1 FROM reporte r
              WHERE r.cdp_id = c.id AND r.fecha BETWEEN %s AND %s
          )
        ORDER BY c.codigo
    """, (red_id, fecha_desde, fecha_hasta))
    faltantes_red = cur.fetchall() or []
    casas_sin_reporte_ids = [f['id'] for f in faltantes_red]
    casas_sin_reporte_codigos = [f['codigo'] for f in faltantes_red]

    # --- Directorio de líderes de las Casas de Paz de esta red (solo Líderes titulares) ---
    cur.execute("""
        SELECT
            l.id,
            CONCAT(l.nombre, ' ', l.apellido) AS nombre,
            l.rol,
            COALESCE(l.telefono, c.telefono, '') AS telefono,
            c.codigo AS cdp_codigo,
            c.anfitrion AS cdp_anfitrion
        FROM lider l
        JOIN cdp c ON l.cdp_id = c.id
        WHERE c.red_id = %s AND l.is_active = 1 AND l.rol = 'Lider'
        ORDER BY c.codigo, l.nombre
    """, (red_id,))
    lideres_red = cur.fetchall() or []

    # --- Tendencia de asistencia en la red adaptada al período ---
    if periodo == 'anio':
        # Agrupación mensual en el año para la red (rango continuo entre primer y último mes con reportes)
        cur.execute("""
            SELECT
                MONTH(rep.fecha) AS num_mes,
                COALESCE(SUM(rep.nro_regulares + rep.nro_niños + rep.nro_visitas + rep.nro_comprometidos), 0) AS asistencia
            FROM reporte rep
            JOIN cdp c ON rep.cdp_id = c.id
            WHERE c.red_id = %s AND c.is_active = 1 AND rep.fecha BETWEEN %s AND %s
            GROUP BY num_mes
            HAVING asistencia > 0
            ORDER BY num_mes ASC
        """, (red_id, fecha_desde, fecha_hasta))
        rows = cur.fetchall() or []
        asist_map = {int(r['num_mes']): int(r['asistencia'] or 0) for r in rows}
        meses_con_asistencia = [int(r['num_mes']) for r in rows if (r.get('asistencia') or 0) > 0]

        meses_nombres = ['', 'Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']
        meses_completos = ['', 'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']

        if meses_con_asistencia:
            min_mes = min(meses_con_asistencia)
            max_mes = max(meses_con_asistencia)
            tendencia_red = [
                {
                    'semana': meses_nombres[m],
                    'num_mes': m,
                    'asistencia': asist_map.get(m, 0),
                    'porcentaje': 0,
                    'fecha_completa': f"{meses_completos[m]} {fecha_desde.year}",
                }
                for m in range(min_mes, max_mes + 1)
            ]
        else:
            m_curr = fecha_desde.month if fecha_desde else hoy.month
            tendencia_red = [
                {
                    'semana': meses_nombres[m_curr],
                    'num_mes': m_curr,
                    'asistencia': 0,
                    'porcentaje': 0,
                    'fecha_completa': f"{meses_completos[m_curr]} {fecha_desde.year if fecha_desde else hoy.year}",
                }
            ]
        max_asistencia = max((item['asistencia'] for item in tendencia_red), default=0)
        for item in tendencia_red:
            item['porcentaje'] = round(item['asistencia'] / max_asistencia * 100) if max_asistencia > 0 else 0
    elif periodo == 'mes':
        # Agrupación semanal en el mes calendario analizado (Semanas 1 a 4/5)
        cur.execute("""
            SELECT
                CASE
                    WHEN DAYOFMONTH(rep.fecha) BETWEEN 1 AND 7 THEN 1
                    WHEN DAYOFMONTH(rep.fecha) BETWEEN 8 AND 14 THEN 2
                    WHEN DAYOFMONTH(rep.fecha) BETWEEN 15 AND 21 THEN 3
                    WHEN DAYOFMONTH(rep.fecha) BETWEEN 22 AND 28 THEN 4
                    ELSE 5
                END AS num_semana,
                COALESCE(SUM(rep.nro_regulares + rep.nro_niños + rep.nro_visitas + rep.nro_comprometidos), 0) AS asistencia
            FROM reporte rep
            JOIN cdp c ON rep.cdp_id = c.id
            WHERE c.red_id = %s AND c.is_active = 1 AND rep.fecha BETWEEN %s AND %s
            GROUP BY num_semana
            ORDER BY num_semana ASC
        """, (red_id, fecha_desde, fecha_hasta))
        semanas_map = {row['num_semana']: int(row['asistencia'] or 0) for row in (cur.fetchall() or [])}
        num_dias_mes = fecha_hasta.day
        total_semanas_mes = 5 if num_dias_mes > 28 else 4
        tendencia_red = []
        for w in range(1, total_semanas_mes + 1):
            dia_ini = 1 + (w - 1) * 7
            dia_fin = min(w * 7, num_dias_mes)
            d_ini = date(fecha_desde.year, fecha_desde.month, dia_ini)
            d_fin = date(fecha_desde.year, fecha_desde.month, dia_fin)
            tendencia_red.append({
                'semana': f"Sem {w}",
                'rango_fecha': f"{d_ini.strftime('%d')}-{formatear_fecha_corta(d_fin)}",
                'asistencia': semanas_map.get(w, 0),
                'porcentaje': 0,
                'fecha_completa': f"Semana {w} ({formatear_fecha_corta(d_ini)} - {formatear_fecha_corta(d_fin)})",
            })
        max_asistencia = max((item['asistencia'] for item in tendencia_red), default=0)
        for item in tendencia_red:
            item['porcentaje'] = round(item['asistencia'] / max_asistencia * 100) if max_asistencia > 0 else 0
    else:
        # Período semanal: Desglose individual de asistencia por cada Casa de Paz en esta semana
        cur.execute("""
            SELECT
                c.id,
                c.codigo,
                c.anfitrion,
                COALESCE(SUM(rep.nro_regulares + rep.nro_niños + rep.nro_visitas + rep.nro_comprometidos), 0) AS asistencia
            FROM cdp c
            LEFT JOIN reporte rep ON rep.cdp_id = c.id AND rep.fecha BETWEEN %s AND %s
            WHERE c.red_id = %s AND c.is_active = 1
            GROUP BY c.id, c.codigo, c.anfitrion
            ORDER BY c.codigo ASC
        """, (fecha_desde, fecha_hasta, red_id))
        rows_tendencia = cur.fetchall() or []
        max_asistencia = max((int(r['asistencia'] or 0) for r in rows_tendencia), default=0)
        tendencia_red = [
            {
                'semana': r['codigo'],
                'asistencia': int(r['asistencia'] or 0),
                'porcentaje': round(int(r['asistencia'] or 0) / max_asistencia * 100) if max_asistencia > 0 else 0,
                'fecha_completa': f"{r['codigo']} - {r['anfitrion'] or 'Casa de Paz'}",
            }
            for r in rows_tendencia
        ]
    promedio_tendencia = round(sum(item['asistencia'] for item in tendencia_red) / len(tendencia_red)) if tendencia_red else 0

    # --- Actividad reciente de la red (últimos 5 reportes) ---
    cur.execute("""
        SELECT
            rep.id,
            rep.fecha,
            rep.tema,
            (rep.nro_regulares + rep.nro_niños + rep.nro_visitas + rep.nro_comprometidos) AS asistencia,
            c.codigo AS cdp_codigo,
            c.anfitrion AS cdp_nombre,
            COALESCE(
                (SELECT CONCAT(l.nombre, ' ', l.apellido) FROM lider l WHERE l.cdp_id = c.id AND l.rol = 'Lider' LIMIT 1),
                (SELECT CONCAT(l.nombre, ' ', l.apellido) FROM lider l WHERE l.cdp_id = c.id LIMIT 1),
                'Líder'
            ) AS lider_nombre
        FROM reporte rep
        JOIN cdp c ON rep.cdp_id = c.id
        WHERE c.red_id = %s AND c.is_active = 1
        ORDER BY rep.fecha DESC, rep.id DESC
        LIMIT 25
    """, (red_id,))
    actividad_rows = cur.fetchall() or []
    actividad_reciente = []
    vistos = set()
    avatar_classes = ['bg-primary-light text-primary', 'bg-secondary-light text-secondary']
    for act in actividad_rows:
        clave = (act.get('cdp_codigo'), str(act.get('fecha')))
        if clave in vistos:
            continue
        vistos.add(clave)
        lider_nom = act.get('lider_nombre') or 'Líder'
        partes_nom = lider_nom.split()
        ini = (partes_nom[0][0] + (partes_nom[-1][0] if len(partes_nom) > 1 else '')).upper() if partes_nom else 'LD'
        f_val = act.get('fecha')
        f_fmt = formatear_fecha_corta(f_val)
        if f_val and hasattr(f_val, 'year'):
            f_fmt = f"{f_fmt} {f_val.year}"
        elif f_val and isinstance(f_val, str) and len(f_val) >= 4:
            f_fmt = f"{f_fmt} {f_val[:4]}"
        
        actividad_reciente.append({
            'lider': lider_nom,
            'iniciales': ini,
            'avatar_class': avatar_classes[len(actividad_reciente) % len(avatar_classes)],
            'cdp_nombre': act.get('cdp_nombre') or f"Casa {act.get('cdp_codigo')}",
            'cdp_codigo': act.get('cdp_codigo') or '',
            'fecha_formateada': f_fmt,
            'asistencia': int(act.get('asistencia') or 0),
            'tema': act.get('tema') or '',
        })
        if len(actividad_reciente) >= 10:
            break

    cur.close()

    return {
        'nombre_red': nombre_red,
        'red_id': red_id,
        'supervisor': supervisor,
        'casas_activas': casas_activas,
        'asistencia_total': asistencia_total,
        'total_asistencia': asistencia_total,
        'promedio_casa': promedio_casa,
        'ninos': int(kpis.get('ninos', 0) or 0),
        'conversiones': int(kpis.get('conversiones', 0) or 0),
        'ofrendas_usd': float(kpis.get('ofrendas_usd', 0.0)) if kpis else 0.0,
        'ofrendas_bs': float(kpis.get('ofrendas_bs', 0.0)) if kpis else 0.0,
        'cumplimiento': cumplimiento,
        'casas_con_reporte': con_reporte,
        'casas_pendientes': casas_pendientes,
        'total_sin_reporte_7d': total_sin_reporte_7d,
        'casas_sin_reporte_ids': casas_sin_reporte_ids,
        'casas_sin_reporte_codigos': casas_sin_reporte_codigos,
        'casas_sin_reporte_7d': casas_sin_reporte_codigos,
        'distribucion': distribucion,
        'casas': casas,
        'alertas_zonal': alertas_zonal,
        'top_crecimiento': top_growth,
        'lideres_red': lideres_red,
        'tendencia': tendencia_red,
        'tendencia_semanas': tendencia_red,
        'promedio_tendencia': promedio_tendencia,
        'actividad_reciente': actividad_reciente,
        'periodo': periodo,
        **periodo_meta,
    }


# ---------------------------------------------------------------------------
# Vista Casa de Paz
# ---------------------------------------------------------------------------
def get_metricas_cdp(conn, cdp_id, periodo='semana'):
    """Query real de métricas para una Casa de Paz específica."""
    cur = conn.cursor()

    # --- Datos del CDP ---
    cur.execute("SELECT * FROM cdp WHERE id = %s", (cdp_id,))
    cdp = cur.fetchone()
    if not cdp:
        cur.close()
        return None

    # --- Líder y sublíder ---
    cur.execute(
        "SELECT nombre, apellido, rol, telefono FROM lider WHERE cdp_id = %s ORDER BY FIELD(rol, 'Lider', 'Sublider'), id",
        (cdp_id,),
    )
    lideres = cur.fetchall() or []
    lider = ''
    sublider = ''
    telefono_lider = ''
    for l in lideres:
        if l['rol'] == 'Lider':
            lider = f"{l['nombre']} {l['apellido']}".strip()
            if l.get('telefono'):
                telefono_lider = l['telefono']
        elif l['rol'] == 'Sublider':
            sublider = f"{l['nombre']} {l['apellido']}".strip()
            if not telefono_lider and l.get('telefono'):
                telefono_lider = l['telefono']

    if not lider and lideres:
        lider = f"{lideres[0]['nombre']} {lideres[0]['apellido']}".strip()
        if lideres[0].get('telefono'):
            telefono_lider = lideres[0]['telefono']

    if not lider and cdp.get('usuario_id'):
        cur.execute("SELECT nombre, apellido FROM usuario WHERE id = %s", (cdp['usuario_id'],))
        u = cur.fetchone()
        if u:
            lider = f"{u['nombre']} {u['apellido']}".strip()

    telefono_contacto = cdp.get('telefono') or telefono_lider or ''

    # --- Último reporte ---
    cur.execute("""
        SELECT r.*, CONCAT(l.nombre, ' ', l.apellido) AS enviado_por_nombre
        FROM reporte r
        LEFT JOIN lider l ON r.enviado_por_lider_id = l.id
        WHERE r.cdp_id = %s
        ORDER BY r.fecha DESC
        LIMIT 1
    """, (cdp_id,))
    ultimo = cur.fetchone()

    hoy = date.today()
    hace_7_dias = hoy - timedelta(days=7)

    dias_desde_reporte = None
    reporte_al_dia = False
    if ultimo and ultimo.get('fecha'):
        u_fecha = ultimo['fecha']
        if isinstance(u_fecha, datetime):
            u_fecha = u_fecha.date()
        elif isinstance(u_fecha, str):
            try:
                u_fecha = datetime.strptime(u_fecha[:10], '%Y-%m-%d').date()
            except Exception:
                u_fecha = None

        if u_fecha:
            dias_desde_reporte = max(0, (hoy - u_fecha).days)
            reporte_al_dia = (dias_desde_reporte <= 7)

    asistencia_ultimo = _asistencia_fila(ultimo) if ultimo else 0
    estado_reporte = 'enviado' if reporte_al_dia else 'pendiente'
    ultimo_reporte_por = (ultimo.get('enviado_por_nombre') if ultimo else None) or lider or 'Líder encargado'
    ultimo_reporte_fecha = ultimo['fecha'].strftime('%d %b %Y') if ultimo and ultimo['fecha'] else ''
    visitas = ultimo['nro_visitas'] if ultimo else 0
    conversiones = ultimo['confesiones'] if ultimo else 0

    distribucion = {
        'regulares': ultimo['nro_regulares'] if ultimo else 0,
        'ninos': ultimo['nro_niños'] if ultimo else 0,
        'visitas': ultimo['nro_visitas'] if ultimo else 0,
        'comprometidos': ultimo['nro_comprometidos'] if ultimo else 0,
    }

    # --- Promedio histórico ---
    cur.execute(
        "SELECT AVG(nro_regulares + nro_niños + nro_visitas + nro_comprometidos) AS promedio FROM reporte WHERE cdp_id = %s",
        (cdp_id,),
    )
    promedio_row = cur.fetchone()
    promedio_historico = round(promedio_row['promedio']) if promedio_row and promedio_row['promedio'] else 0

    # --- Historial últimos 8 reportes ---
    cur.execute("""
        SELECT
            fecha,
            (nro_regulares + nro_niños + nro_visitas + nro_comprometidos) AS asistencia,
            nro_niños AS ninos,
            nro_visitas AS visitas,
            COALESCE(ofrendas_usd, 0) AS ofrendas_usd,
            COALESCE(ofrendas_bs, 0) AS ofrendas_bs,
            observaciones
        FROM reporte
        WHERE cdp_id = %s
        ORDER BY fecha DESC
        LIMIT 8
    """, (cdp_id,))
    historial_raw = cur.fetchall() or []
    historial = [
        {
            'fecha': h['fecha'].strftime('%Y-%m-%d') if h['fecha'] else '',
            'asistencia': int(h['asistencia']),
            'ninos': int(h['ninos']),
            'visitas': int(h['visitas']),
            'ofrendas_usd': float(h.get('ofrendas_usd') or 0.0),
            'ofrendas_bs': float(h.get('ofrendas_bs') or 0.0),
            'observaciones': h['observaciones'] or '',
        }
        for h in historial_raw
    ]

    # --- Mini histórico (últimos 4 para barras) ---
    cur.execute("""
        SELECT
            fecha,
            (nro_regulares + nro_niños + nro_visitas + nro_comprometidos) AS asistencia
        FROM reporte
        WHERE cdp_id = %s
        ORDER BY fecha DESC
        LIMIT 4
    """, (cdp_id,))
    mini_raw = list(cur.fetchall() or [])
    mini_raw.reverse()
    max_mini = max((int(m['asistencia']) for m in mini_raw), default=1) or 1
    mini_historico = [
        {
            'fecha': m['fecha'].strftime('%d %b') if m['fecha'] else '',
            'asistencia': int(m['asistencia']),
            'altura': round(int(m['asistencia']) / max_mini * 100),
        }
        for m in mini_raw
    ]

    ultimo_tema = (ultimo.get('tema') if ultimo else None) or 'Sin tema registrado'
    hr_inicio = formatear_hora(ultimo.get('hr_inicio')) if ultimo else ''
    hr_fin = formatear_hora(ultimo.get('hr_fin')) if ultimo else ''
    cesta_amor = bool(ultimo.get('cesta_amor')) if ultimo else False
    potencial = len(lideres) > 1

    cur.close()

    ofrendas_usd = float(ultimo.get('ofrendas_usd') or 0.0) if ultimo else 0.0
    ofrendas_bs = float(ultimo.get('ofrendas_bs') or 0.0) if ultimo else 0.0

    return {
        'nombre_cdp': f"{cdp['codigo']} - {cdp['anfitrion']}" if cdp.get('anfitrion') else cdp['codigo'],
        'codigo': cdp['codigo'],
        'lider': lider,
        'sublider': sublider,
        'anfitrion': cdp['anfitrion'] or '',
        'telefono_contacto': telefono_contacto,
        'direccion': cdp['direccion'] or '',
        'asistencia_ultimo': asistencia_ultimo,
        'total_asistencia': asistencia_ultimo,
        'promedio_historico': promedio_historico,
        'visitas': visitas,
        'conversiones': conversiones,
        'ofrendas_usd': ofrendas_usd,
        'ofrendas_bs': ofrendas_bs,
        'estado_reporte': estado_reporte,
        'reporte_al_dia': reporte_al_dia,
        'dias_desde_reporte': dias_desde_reporte,
        'ultimo_reporte_reciente': reporte_al_dia,
        'ultimo_reporte_por': ultimo_reporte_por,
        'ultimo_reporte_fecha': ultimo_reporte_fecha,
        'ultimo_tema': ultimo_tema,
        'hr_inicio': hr_inicio,
        'hr_fin': hr_fin,
        'cesta_amor': cesta_amor,
        'potencial_multiplicacion': potencial,
        'distribucion': distribucion,
        'historial': historial,
        'mini_historico': mini_historico,
    }


def get_reportes(conn, search='', red_id='', cdp_id='', fecha_desde='', fecha_hasta='', supervisor_red_id=None, page=1, per_page=10):
    """Obtiene reportes paginados con filtros de búsqueda, red, casa y rango de fechas."""
    offset = (page - 1) * per_page if per_page is not None else 0
    filters = []
    params = []

    if search:
        filters.append("(CONCAT(COALESCE(l.nombre, ''), ' ', COALESCE(l.apellido, '')) LIKE %s OR c.codigo LIKE %s OR c.anfitrion LIKE %s OR rep.tema LIKE %s)")
        search_value = f"%{search}%"
        params.extend([search_value, search_value, search_value, search_value])
    if red_id:
        filters.append("c.red_id = %s")
        params.append(red_id)
    if cdp_id:
        filters.append("rep.cdp_id = %s")
        params.append(cdp_id)
    if fecha_desde:
        filters.append("rep.fecha >= %s")
        params.append(fecha_desde)
    if fecha_hasta:
        filters.append("rep.fecha <= %s")
        params.append(fecha_hasta)
    if supervisor_red_id is not None:
        filters.append("c.red_id = %s")
        params.append(supervisor_red_id)

    where_clause = f"WHERE {' AND '.join(filters)}" if filters else ''
    cur = conn.cursor()
    cur.execute(f"""
        SELECT COUNT(*) AS total
        FROM reporte rep
        LEFT JOIN cdp c ON c.id = rep.cdp_id
        LEFT JOIN red r ON r.id = c.red_id
        LEFT JOIN lider l ON l.id = rep.enviado_por_lider_id
        {where_clause}
    """, params)
    total = int(cur.fetchone()['total'])

    pagination_clause = "LIMIT %s OFFSET %s" if per_page is not None else ""
    pagination_params = [per_page, offset] if per_page is not None else []
    cur.execute(f"""
        SELECT
            rep.id,
            rep.fecha,
            rep.hr_inicio,
            rep.hr_fin,
            rep.nro_regulares,
            rep.nro_niños,
            rep.nro_visitas,
            rep.nro_comprometidos,
            (rep.nro_regulares + rep.nro_niños + rep.nro_visitas + rep.nro_comprometidos) AS asistencia,
            rep.reconciliaciones,
            rep.confesiones,
            rep.cesta_amor,
            rep.tema,
            rep.observaciones,
            COALESCE(rep.ofrendas_usd, 0) AS ofrendas_usd,
            COALESCE(rep.ofrendas_bs, 0) AS ofrendas_bs,
            rep.cdp_id,
            c.codigo AS cdp_codigo,
            c.anfitrion AS cdp_anfitrion,
            r.id AS red_id,
            r.nombre AS red_nombre,
            rep.enviado_por_lider_id,
            CONCAT(COALESCE(l.nombre, ''), ' ', COALESCE(l.apellido, '')) AS lider_nombre,
            l.nombre AS lider_nombre_solo,
            l.apellido AS lider_apellido
        FROM reporte rep
        LEFT JOIN cdp c ON c.id = rep.cdp_id
        LEFT JOIN red r ON r.id = c.red_id
        LEFT JOIN lider l ON l.id = rep.enviado_por_lider_id
        {where_clause}
        ORDER BY rep.fecha DESC, rep.id DESC
        {pagination_clause}
    """, [*params, *pagination_params])
    reportes_raw = cur.fetchall() or []

    meses_abr = {1: 'Ene', 2: 'Feb', 3: 'Mar', 4: 'Abr', 5: 'May', 6: 'Jun', 7: 'Jul', 8: 'Ago', 9: 'Sep', 10: 'Oct', 11: 'Nov', 12: 'Dic'}
    reportes = []
    for r in reportes_raw:
        fecha_obj = r['fecha']
        if hasattr(fecha_obj, 'strftime'):
            fecha_iso = fecha_obj.strftime('%Y-%m-%d')
            fecha_formateada = f"{fecha_obj.day} {meses_abr.get(fecha_obj.month, '')} {fecha_obj.year}"
        else:
            fecha_iso = str(fecha_obj or '')
            fecha_formateada = fecha_iso

        nombre_lider = (r['lider_nombre'] or '').strip() or 'Sin Asignar'
        partes = nombre_lider.split()
        if len(partes) >= 2:
            iniciales = (partes[0][0] + partes[1][0]).upper()
        elif len(partes) == 1 and partes[0]:
            iniciales = partes[0][:2].upper()
        else:
            iniciales = 'VN'

        hr_ini = formatear_hora(r.get('hr_inicio'))
        hr_fin = formatear_hora(r.get('hr_fin'))

        cdp_nombre = r['cdp_codigo'] or r['cdp_anfitrion'] or f"CDP #{r['cdp_id']}"
        if r['cdp_anfitrion'] and r['cdp_codigo']:
            cdp_nombre = f"{r['cdp_codigo']} - {r['cdp_anfitrion']}"

        cesta_desc = 'Sí' if r['cesta_amor'] else 'No'

        reportes.append({
            'id': r['id'],
            'fecha': fecha_iso,
            'fecha_formateada': fecha_formateada,
            'lider_nombre': nombre_lider,
            'iniciales': iniciales,
            'avatar_class': 'bg-primary-light text-primary',
            'cdp_id': r['cdp_id'],
            'cdp_nombre': cdp_nombre,
            'red_id': r['red_id'],
            'red_nombre': r['red_nombre'] or '',
            'hr_inicio': hr_ini,
            'hr_fin': hr_fin,
            'nro_regulares': int(r['nro_regulares'] or 0),
            'nro_niños': int(r['nro_niños'] or 0),
            'nro_visitas': int(r['nro_visitas'] or 0),
            'nro_comprometidos': int(r['nro_comprometidos'] or 0),
            'asistencia': int(r['asistencia'] or 0),
            'reconciliaciones': int(r['reconciliaciones'] or 0),
            'confesiones': int(r['confesiones'] or 0),
            'ofrendas_usd': float(r.get('ofrendas_usd') or 0.0),
            'ofrendas_bs': float(r.get('ofrendas_bs') or 0.0),
            'cesta_amor': r['cesta_amor'],
            'cesta_amor_desc': cesta_desc,
            'tema': r['tema'] or '',
            'observaciones': r['observaciones'] or '',
        })

    cur.execute("SELECT id, nombre FROM red ORDER BY nombre")
    redes = cur.fetchall() or []
    cur.execute("SELECT id, codigo, anfitrion, red_id FROM cdp ORDER BY codigo")
    casas_raw = cur.fetchall() or []
    casas = []
    for c in casas_raw:
        casas.append({
            'id': c['id'],
            'nombre': f"{c['codigo']} - {c['anfitrion']}" if c['anfitrion'] else c['codigo'],
            'codigo': c['codigo'],
            'red_id': c['red_id'],
        })
    cur.close()
    return reportes, total, redes, casas

# ---------------------------------------------------------------------------
# FUNCIONALIDAD PARA GENERAR REPORTES
# ---------------------------------------------------------------------------

def obtener_cdp_por_usuario(cursor, usuario_id):
    """Obtiene la Casa de Paz asignada a un usuario específico."""
    query = "SELECT id, codigo, anfitrion, telefono, direccion, red_id FROM cdp WHERE usuario_id = %s"
    cursor.execute(query, (usuario_id,))
    return cursor.fetchone()


def obtener_lideres_por_cdp(cursor, cdp_id):
    """Obtiene todos los líderes asociados a una Casa de Paz."""
    query = "SELECT id, nombre, apellido, rol, telefono FROM lider WHERE cdp_id = %s ORDER BY FIELD(rol, 'Lider', 'Sublider'), nombre ASC"
    cursor.execute(query, (cdp_id,))
    return cursor.fetchall() or []


def insertar_reporte(cursor, datos_reporte):
    """
    Inserta un nuevo registro en la tabla 'reporte'.
    Alineado con los nombres de campos enviados por generar_reporte.html.
    """
    _ensure_currency_columns(cursor)
    ofrendas_usd = float(datos_reporte.get('ofrendas_usd', 0.0) or 0.0)
    ofrendas_bs = float(datos_reporte.get('ofrendas_bs', 0.0) or 0.0)
    query = """
        INSERT INTO reporte (
            id, cdp_id, enviado_por_lider_id, fecha, hr_inicio, hr_fin,
            tema, nro_niños, nro_regulares, nro_visitas, nro_comprometidos,
            reconciliaciones, confesiones, ofrendas_usd, ofrendas_bs, cesta_amor, observaciones
        ) VALUES (
            UUID(), %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
        )
    """
    params = (
        datos_reporte['cdp_id'],
        datos_reporte.get('lider_id') or None,
        datos_reporte['fecha'],
        datos_reporte['hr_inicio'],
        datos_reporte['hr_fin'],
        datos_reporte['tema'],
        datos_reporte.get('nro_ninos', 0),
        datos_reporte.get('nro_regulares', 0),
        datos_reporte.get('nro_visitas', 0),
        datos_reporte.get('nro_comprometidos', 0),
        datos_reporte.get('reconciliaciones', 0),
        datos_reporte.get('confesiones', 0),
        ofrendas_usd,
        ofrendas_bs,
        1 if datos_reporte.get('cesta_amor') else 0,
        datos_reporte.get('observaciones', '')
    )
    cursor.execute(query, params)



def obtener_reportes_por_cdp(cursor, cdp_id):
    """
    Obtiene todos los reportes registrados para una Casa de Paz específica,
    ordenados de forma descendente por fecha.
    """
    query = """
        SELECT
            r.id,
            r.fecha,
            r.hr_inicio,
            r.hr_fin,
            r.tema,
            r.nro_regulares,
            r.nro_niños,
            r.nro_visitas,
            r.nro_comprometidos,
            (r.nro_regulares + r.nro_niños + r.nro_visitas + r.nro_comprometidos) AS asistencia,
            r.reconciliaciones,
            r.confesiones,
            COALESCE(r.ofrendas_usd, 0) AS ofrendas_usd,
            COALESCE(r.ofrendas_bs, 0) AS ofrendas_bs,
            r.cesta_amor,
            r.observaciones,
            r.cdp_id,
            r.enviado_por_lider_id,
            CONCAT(COALESCE(l.nombre, ''), ' ', COALESCE(l.apellido, '')) AS lider_nombre,
            l.rol AS lider_rol
        FROM reporte r
        LEFT JOIN lider l ON r.enviado_por_lider_id = l.id
        WHERE r.cdp_id = %s
        ORDER BY r.fecha DESC, r.id DESC
    """
    cursor.execute(query, (cdp_id,))
    reportes_raw = cursor.fetchall() or []

    meses_abr = {1: 'Ene', 2: 'Feb', 3: 'Mar', 4: 'Abr', 5: 'May', 6: 'Jun', 7: 'Jul', 8: 'Ago', 9: 'Sep', 10: 'Oct', 11: 'Nov', 12: 'Dic'}
    reportes = []
    for r in reportes_raw:
        fecha_obj = r['fecha']
        if hasattr(fecha_obj, 'strftime'):
            fecha_iso = fecha_obj.strftime('%Y-%m-%d')
            fecha_formateada = f"{fecha_obj.day} {meses_abr.get(fecha_obj.month, '')} {fecha_obj.year}"
        else:
            fecha_iso = str(fecha_obj or '')
            fecha_formateada = fecha_iso

        nombre_lider = (r['lider_nombre'] or '').strip() or 'Líder Encargado'
        partes = nombre_lider.split()
        if len(partes) >= 2:
            iniciales = (partes[0][0] + partes[1][0]).upper()
        elif len(partes) == 1 and partes[0]:
            iniciales = partes[0][:2].upper()
        else:
            iniciales = 'CDP'

        hr_ini = formatear_hora(r.get('hr_inicio'))
        hr_fin = formatear_hora(r.get('hr_fin'))

        ofrendas_usd = float(r.get('ofrendas_usd') or 0.0)
        ofrendas_bs = float(r.get('ofrendas_bs') or 0.0)

        reportes.append({
            'id': str(r['id']),
            'fecha': fecha_iso,
            'fecha_formateada': fecha_formateada,
            'hr_inicio': hr_ini,
            'hr_fin': hr_fin,
            'tema': r['tema'] or 'Sin tema registrado',
            'nro_regulares': int(r['nro_regulares'] or 0),
            'nro_niños': int(r['nro_niños'] or 0),
            'nro_visitas': int(r['nro_visitas'] or 0),
            'nro_comprometidos': int(r['nro_comprometidos'] or 0),
            'asistencia': int(r['asistencia'] or 0),
            'reconciliaciones': int(r['reconciliaciones'] or 0),
            'confesiones': int(r['confesiones'] or 0),
            'ofrendas_usd': ofrendas_usd,
            'ofrendas_bs': ofrendas_bs,
            'cesta_amor': 1 if r['cesta_amor'] else 0,
            'cesta_amor_desc': 'Sí' if r['cesta_amor'] else 'No',
            'observaciones': r['observaciones'] or '',
            'cdp_id': r['cdp_id'],
            'enviado_por_lider_id': r['enviado_por_lider_id'],
            'lider_nombre': nombre_lider,
            'iniciales': iniciales,
        })
    return reportes


def obtener_metricas_lider_cdp(cursor, cdp_id):
    """
    Obtiene las estadísticas consolidadas para el dashboard de una Casa de Paz.
    """
    try:
        query = """
            SELECT
                COUNT(*) AS total_reportes,
                COALESCE(AVG(nro_regulares + nro_niños + nro_visitas + nro_comprometidos), 0) AS asistencia_promedio,
                COALESCE(SUM(ofrendas_usd), 0) AS ofrendas_usd_totales,
                COALESCE(SUM(ofrendas_bs), 0) AS ofrendas_bs_totales,
                COALESCE(SUM(nro_visitas), 0) AS visitas_totales,
                COALESCE(SUM(confesiones), 0) AS conversiones_totales,
                COALESCE(SUM(reconciliaciones), 0) AS reconciliaciones_totales,
                MAX(fecha) AS ultimo_reporte_fecha
            FROM reporte
            WHERE cdp_id = %s
        """
        cursor.execute(query, (cdp_id,))
        row = cursor.fetchone() or {}
    except Exception:
        row = {}

    total_reportes = int(row.get('total_reportes', 0) or 0)
    asistencia_promedio = round(float(row.get('asistencia_promedio', 0) or 0))
    ofrendas_usd_totales = float(row.get('ofrendas_usd_totales', 0.0) or 0.0)
    ofrendas_bs_totales = float(row.get('ofrendas_bs_totales', 0.0) or 0.0)
    visitas_totales = int(row.get('visitas_totales', 0) or 0)
    conversiones_totales = int(row.get('conversiones_totales', 0) or 0)
    reconciliaciones_totales = int(row.get('reconciliaciones_totales', 0) or 0)

    # Verificar si ya se envió el reporte de la semana actual (desde lunes)
    hoy = date.today()
    inicio_semana = hoy - timedelta(days=hoy.weekday())
    cursor.execute(
        "SELECT COUNT(*) AS count_semana FROM reporte WHERE cdp_id = %s AND fecha >= %s",
        (cdp_id, inicio_semana)
    )
    res_semana = cursor.fetchone() or {}
    reporte_esta_semana = int(res_semana.get('count_semana', 0) or 0) > 0

    # Días hasta el próximo domingo de cierre
    dias_hasta_domingo = (6 - hoy.weekday()) % 7
    if dias_hasta_domingo == 0:
        dias_cierre_texto = "Cierra hoy a las 6:00 PM"
    elif dias_hasta_domingo == 1:
        dias_cierre_texto = "Próximo cierre: Mañana"
    else:
        dias_cierre_texto = f"Próximo cierre: {dias_hasta_domingo} días"

    return {
        'total_reportes': total_reportes,
        'asistencia_promedio': asistencia_promedio,
        'ofrendas_usd_totales': ofrendas_usd_totales,
        'ofrendas_bs_totales': ofrendas_bs_totales,
        'visitas_totales': visitas_totales,
        'conversiones_totales': conversiones_totales,
        'reconciliaciones_totales': reconciliaciones_totales,
        'reporte_esta_semana': reporte_esta_semana,
        'dias_cierre_texto': dias_cierre_texto,
    }


def actualizar_reporte_cdp(cursor, reporte_id, cdp_id, datos_reporte):
    """
    Actualiza un registro de reporte existente perteneciente a la cdp_id dada.
    """
    _ensure_currency_columns(cursor)
    ofrendas_usd = float(datos_reporte.get('ofrendas_usd', 0.0) or 0.0)
    ofrendas_bs = float(datos_reporte.get('ofrendas_bs', 0.0) or 0.0)
    query = """
        UPDATE reporte SET
            enviado_por_lider_id = %s,
            fecha = %s,
            hr_inicio = %s,
            hr_fin = %s,
            tema = %s,
            nro_niños = %s,
            nro_regulares = %s,
            nro_visitas = %s,
            nro_comprometidos = %s,
            reconciliaciones = %s,
            confesiones = %s,
            ofrendas_usd = %s,
            ofrendas_bs = %s,
            cesta_amor = %s,
            observaciones = %s
        WHERE id = %s AND cdp_id = %s
    """
    params = (
        datos_reporte.get('lider_id') or None,
        datos_reporte['fecha'],
        datos_reporte['hr_inicio'],
        datos_reporte['hr_fin'],
        datos_reporte['tema'],
        datos_reporte.get('nro_ninos', 0),
        datos_reporte.get('nro_regulares', 0),
        datos_reporte.get('nro_visitas', 0),
        datos_reporte.get('nro_comprometidos', 0),
        datos_reporte.get('reconciliaciones', 0),
        datos_reporte.get('confesiones', 0),
        ofrendas_usd,
        ofrendas_bs,
        1 if datos_reporte.get('cesta_amor') else 0,
        datos_reporte.get('observaciones', ''),
        str(reporte_id),
        cdp_id
    )
    cursor.execute(query, params)
    return cursor.rowcount > 0


def eliminar_reporte_cdp(cursor, reporte_id, cdp_id):
    """
    Elimina un reporte verificando que pertenezca a la CDP especificada.
    """
    query = "DELETE FROM reporte WHERE id = %s AND cdp_id = %s"
    cursor.execute(query, (str(reporte_id), cdp_id))
    return cursor.rowcount > 0

def obtener_lideres_por_cdp(cursor: Cursor, cdp_id: int):
    """
    Obtiene todos los líderes y sublíderes ACTIVOS asociados a una Casa de Paz específica.
    Utilizada en generar_reporte y en la vista del dashboard.
    """
    query = """
        SELECT id, nombre, apellido, rol, telefono
        FROM lider
        WHERE cdp_id = %s AND is_active = 1
        ORDER BY FIELD(rol, 'Lider', 'Sublider'), nombre ASC
        """
    cursor.execute(query, (cdp_id,))
    return cursor.fetchall() or []

def get_cdps_para_lideres(cursor: Cursor):
    """
    Retorna las Casas de Paz activas junto con el nombre de su red
    para los selectores de asignación en form_lider.html.
    """
    query = """
        SELECT c.id, c.codigo, c.direccion, r.nombre AS red_nombre
        FROM cdp c
        LEFT JOIN red r ON c.red_id = r.id
        WHERE c.is_active = 1
        ORDER BY c.codigo ASC
    """
    cursor.execute(query)
    return cursor.fetchall() or []

def insertar_lider(cursor: Cursor, nombre:str, apellido:str, telefono:str, rol:str, cdp_id:int):
    """
    Inserta un nuevo miembro del equipo de liderazgo en una Casa de Paz.
    """
    query = """
        INSERT INTO lider (nombre, apellido, telefono, rol, is_active, cdp_id)
        VALUES (%s, %s, %s, %s, 1, %s)
    """
    cursor.execute(query, (nombre.strip(), apellido.strip(), telefono.strip(), rol.strip(), cdp_id))
    return cursor.lastrowid

def obtener_lider_por_id(cursor: Cursor, lider_id:int):
    """
    Obtiene la ficha de un líder por su ID, con datos de su Casa y Red asociada.
    """
    query = """
        SELECT l.id, l.nombre, l.apellido, l.telefono, l.rol, l.is_active, l.cdp_id,
        c.codigo AS cdp_codigo, c.direccion AS cdp_direccion,
        r.nombre AS red_nombre
        FROM lider l
        LEFT JOIN cdp c ON l.cdp_id = c.id
        LEFT JOIN red r ON c.red_id = r.id
        WHERE l.id = %s
    """
    cursor.execute(query, (lider_id,))
    return cursor.fetchone()

def actualizar_lider(cursor: Cursor, lider_id:int, nombre:str, apellido:str, telefono:str, rol:str, cdp_id:int, is_active:int = None):
    """
    Actualiza la información personal, rol y Casa de Paz de un líder.
    """
    if is_active is not None:
        query = """
            UPDATE lider SET nombre = %s, apellido = %s, telefono = %s, rol = %s, cdp_id = %s, is_active = %s
            WHERE id = %s
        """
        cursor.execute(query, (nombre.strip(), apellido.strip(), telefono.strip(), rol.strip(), cdp_id, int(is_active), lider_id))
    else:
        query = """
            UPDATE lider SET nombre = %s, apellido = %s, telefono = %s, rol = %s, cdp_id = %s
            WHERE id = %s
        """
        cursor.execute(query, (nombre.strip(), apellido.strip(), telefono.strip(), rol.strip(), cdp_id, lider_id))
    return cursor.rowcount >= 0

def eliminar_pausar_lider(cursor: Cursor, lider_id: int) -> tuple[bool, str, str]:
    """
    Gestiona la baja de un líder con candado de integridad referencial:
    - Si tiene reportes asociados: BLOQUEA la eliminación física para evitar datos huérfanos
      en el historial ministerial, indicando que se debe poner en pausa.
    - Si NO tiene reportes asociados: Realiza eliminación física limpia.
    
    Retorna: (exito: bool, accion: 'bloqueada' | 'eliminado' | 'error', mensaje: str)
    """
    # 1. Verificar si el líder existe
    cursor.execute("SELECT id, nombre, apellido FROM lider WHERE id = %s", (lider_id,))
    lider = cursor.fetchone()
    if not lider:
        return False, 'error', "El líder no existe o ya fue eliminado."

    nombre_completo = f"{lider.get('nombre', '')} {lider.get('apellido', '')}".strip()

    # 2. Verificar si tiene reportes firmados
    cursor.execute("SELECT COUNT(*) AS total FROM reporte WHERE enviado_por_lider_id = %s", (lider_id,))
    total_reportes = cursor.fetchone()['total']

    if total_reportes > 0:
        return False, 'bloqueada', (
            f"No se puede eliminar al líder '{nombre_completo}' porque tiene {total_reportes} reporte(s) "
            f"registrado(s). Para evitar datos huérfanos y preservar el historial ministerial, "
            f"debes ponerlo en pausa en su lugar."
        )

    # 3. Sin historial -> Eliminación física limpia
    cursor.execute("DELETE FROM lider WHERE id = %s", (lider_id,))
    return True, 'eliminado', f"El líder '{nombre_completo}' ha sido eliminado exitosamente del sistema."


def toggle_estado_lider(cursor: Cursor, lider_id: int) -> tuple[bool, str, str]:
    """
    Alterna el estado is_active de un líder.
    Valida que la Casa de Paz asignada esté activa antes de permitir la reactivación.
    
    Retorna: (éxito: bool, acción: 'bloqueada' | 'reactivado' | 'pausado' | 'error', mensaje: str)
    """
    cursor.execute("""
        SELECT l.id, l.nombre, l.apellido, l.is_active, l.cdp_id, 
               c.codigo AS cdp_codigo, c.is_active AS cdp_is_active 
        FROM lider l 
        JOIN cdp c ON l.cdp_id = c.id 
        WHERE l.id = %s
    """, (lider_id,))
    lider = cursor.fetchone()

    if not lider:
        return False, 'error', "El líder no existe o no tiene Casa de Paz asignada."

    nombre_completo = f"{lider.get('nombre', '')} {lider.get('apellido', '')}".strip()
    cdp_codigo = lider.get('cdp_codigo', '')
    is_active = bool(lider.get('is_active', 0))
    cdp_is_active = bool(lider.get('cdp_is_active', 0))

    if not is_active:
        # Intento de reactivación: validar que la CDP asignada esté activa
        if not cdp_is_active:
            return (
                False, 
                'bloqueada', 
                f"No se puede reactivar al líder '{nombre_completo}' porque su Casa de Paz asignada ('{cdp_codigo}') se encuentra en pausa o inactiva. Debe reactivar la Casa primero o reasignar al líder a una Casa activa."
            )
        cursor.execute("UPDATE lider SET is_active = 1 WHERE id = %s", (lider_id,))
        return True, 'reactivado', f"El líder '{nombre_completo}' ha sido reactivado exitosamente."
    else:
        # Poner en pausa
        cursor.execute("UPDATE lider SET is_active = 0 WHERE id = %s", (lider_id,))
        return True, 'pausado', f"El líder '{nombre_completo}' ha sido pausado exitosamente."



def insertar_usuario(cursor, username, password_hash, nombre, apellido, tipo_usuario):
    """
    Inserta un nuevo usuario en la base de datos y retorna su UUID generado.
    """
    nuevo_id = str(uuid.uuid4())
    query = """
        INSERT INTO usuario (id, username, password, nombre, apellido, tipo_usuario)
        VALUES (%s, %s, %s, %s, %s, %s)
    """
    cursor.execute(query, (nuevo_id, username, password_hash, nombre, apellido, tipo_usuario))
    return nuevo_id


def toggle_estado_usuario(cursor: Cursor, usuario_id: str) -> tuple[bool, str, str]:
    """
    Alterna el estado is_active de un usuario entre 1 y 0.
    
    Retorna: (éxito: bool, acción: 'reactivado' | 'desactivado' | 'error', mensaje: str)
    """
    cursor.execute("""
        SELECT id, username, nombre, apellido, is_active 
        FROM usuario 
        WHERE id = %s
    """, (str(usuario_id),))
    usuario = cursor.fetchone()

    if not usuario:
        return False, 'error', "El usuario no existe."

    nombre_display = f"{usuario.get('nombre', '')} {usuario.get('apellido', '')}".strip() or usuario.get('username', '')
    is_active = bool(usuario.get('is_active', 0))

    if not is_active:
        cursor.execute("UPDATE usuario SET is_active = 1 WHERE id = %s", (str(usuario_id),))
        return True, 'reactivado', f"El usuario '{nombre_display}' ha sido reactivado exitosamente."
    else:
        cursor.execute("UPDATE usuario SET is_active = 0 WHERE id = %s", (str(usuario_id),))
        return True, 'desactivado', f"El usuario '{nombre_display}' ha sido desactivado exitosamente."


def get_redes_disponibles(cursor, usuario_id=None):
    """
    Retorna las redes ministeriales que no tienen supervisor asignado,
    o la red actualmente asignada al usuario_id indicado (para edición).
    """
    if usuario_id:
        cursor.execute("""
            SELECT id, nombre
            FROM red
            WHERE supervisor_id IS NULL OR supervisor_id = %s
            ORDER BY nombre ASC
        """, (str(usuario_id),))
    else:
        cursor.execute("""
            SELECT id, nombre
            FROM red
            WHERE supervisor_id IS NULL
            ORDER BY nombre ASC
        """)
    return cursor.fetchall() or []

def get_todas_las_redes(cursor: Cursor):
    """
    Retorna todas las redes activas para asignación en Casas de Paz.
    """
    cursor.execute("""
        SELECT id, nombre
        FROM red
        WHERE is_active = 1
        ORDER BY nombre ASC
    """)
    return cursor.fetchall() or []

def insertar_red(cursor: Cursor, nombre, supervisor_id):
    """ 
    Inserta una nueva red ministerial en la base de datos.
    """
    query = """
        INSERT INTO red (nombre, is_active, supervisor_id) 
        VALUES (%s, 1, %s);
    """
    sup_id = supervisor_id if supervisor_id else None

    cursor.execute(query, (nombre.strip(), sup_id))
    return cursor.lastrowid  # Retorna el ID de la nueva red insertada


def obtener_red_por_id(cursor: Cursor, red_id):
    """
    Obtiene una red ministerial por su ID con el conteo de Casas de Paz vinculadas.
    """
    query = """
        SELECT r.*, 
        (SELECT COUNT(*) FROM cdp WHERE red_id = r.id) AS total_casas
        FROM red r
        WHERE r.id = %s
    """
    cursor.execute(query, (red_id,))
    return cursor.fetchone()

def get_redes_activas_select(cursor: Cursor):
    """
    Retorna todas las redes activas para el selector <select name="red_id"> de las Casas de Paz.
    """
    cursor.execute("SELECT id FROM red WHERE is_active = 1 ORDER BY nombre ASC")
    return cursor.fetchall() or []


def actualizar_red(cursor: Cursor, red_id, nombre, supervisor_id):
    """
    Actualiza los detalles de una red ministerial existente.
    """
    query = """
        UPDATE red SET nombre = %s, supervisor_id = %s
        WHERE id = %s
    """
    sup_id = supervisor_id if supervisor_id else None
    cursor.execute(query, (nombre.strip(), sup_id, red_id))
    return cursor.rowcount >= 0  # Retorna True si se actualizó alguna fila

def toggle_estado_red(cursor: Cursor, red_id):
    """
    Alterna el estado is_active de la red entre 1 y 0.
    Retorna el nuevo estado de la red (True si quedó activa, False si quedó pausada).
    """
    # 1. Invertir el valor de is_active en la BD
    query = """
        UPDATE red 
        SET is_active = CASE WHEN is_active = 1 THEN 0 ELSE 1 END
        WHERE id = %s
    """

    cursor.execute(query, (red_id,))

    # 2. Consultar el nuevo estado para saber qué mensaje mostrar al usuario
    cursor.execute("SELECT is_active FROM red WHERE id = %s", (red_id,))
    fila = cursor.fetchone()
    return bool(fila['is_active']) if fila else None


def eliminar_red(cursor: Cursor, red_id):
    """
    Elimina una red ministerial de la base de datos.
    Retorna True si se eliminó correctamente, False si no existía.
    """
    # verificar si tiene casas de paz asociadas
    cursor.execute("SELECT COUNT(*) AS total_casas FROM cdp WHERE red_id = %s", (red_id,))
    total_casas = cursor.fetchone()['total_casas']
    # en caspo de que tenga casas de paz asociadas
    if total_casas > 0: 
        return False # No se puede eliminar si tiene casas de paz asociadas

    else: 
        # eliminar la red
        cursor.execute("DELETE FROM red WHERE id = %s", (red_id,))
        return cursor.rowcount > 0  # Retorna True si se eliminó alguna fila

def get_cdps_disponibles(cursor, usuario_id=None):
    """
    Retorna las Casas de Paz que no tienen usuario (líder) asignado,
    o la Casa de Paz actualmente asignada al usuario_id indicado (para edición).
    """
    if usuario_id:
        cursor.execute("""
            SELECT c.id, c.codigo, c.direccion, c.red_id, r.nombre AS red_nombre
            FROM cdp c
            LEFT JOIN red r ON c.red_id = r.id
            WHERE c.usuario_id IS NULL OR c.usuario_id = %s
            ORDER BY c.codigo ASC
        """, (str(usuario_id),))
    else:
        cursor.execute("""
            SELECT c.id, c.codigo, c.direccion, c.red_id, r.nombre AS red_nombre
            FROM cdp c
            LEFT JOIN red r ON c.red_id = r.id
            WHERE c.usuario_id IS NULL
            ORDER BY c.codigo ASC
        """)
    return cursor.fetchall() or []


def get_supervisores_disponibles(cursor):
    """
    Retorna los usuarios con rol 'supervisor' que aún no tienen una red asignada.
    """
    cursor.execute("""
        SELECT u.id, u.nombre, u.apellido, u.username
        FROM usuario u
        LEFT JOIN red r ON r.supervisor_id = u.id
        WHERE u.tipo_usuario = 'supervisor' AND r.id IS NULL
        ORDER BY u.nombre, u.apellido
    """)
    return cursor.fetchall() or []


def get_lideres_cdp_disponibles(cursor, cdp_id=None):
    """
    Retorna los usuarios con rol 'lider_cdp' activos que aún no tienen una Casa de Paz asignada,
    o el usuario actualmente asignado a la Casa de Paz cdp_id indicada (para edición).
    """
    if cdp_id:
        try:
            cdp_id_int = int(cdp_id)
        except (ValueError, TypeError):
            cdp_id_int = -1
        cursor.execute("""
            SELECT u.id, u.nombre, u.apellido, u.username
            FROM usuario u
            LEFT JOIN cdp c ON c.usuario_id = u.id
            WHERE u.tipo_usuario = 'lider_cdp' AND u.is_active = 1
              AND (c.id IS NULL OR c.id = %s)
            ORDER BY u.nombre, u.apellido
        """, (cdp_id_int,))
    else:
        cursor.execute("""
            SELECT u.id, u.nombre, u.apellido, u.username
            FROM usuario u
            LEFT JOIN cdp c ON c.usuario_id = u.id
            WHERE u.tipo_usuario = 'lider_cdp' AND u.is_active = 1
              AND c.id IS NULL
            ORDER BY u.nombre, u.apellido
        """)
    return cursor.fetchall() or []


def asignar_supervisor_a_red(cursor, usuario_id, red_id):
    """
    Asigna un usuario supervisor a una red ministerial.
    """
    cursor.execute(
        "UPDATE red SET supervisor_id = %s WHERE id = %s AND (supervisor_id IS NULL OR supervisor_id = %s)",
        (str(usuario_id), int(red_id), str(usuario_id))
    )
    return cursor.rowcount > 0


def asignar_usuario_a_cdp(cursor, usuario_id, cdp_id):
    """
    Asigna un usuario líder a una Casa de Paz.
    """
    cursor.execute(
        "UPDATE cdp SET usuario_id = %s WHERE id = %s AND (usuario_id IS NULL OR usuario_id = %s)",
        (str(usuario_id), int(cdp_id), str(usuario_id))
    )
    return cursor.rowcount > 0

def insertar_cdp(cursor: Cursor, codigo: str, anfitrion: str, direccion: str, telefono: str, red_id: int, usuario_id: str = None):
    """
    Inserta una nueva Casa de Paz vinculada a una red y a su usuario de acceso.
    """
    query = """
        INSERT INTO cdp (codigo, anfitrion, direccion, is_active, telefono, red_id, usuario_id) 
        VALUES (%s, %s, %s, 1, %s, %s, %s)
    """
    cursor.execute(query, (codigo.strip(), anfitrion.strip(), direccion.strip(), telefono.strip(), red_id, usuario_id))
    return cursor.lastrowid

def obtener_cdp_admin(cursor: Cursor, cdp_id: int):
    """
    Obtiene los datos completos de una CDP incluyendo los datos del usuario asignado.
    """
    query = """
        SELECT c.*,
               (SELECT COUNT(*) FROM reporte rep WHERE rep.cdp_id = c.id) AS total_reportes,
               u.username, u.nombre AS usuario_nombre, u.apellido AS usuario_apellido, r.nombre as red_nombre
        FROM cdp c
        LEFT JOIN usuario u ON c.usuario_id = u.id
        LEFT JOIN red r ON c.red_id = r.id
        WHERE c.id = %s
    """

    cursor.execute(query, (cdp_id,))
    return cursor.fetchone()

def actualizar_cdp_admin(cursor: Cursor, cdp_id: int, codigo: str, anfitrion: str, telefono: str, direccion:str, red_id:int, is_active: int = None):
    """
    Actualiza la información física y organizativa de la Casa de Paz.
    """
    if is_active is not None:
        query = """
        UPDATE cdp 
        SET codigo = %s, anfitrion = %s, telefono = %s, direccion = %s, red_id = %s, is_active = %s
        WHERE id = %s
        """
        cursor.execute(query, (codigo.strip(), anfitrion.strip(), telefono.strip(), direccion.strip(), red_id, int(is_active), cdp_id))
    else:
        query = """
        UPDATE cdp 
        SET codigo = %s, anfitrion = %s, telefono = %s, direccion = %s, red_id = %s
        WHERE id = %s
        """
        cursor.execute(query, (codigo.strip(), anfitrion.strip(), telefono.strip(), direccion.strip(), red_id, cdp_id))
    return cursor.rowcount >= 0

def eliminar_pausar_cdp(cursor: Cursor, cdp_id: int) -> tuple[bool, str, str]:
    """
    Gestiona la baja de una Casa de Paz preservando la integridad:
    - Validación 1: Si tiene líderes asignados, BLOQUEA la acción exigiendo su reasignación previa.
    - Validación 2: Si tiene reportes históricos, BLOQUEA la eliminación para proteger el historial.
    - Si NO tiene reportes ni líderes: Realiza eliminación física completa (CDP y usuario de acceso).
    
    Retorna: (éxito: bool, acción: 'bloqueada' | 'eliminada' | 'error', mensaje: str)
    """
    # 1. Obtener usuario_id asociado a la CDP
    cursor.execute("SELECT usuario_id, codigo FROM cdp WHERE id = %s", (cdp_id,))
    cdp = cursor.fetchone()

    if not cdp:
        return False, 'error', "La casa de paz no existe."

    codigo_cdp = cdp.get('codigo')
    usuario_id = cdp.get('usuario_id')

    # 2. Verificar si tiene lideres asignados
    cursor.execute('SELECT COUNT(*) AS total FROM lider WHERE cdp_id = %s', (cdp_id,))
    total_lideres = cursor.fetchone()['total']

    if total_lideres > 0:
        return(
            False, 
            'bloqueada',
            f"No se puede dar de baja la Casa de Paz '{codigo_cdp}' porque tiene {total_lideres} líder(es) asignado(s). "
            f"Reasígnalos a otra Casa desde el botón de edición antes de continuar."
        )

    # 3. Verificar si tiene reportes históricos
    cursor.execute("SELECT COUNT(*) AS total FROM reporte WHERE cdp_id = %s", (cdp_id,))
    total_reportes = cursor.fetchone()['total']

    if total_reportes > 0:
        return (
            False,
            'bloqueada',
            f"No se puede eliminar la Casa de Paz '{codigo_cdp}' porque tiene {total_reportes} reportes históricos. "
            "Puedes ponerla en pausa desde el control de estado para conservar su historial."
        )

    else:
        # 1. Eliminar la CDP
        cursor.execute('DELETE FROM cdp WHERE id = %s', (cdp_id,)) 
        # 2. Eliminar el usuario de acceso para liberar el username
        if usuario_id:
            cursor.execute('DELETE FROM usuario WHERE id = %s', (usuario_id,))

        return True, 'eliminada', f"La Casa de Paz '{codigo_cdp}' y su cuenta de acceso han sido eliminadas permanentemente."


def toggle_estado_cdp(cursor: Cursor, cdp_id: int) -> tuple[bool, str, str]:
    """
    Alterna el estado is_active de una Casa de Paz y su cuenta de acceso vinculada.
    Valida que la Red Ministerial a la que pertenece esté activa antes de permitir la reactivación.
    
    Retorna: (éxito: bool, acción: 'bloqueada' | 'reactivada' | 'pausada' | 'error', mensaje: str)
    """
    cursor.execute("""
        SELECT c.id, c.codigo, c.is_active, c.red_id, c.usuario_id, 
               r.nombre AS red_nombre, r.is_active AS red_is_active 
        FROM cdp c 
        JOIN red r ON c.red_id = r.id 
        WHERE c.id = %s
    """, (cdp_id,))
    cdp = cursor.fetchone()

    if not cdp:
        return False, 'error', "La Casa de Paz no existe o no tiene Red Ministerial asignada."

    codigo = cdp.get('codigo', '')
    red_nombre = cdp.get('red_nombre', '')
    usuario_id = cdp.get('usuario_id')
    is_active = bool(cdp.get('is_active', 0))
    red_is_active = bool(cdp.get('red_is_active', 0))

    if not is_active:
        # Intento de reactivación: validar que la red esté activa
        if not red_is_active:
            return (
                False, 
                'bloqueada', 
                f"No se puede reactivar la Casa de Paz '{codigo}' porque su Red Ministerial '{red_nombre}' se encuentra en pausa. Debe reactivar la Red primero."
            )
        cursor.execute("UPDATE cdp SET is_active = 1 WHERE id = %s", (cdp_id,))
        if usuario_id:
            cursor.execute("UPDATE usuario SET is_active = 1 WHERE id = %s", (usuario_id,))
        return True, 'reactivada', f"La Casa de Paz '{codigo}' y su cuenta de acceso han sido reactivadas exitosamente."
    else:
        # Poner en pausa
        cursor.execute("UPDATE cdp SET is_active = 0 WHERE id = %s", (cdp_id,))
        if usuario_id:
            cursor.execute("UPDATE usuario SET is_active = 0 WHERE id = %s", (usuario_id,))
        return True, 'pausada', f"La Casa de Paz '{codigo}' ha sido puesta en pausa y su cuenta de acceso desactivada."
