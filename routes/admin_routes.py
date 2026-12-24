"""Admin routes with isolated session authentication."""
import os
import secrets
from functools import wraps
from flask import Blueprint, render_template, request, redirect, url_for, session, jsonify, current_app
from config import ADMIN_USERNAME, ADMIN_PASSWORD
from database.models import get_dashboard_analytics, get_chatbot_insights, fetch_all_logs, get_database_stats

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')

# Ephemeral fallback password when ADMIN_PASSWORD is not set in development
_EPHEMERAL_ADMIN_PW = None


def _get_expected_admin_username():
    return (os.environ.get('ADMIN_USERNAME') or ADMIN_USERNAME or 'admin').strip() or 'admin'


def _get_expected_admin_password():
    global _EPHEMERAL_ADMIN_PW
    configured = (os.environ.get('ADMIN_PASSWORD') or ADMIN_PASSWORD or '').strip()
    if configured and configured != 'change-me-in-env':
        return configured
    if os.environ.get('FLASK_ENV', '').lower() == 'production' or current_app.config.get('ENV') == 'production':
        return None
    if _EPHEMERAL_ADMIN_PW is None:
        _EPHEMERAL_ADMIN_PW = secrets.token_urlsafe(12)
        print(f"[ADMIN] Generated ephemeral dev admin password: {_EPHEMERAL_ADMIN_PW}")
    return _EPHEMERAL_ADMIN_PW


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('admin_authenticated'):
            if request.path.startswith('/admin/logs') or request.path.startswith('/admin/analytics') or request.path.startswith('/admin/database'):
                return jsonify({'success': False, 'error': 'Admin authentication required'}), 401
            return redirect(url_for('admin.login'))
        return f(*args, **kwargs)
    return decorated


@admin_bp.route('/login', methods=['GET', 'POST'])
def login():
    if session.get('admin_authenticated'):
        return redirect(url_for('admin.dashboard'))

    error = None
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        expected_pw = _get_expected_admin_password()

        if not expected_pw:
            error = 'Admin access is disabled until ADMIN_PASSWORD is configured in environment variables.'
        elif username == _get_expected_admin_username() and password == expected_pw:
            session['admin_authenticated'] = True
            session['admin_user'] = username
            return redirect(url_for('admin.dashboard'))
        else:
            error = 'Invalid admin credentials.'

    return render_template('admin_login.html', error=error)


@admin_bp.route('/logout')
@admin_bp.route('/logout', methods=['POST'])
def logout():
    session.pop('admin_authenticated', None)
    session.pop('admin_user', None)
    return redirect(url_for('admin.login'))


@admin_bp.route('/dashboard')
@admin_bp.route('')
@admin_required
def dashboard():
    analytics = get_dashboard_analytics()
    chatbot_insights = get_chatbot_insights()
    logs = fetch_all_logs(limit=50)
    db_stats = get_database_stats()
    return render_template(
        'admin.html',
        analytics=analytics,
        chatbot_insights=chatbot_insights,
        logs=logs,
        db_stats=db_stats,
        admin_user=session.get('admin_user', 'admin'),
    )


@admin_bp.route('/analytics')
@admin_required
def analytics():
    return jsonify({
        'success': True,
        'analytics': get_dashboard_analytics(),
        'chatbot_insights': get_chatbot_insights(),
    })


@admin_bp.route('/logs')
@admin_required
def logs():
    return jsonify({'success': True, 'logs': fetch_all_logs(limit=100)})


@admin_bp.route('/database-stats')
@admin_required
def database_stats():
    return jsonify({'success': True, 'stats': get_database_stats()})
