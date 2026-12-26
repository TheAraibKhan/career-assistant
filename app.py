"""Career Assistant Flask Application."""
import os
from datetime import timedelta
from flask import Flask, render_template, request, jsonify, send_from_directory, g
from flask_wtf.csrf import CSRFError, CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix

import config
from database.db import init_db, close_db, get_db
from database.models import create_table
from services.auth_service import (
    get_authenticated_user_id, get_user_by_id, get_safe_user_dict
)
from services import catalog


def create_app():
    app = Flask(__name__)

    app.secret_key = config.SECRET_KEY
    app.config['DEBUG'] = config.FLASK_DEBUG
    app.config['MAX_CONTENT_LENGTH'] = config.MAX_CONTENT_LENGTH
    app.config['UPLOAD_FOLDER'] = config.UPLOAD_FOLDER
    app.config['PROFILE_UPLOAD_FOLDER'] = config.PROFILE_UPLOAD_FOLDER
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
    app.config['SESSION_COOKIE_SECURE'] = config.SESSION_COOKIE_SECURE
    app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=7)

    if config.TRUST_PROXY:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    # Ensure upload directories exist
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    os.makedirs(app.config['PROFILE_UPLOAD_FOLDER'], exist_ok=True)

    # Initialize DB and tables cleanly inside app context
    init_db()
    with app.app_context():
        create_table()
    app.teardown_appcontext(close_db)

    # CSRF protection via Flask-WTF (enabled in development & production;
    # default Flask TESTING=True skips checks unless WTF_CSRF_ENABLED=True is set explicitly)
    app.config.setdefault('WTF_CSRF_ENABLED', None)
    app.config['WTF_CSRF_CHECK_DEFAULT'] = False
    app.config['WTF_CSRF_SSL_STRICT'] = False
    csrf = CSRFProtect()
    csrf.init_app(app)
    app.extensions['csrf'] = csrf

    @app.before_request
    def enforce_csrf():
        enabled = app.config.get('WTF_CSRF_ENABLED')
        if enabled is None:
            enabled = not app.config.get('TESTING', False)
        if not enabled:
            return
        prev = app.config.get('WTF_CSRF_ENABLED')
        app.config['WTF_CSRF_ENABLED'] = True
        try:
            csrf.protect(apply_exemptions=True)
        finally:
            app.config['WTF_CSRF_ENABLED'] = prev

    @app.errorhandler(CSRFError)
    def handle_csrf_error(e):
        msg = 'Your form expired or is missing a security token. Refresh the page and try again.'
        wants_json = (
            request.path.startswith('/api/')
            or request.is_json
            or request.headers.get('X-CSRFToken') is not None
            or 'application/json' in (request.headers.get('Accept') or '')
        )
        if wants_json:
            return jsonify({'success': False, 'error': msg}), 400
        return render_template('errors/csrf.html', reason=msg), 400

    # Register blueprints
    from routes.auth_routes import auth_bp
    from routes.career_ai_routes import career_ai_bp
    from routes.resume_builder_routes import resume_builder_bp
    from routes.user_routes import user_bp
    from routes.guide_routes import guide_bp
    from routes.legacy_redirects import legacy_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(career_ai_bp)
    app.register_blueprint(resume_builder_bp)
    app.register_blueprint(user_bp)
    app.register_blueprint(guide_bp)
    app.register_blueprint(legacy_bp)

    # ------------------------------------------------------------------
    # Context processors & response headers
    # ------------------------------------------------------------------
    @app.context_processor
    def inject_globals():
        """Inject cached authenticated user & active path into templates."""
        if not hasattr(g, 'current_user'):
            uid = get_authenticated_user_id()
            g.current_user = get_safe_user_dict(get_user_by_id(uid)) if uid else None
        return {
            'current_user': g.current_user,
            'current_path': request.path,
        }

    @app.after_request
    def set_response_headers(response):
        if request.path.startswith('/static/'):
            response.headers['Cache-Control'] = 'public, max-age=86400'
        else:
            response.headers.setdefault('Cache-Control', 'no-store, no-cache, must-revalidate, max-age=0')
            response.headers.setdefault('X-Content-Type-Options', 'nosniff')
            response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
            response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
            response.headers.setdefault(
                'Content-Security-Policy',
                "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: blob:; font-src 'self'; object-src 'none'; "
                "base-uri 'self'; form-action 'self'; frame-ancestors 'self'"
            )
            if config.IS_PRODUCTION:
                response.headers.setdefault('Strict-Transport-Security', 'max-age=31536000; includeSubDomains')
        return response

    # ------------------------------------------------------------------
    # Public marketing, health & utility pages
    # ------------------------------------------------------------------
    @app.route('/')
    def home():
        return render_template('landing.html', roles=catalog.ROLES)

    @app.route('/health')
    def health():
        try:
            get_db().execute('SELECT 1').fetchone()
            return jsonify({'status': 'ok', 'database': 'ok'}), 200
        except Exception:
            return jsonify({'status': 'error', 'database': 'unavailable'}), 503

    @app.route('/privacy')
    def privacy():
        return render_template('privacy.html')

    @app.route('/terms')
    def terms():
        return render_template('terms.html')

    @app.route('/favicon.ico')
    def favicon():
        return send_from_directory(
            os.path.join(app.root_path, 'static'),
            'favicon.svg',
            mimetype='image/svg+xml'
        )

    # ------------------------------------------------------------------
    # Error handlers
    # ------------------------------------------------------------------
    @app.errorhandler(404)
    def not_found(e):
        if request.path.startswith('/api/'):
            return jsonify({'success': False, 'error': 'Resource not found'}), 404
        return render_template('errors/404.html'), 404

    @app.errorhandler(500)
    def server_error(e):
        if request.path.startswith('/api/'):
            return jsonify({'success': False, 'error': 'Internal server error'}), 500
        return render_template('errors/500.html'), 500

    return app


app = create_app()


if __name__ == '__main__':
    app.run(
        host=config.FLASK_HOST,
        port=config.FLASK_PORT,
        debug=config.FLASK_DEBUG,
    )
