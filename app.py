"""Career Assistant Flask Application."""
import os
from datetime import timedelta
from flask import Flask, render_template, request, jsonify, send_from_directory, g
from flask_wtf.csrf import CSRFError, CSRFProtect

import config
from database.db import init_db, close_db
from database.models import create_table
from services.auth_service import (
    get_authenticated_user_id, get_user_by_id, get_safe_user_dict
)
from services.resume_parser_saas import parse_resume_text
from services.career_catalog import (
    CAREER_OPTIONS, recommend_career, get_career_details, get_required_skills
)
from services.saas_service import UsageTracker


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
            or request.path == '/contact/submit'
            or request.is_json
            or request.headers.get('X-CSRFToken') is not None
            or 'application/json' in (request.headers.get('Accept') or '')
        )
        if wants_json:
            return jsonify({'success': False, 'error': msg}), 400
        return render_template('errors/csrf.html', reason=msg), 400

    # Register blueprints
    from routes.auth_routes import auth_bp
    from routes.admin_routes import admin_bp
    from routes.career_ai_routes import career_ai_bp
    from routes.resume_builder_routes import resume_builder_bp
    from routes.guidance_routes import guidance_bp
    from routes.user_routes import user_bp
    from routes.contact_routes import contact_bp
    from routes.features_routes import features_bp
    from routes.saas_routes import saas_bp
    from routes.guide_routes import guide_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(career_ai_bp)
    app.register_blueprint(resume_builder_bp)
    app.register_blueprint(guidance_bp)
    app.register_blueprint(user_bp)
    app.register_blueprint(contact_bp)
    app.register_blueprint(features_bp)
    app.register_blueprint(saas_bp)
    app.register_blueprint(guide_bp)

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
        # Cache static assets cleanly; keep dynamic/API responses uncached
        if request.path.startswith('/static/'):
            response.headers['Cache-Control'] = 'public, max-age=86400'
        else:
            response.headers.setdefault('Cache-Control', 'no-store, no-cache, must-revalidate, max-age=0')
            response.headers.setdefault('X-Content-Type-Options', 'nosniff')
            response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
            response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
        return response

    # ------------------------------------------------------------------
    # Public marketing & utility pages
    # ------------------------------------------------------------------
    @app.route('/')
    def home():
        return render_template('landing.html')

    @app.route('/how-it-works')
    def how_it_works():
        return render_template('how_it_works.html')

    @app.route('/pricing')
    def pricing():
        return render_template('pricing.html')

    @app.route('/privacy')
    def privacy():
        return render_template('privacy.html')

    @app.route('/terms')
    def terms():
        return render_template('terms.html')

    @app.route('/contact')
    def contact():
        return render_template('contact.html')

    @app.route('/favicon.ico')
    def favicon():
        return send_from_directory(
            os.path.join(app.root_path, 'static'),
            'favicon.svg',
            mimetype='image/svg+xml'
        )

    # ------------------------------------------------------------------
    # Legacy compatibility APIs (safe & fixed)
    # ------------------------------------------------------------------
    @app.route('/api/career-options', methods=['GET'])
    def api_career_options():
        formatted = []
        for role, info in CAREER_OPTIONS.items():
            formatted.append({
                'role': role,
                'description': info.get('description', ''),
                'avg_salary': info.get('avg_salary') or info.get('salary_range', 'Varies by location'),
                'salary_range': info.get('salary_range') or info.get('avg_salary', 'Varies by location'),
                'demand': info.get('demand', 'High'),
                'key_skills': info.get('required_skills', [])[:6],
                'required_skills': info.get('required_skills', []),
                'nice_to_have_skills': info.get('nice_to_have_skills', []),
            })
        return jsonify({'success': True, 'options': formatted, 'careers': formatted})

    @app.route('/api/role-skills/<role>', methods=['GET'])
    def api_role_skills_legacy(role):
        skills = get_required_skills(role)
        details = get_career_details(role) or {}
        return jsonify({
            'success': True,
            'role': role,
            'required_skills': skills,
            'nice_to_have_skills': details.get('nice_to_have_skills', []),
            'avg_salary': details.get('avg_salary') or details.get('salary_range', 'Competitive'),
            'salary_range': details.get('salary_range') or details.get('avg_salary', 'Competitive'),
            'demand': details.get('demand', 'High'),
            'growth_outlook': details.get('growth_outlook', 'Steady'),
            'description': details.get('description', ''),
        })

    @app.route('/api/analyze-resume', methods=['POST'])
    def api_analyze_resume_legacy():
        """Backward-compatible resume analysis endpoint without fabricating user sessions."""
        user_id = get_authenticated_user_id()
        pasted = str(request.form.get('resume_text') or '').strip()
        uploaded = request.files.get('resume') or request.files.get('resume_file')

        if uploaded and uploaded.filename:
            from services.resume_analysis_enhanced import ResumeTextExtractor
            import secrets
            from werkzeug.utils import secure_filename
            fname = secure_filename(uploaded.filename)
            ext = fname.rsplit('.', 1)[-1].lower() if '.' in fname else ''
            if ext not in ('pdf', 'docx', 'txt', 'doc'):
                return jsonify({'success': False, 'error': 'Only PDF, DOCX, and TXT files are supported.'}), 400
            tmp_path = os.path.join(app.config['UPLOAD_FOLDER'], f"legacy_{secrets.token_hex(6)}_{fname}")
            try:
                uploaded.save(tmp_path)
                text, warnings = ResumeTextExtractor.extract_from_file(tmp_path)
                if not text:
                    return jsonify({'success': False, 'error': '; '.join(warnings) or 'Could not read resume file.'}), 400
            finally:
                if os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except Exception:
                        pass
        elif pasted:
            text = pasted
        else:
            return jsonify({'success': False, 'error': 'Provide a resume file or resume_text.'}), 400

        parsed = parse_resume_text(text)
        known_skills = parsed.get('skills', [])
        recommended_role = recommend_career(known_skills, parsed.get('interest', 'tech'), parsed.get('level', 'beginner'))
        details = get_career_details(recommended_role) or {}
        from services.ats_scorer import score_ats
        ats = score_ats(text)

        if user_id:
            UsageTracker.increment_usage(user_id, 'resume_upload')

        return jsonify({
            'success': True,
            'user_id': user_id,
            'parsed': parsed,
            'ats': ats,
            'recommendation': {
                'role': recommended_role,
                'description': details.get('description', ''),
                'required_skills': details.get('required_skills', []),
                'avg_salary': details.get('avg_salary') or details.get('salary_range', 'Varies'),
                'demand': details.get('demand', 'High'),
            }
        })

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
