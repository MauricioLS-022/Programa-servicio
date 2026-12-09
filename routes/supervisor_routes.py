"""
Rutas del supervisor: /supervisor/...
"""
from datetime import date
from flask import Blueprint, render_template, request, session, redirect, url_for, flash, send_file, abort
from utils.auth import login_required, role_required
from services.dashboard_service import get_dashboard_context, get_estructura_context, get_supervisor_red_id
from services.leader_service import get_lideres_context
from services.report_service import get_reportes_context
from database import get_db_connection
from utils.excel_export import create_excel_file

supervisor_bp = Blueprint('supervisor', __name__, url_prefix='/supervisor')


@supervisor_bp.route('/dashboard')
@login_required
@role_required("supervisor")
def dashboard():
    """Dashboard del supervisor."""
    usuario_id = session.get("usuario_id")
    context = get_dashboard_context(usuario_id, is_supervisor=True, default_nivel='red')
    return render_template('dashboard_admin.html', **context)


@supervisor_bp.route('/estructura')
@login_required
@role_required("supervisor")
def estructura():
    """Estructura de la red del supervisor."""
    usuario_id = session.get("usuario_id")
    usuario = session.get("usuario")
    context = get_estructura_context(usuario_id, is_supervisor=True)

    red_id = (request.args.get('red_id', '').strip() or request.args.get('red', '').strip())
    cdp_id = (request.args.get('cdp_id', '').strip() or request.args.get('casa_id', '').strip())
    filtro = request.args.get('filtro', '').strip().lower()
    search = request.args.get('q', '').strip()
    # Si se pasa cdp_id, garantizar que red_id coincida con la red real de esa Casa de Paz
    if cdp_id:
        try:
            cid_int = int(cdp_id)
            for c in context.get('casas_estructura', []):
                if c.get('id') == cid_int:
                    red_id = str(c.get('red_id'))
                    break
        except (ValueError, TypeError):
            pass

    return render_template(
        'estructura_admin.html',
        usuario=usuario,
        selected_red_id=red_id,
        selected_cdp_id=cdp_id,
        selected_filtro=filtro,
        search_q=search,
        **context
    )


@supervisor_bp.route('/reportes')
@login_required
@role_required("supervisor")
def reportes():
    """Reportes de la red del supervisor."""
    usuario_id = session.get("usuario_id")
    usuario = session.get("usuario")
    search = request.args.get('q', '').strip()
    cdp_id = request.args.get('cdp_id', '').strip()
    fecha_desde = request.args.get('fecha_desde', '').strip()
    fecha_hasta = request.args.get('fecha_hasta', '').strip()
    page = max(request.args.get('page', 1, type=int), 1)
    red_id = get_supervisor_red_id(usuario_id)
    context = get_reportes_context(
        search=search, red_id='', cdp_id=cdp_id,
        fecha_desde=fecha_desde, fecha_hasta=fecha_hasta,
        page=page, supervisor_red_id=red_id
    )
    return render_template('reportes_admin.html', usuario=usuario, **context)


@supervisor_bp.route('/reportes/exportar-excel')
@login_required
@role_required("supervisor")
def exportar_reportes_excel():
    usuario_id = session.get("usuario_id")
    red_id = get_supervisor_red_id(usuario_id)
    if red_id is None:
        abort(403)
    search = request.args.get('q', '').strip()
    cdp_id = request.args.get('cdp_id', '').strip()
    fecha_desde = request.args.get('fecha_desde', '').strip()
    fecha_hasta = request.args.get('fecha_hasta', '').strip()
    context = get_reportes_context(
        search=search, cdp_id=cdp_id,
        fecha_desde=fecha_desde, fecha_hasta=fecha_hasta,
        page=1, per_page=None, supervisor_red_id=red_id,
    )
    rows = [
        [
            reporte['fecha_formateada'],
            reporte['lider_nombre'],
            reporte['cdp_nombre'],
            reporte['asistencia'],
            reporte['ofrendas_usd'],
            reporte['ofrendas_bs'],
        ]
        for reporte in context['reportes']
    ]
    return send_file(
        create_excel_file(
            ['Fecha', 'Líder', 'Casa de Paz', 'Asistencia', 'Ofrendas (USD)', 'Ofrendas (Bs)'],
            rows,
            'Reportes',
            'ReportesTable',
        ),
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=f"reportes_actividad_{date.today().isoformat()}.xlsx",
    )


