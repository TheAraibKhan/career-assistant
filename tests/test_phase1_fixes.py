"""Phase 1 regression checks: headers, teardown, CSRF, CSS coverage, contrast."""
import glob
import os
import re

import pytest
from app import create_app, close_db


def _make_app(testing=False, csrf=None):
    """Build a fresh app on a temporary database file."""
    import tempfile
    fd, db_path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    os.environ['DATABASE_PATH'] = db_path
    os.environ['FLASK_ENV'] = 'development'
    os.environ['FLASK_DEBUG'] = '0'
    os.environ['SECRET_KEY'] = 'test-secret-key-for-pytest'
    os.environ['ADMIN_USERNAME'] = 'admin'
    os.environ['ADMIN_PASSWORD'] = 'TestAdminPass123!'
    app = create_app()
    app.config['TESTING'] = testing
    if csrf is not None:
        app.config['WTF_CSRF_ENABLED'] = csrf
    return app, db_path


def test_x_frame_options_in_all_environments():
    # Non-testing (development-style) app must send SAMEORIGIN
    app, _ = _make_app(testing=False)
    r = app.test_client().get('/')
    assert r.headers.get('X-Frame-Options') == 'SAMEORIGIN'

    # Testing app must send it too
    app2, _ = _make_app(testing=True)
    r2 = app2.test_client().get('/pricing')
    assert r2.headers.get('X-Frame-Options') == 'SAMEORIGIN'


def test_close_db_registered_with_teardown():
    app, _ = _make_app()
    assert close_db in app.teardown_appcontext_funcs


def _csrf_app():
    """App with CSRF explicitly enforced, for security tests."""
    return _make_app(testing=False, csrf=True)


def test_csrf_rejects_post_without_token():
    app, _ = _csrf_app()
    client = app.test_client()
    # POST register with no CSRF token -> rejected with 400 JSON
    r = client.post('/auth/register', data={
        'full_name': 'Test User',
        'email': 'csrf@example.com',
        'password': 'StrongPass123!',
        'confirm_password': 'StrongPass123!',
    })
    assert r.status_code == 400
    # Form posts get the friendly HTML error page; no account is created
    assert b'Form could not be verified' in r.data


def test_csrf_accepts_post_with_token():
    app, _ = _csrf_app()
    client = app.test_client()
    # Fetch the form to obtain a valid CSRF token (session-bound)
    page = client.get('/auth/register')
    assert page.status_code == 200
    m = re.search(r'name="csrf_token" value="([^"]+)"', page.get_data(as_text=True))
    assert m, 'register form must contain a csrf_token field'
    token = m.group(1)
    r = client.post('/auth/register', data={
        'full_name': 'Test User',
        'email': 'csrf2@example.com',
        'password': 'StrongPass123!',
        'confirm_password': 'StrongPass123!',
        'csrf_token': token,
    })
    # Success => redirect (302) after sign-up, not a 400 CSRF error
    assert r.status_code == 302
    assert '/auth/register' not in r.headers['Location']


def test_no_missing_template_classes():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    css_path = os.path.join(root, 'static', 'css', 'app.css')
    css = open(css_path).read()
    defined = set(re.findall(r'\.([a-zA-Z_-][a-zA-Z0-9_-]*)', css))

    missing = {}
    tpl_dir = os.path.join(root, 'templates')
    for path in sorted(glob.glob(os.path.join(tpl_dir, '**', '*.html'), recursive=True)):
        rel = os.path.relpath(path, root)
        for ln, line in enumerate(open(path).read().splitlines(), 1):
            for mm in re.finditer(r"class\s*=\s*(['\"])(.*?)\1", line):
                cleaned = re.sub(r'\{\{[^}]*\}\}', ' ', mm.group(2))
                cleaned = re.sub(r'\{%[^%]*%\}', ' ', cleaned)
                for tok in cleaned.split():
                    if re.match(r'^[a-zA-Z_-][a-zA-Z0-9_-]*$', tok) and tok not in defined:
                        missing.setdefault(tok, []).append(f"{rel}:{ln}")
    assert not missing, f"Template classes missing from app.css: {missing}"


def test_roadmap_progress_contrast():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    roadmap = open(os.path.join(root, 'templates', 'career_ai', 'roadmap.html')).read()
    # Heading must use readable ink + serif, never the white on-cobalt token
    assert 'Overall Roadmap Progress' in roadmap
    assert 'var(--on-cobalt)' not in roadmap, 'roadmap must not use white on-cobalt text'
    assert 'var(--ink)' in roadmap
    assert 'var(--font-serif)' in roadmap
    # Inline white progress track/fill backgrounds must be removed
    assert 'var(--on-cobalt) 18%' not in roadmap
    assert 'var(--on-cobalt) 26%' not in roadmap

    css = open(os.path.join(root, 'static', 'css', 'app.css')).read()
    # Token-only, readable in light and dark
    assert '.spotlight-banner .progress-track' in css
    assert '.spotlight-banner .progress-fill' in css
    # The spotlight progress must use paper (track) and cobalt (fill)
    assert re.search(r'\.spotlight-banner\s+\.progress-track\s*\{[^}]*var\(--paper\)', css, re.S)
    assert re.search(r'\.spotlight-banner\s+\.progress-fill\s*\{[^}]*var\(--cobalt\)', css, re.S)


def test_csrf_accepts_json_post_with_header_token():
    app, _ = _csrf_app()
    client = app.test_client()
    # The base layout exposes the token in <meta name="csrf-token">
    page = client.get('/')
    assert page.status_code == 200
    m = re.search(r'<meta name="csrf-token" content="([^"]+)"', page.get_data(as_text=True))
    assert m, 'base layout must expose a csrf-token meta tag'
    token = m.group(1)

    # Without the header the JSON POST is rejected
    bad = client.post('/api/user/feedback', json={'feedback_text': 'Clear guide.', 'rating': 4})
    assert bad.status_code == 400

    # With the header it is accepted
    ok = client.post('/api/user/feedback', json={'feedback_text': 'Clear guide.', 'rating': 4},
                     headers={'X-CSRFToken': token})
    assert ok.status_code == 200
    assert ok.get_json()['success'] is True