@supervisor_bp.route('/lider')
@login_required
@role_required("supervisor")
def lider():
    """Líderes de la red del supervisor."""
    usuario_id = session.get("usuario_id")
    usuario = session.get("usuario")
    search = request.args.get('q', '').strip()
    rol = request.args.get('rol', '').strip()
    cdp_id = request.args.get('cdp_id', '').strip()
    page = max(request.args.get('page', 1, type=int), 1)
    red_id = get_supervisor_red_id(usuario_id)
    context = get_lideres_context(search, rol, '', cdp_id, page, supervisor_red_id=red_id)
    return render_template('lider_admin.html', usuario=usuario, **context)


@supervisor_bp.route('/lider/exportar-excel')
@login_required
@role_required("supervisor")
def exportar_lideres_excel():
    usuario_id = session.get("usuario_id")
    red_id = get_supervisor_red_id(usuario_id)
    if red_id is None:
        abort(403)
    search = request.args.get('q', '').strip()
    rol = request.args.get('rol', '').strip()
    cdp_id = request.args.get('cdp_id', '').strip()
    context = get_lideres_context(
        search, rol, '', cdp_id, page=1, per_page=None,
        supervisor_red_id=red_id,
    )
    roles = {'Lider': 'Líder Principal', 'Sublider': 'Sublíder'}
    rows = [
        [
            f"{lider.get('nombre') or ''} {lider.get('apellido') or ''}".strip(),
            roles.get(lider.get('rol'), lider.get('rol') or ''),
            lider.get('red_nombre') or 'Sin asignar',
            lider.get('cdp_nombre') or 'Sin asignar',
            lider.get('telefono') or 'Sin teléfono',
        ]
        for lider in context['lideres']
    ]
    return send_file(
        create_excel_file(
            ['Nombre', 'Rol', 'Red', 'Casa de Paz', 'Teléfono'],
            rows,
            'Líderes',
            'LideresTable',
        ),
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=f"directorio_lideres_{date.today().isoformat()}.xlsx",
    )


@supervisor_bp.route('/casa_de_paz/<id>')
@login_required
@role_required("supervisor")
def casa_de_paz(id):
    """Detalle de una Casa de Paz para supervisor con validación de aislamiento territorial."""
    from services.cdp_service import get_cdp_detalle
    from flask import abort
    usuario_id = session.get("usuario_id")
    supervisor_red_id = get_supervisor_red_id(usuario_id)

    # Si el supervisor no tiene red asignada, no puede acceder a ninguna Casa de Paz
    if not supervisor_red_id:
        abort(403)

    cdp = get_cdp_detalle(id)
    if not cdp:
        abort(404)

    # Validar aislamiento territorial (evitar IDOR entre redes)
    cdp_red_id = cdp.get('red_id')
    if not cdp_red_id or str(cdp_red_id) != str(supervisor_red_id):
        abort(403)

    return render_template('detalles_cdp.html', title='Detalles de Casa de Paz', breadcrumb='Casa de paz', link='casa_de_paz', recurso_id=id, cdp=cdp)


@supervisor_bp.route('/perfil', methods=['GET', 'POST'])
@login_required
@role_required("supervisor")
def perfil():
    """Perfil del supervisor con cambio de usuario y contraseña."""
    from services.cdp_service import get_perfil_data, cambiar_username, cambiar_password
    
    usuario = session.get("usuario")
    usuario_id = session.get("usuario_id")
    rol = session.get("rol")

    if request.method == 'POST':
        action = request.form.get('action', '')
        
        if action == 'cambiar_username':
            nuevo_username = request.form.get('nuevo_username', '').strip()
            exito, mensaje = cambiar_username(usuario_id, nuevo_username)
            if exito:
                session['usuario'] = nuevo_username
                flash(mensaje, 'success')
            else:
                flash(mensaje, 'danger')
        
        elif action == 'cambiar_password':
            password_actual = request.form.get('password_actual', '')
            password_nueva = request.form.get('password_nueva', '')
            password_confirmar = request.form.get('password_confirmar', '')
            
            if password_nueva != password_confirmar:
                flash('Las contraseñas nuevas no coinciden', 'danger')
            else:
                exito, mensaje = cambiar_password(usuario_id, password_actual, password_nueva)
                flash(mensaje, 'success' if exito else 'danger')
        
        return redirect(url_for('supervisor.perfil'))

    perfil_data = get_perfil_data(str(usuario_id)) if usuario_id else {}
    return render_template('perfil.html', usuario=usuario, rol=rol, perfil_data=perfil_data)

