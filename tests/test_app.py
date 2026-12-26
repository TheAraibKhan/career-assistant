"""Backend, security, data-integrity and route tests for the four-stage guide (Phase 4).

Removed tests are listed in EXPLAIN.md and the Phase 4 report, with the reason for each removal.
"""
import io
import re

import pytest

from database.db import get_db
from repositories import guide_repository as repo
from tests.conftest import register_user


SAMPLE_RESUME = (
    "Aarav Kumar\n"
    "aarav@example.com | +91 9876543210 | github.com/aarav\n"
    "PROFESSIONAL SUMMARY\n"
    "Backend developer experienced in Python, SQL, and REST APIs.\n"
    "EXPERIENCE\n"
    "Software Engineering Intern — TechLabs (2025)\n"
    "- Built 8 REST APIs in Flask and PostgreSQL serving 5,000 daily requests with 140ms latency.\n"
    "- Reduced report generation time by 55% through SQL query optimization.\n"
    "PROJECTS\n"
    "Career Tracker API — Python, SQL, Git\n"
    "- Designed relational database and implemented automated tests for core endpoints.\n"
    "EDUCATION\n"
    "B.Tech Computer Science — AKTU (2022-2026) | GPA: 8.6\n"
    "SKILLS\n"
    "Python, SQL, Git, Flask, REST APIs, Docker, HTML, CSS"
)

START_FORM = {'guide_role': 'backend-developer', 'guide_skills': ['Git'], 'hours_per_week': '6', 'phase': 'college'}


def _uid(app, email):
    with app.app_context():
        return str(get_db().execute('SELECT id FROM users WHERE email = ?', (email,)).fetchone()['id'])


def _task_codes(app, uid):
    with app.app_context():
        return [t['code'] for t in repo.get_tasks(uid)]


# ---------- Public pages and headers ----------

def test_public_pages_and_headers(client):
    for path in ['/', '/privacy', '/terms', '/auth/login', '/auth/register']:
        resp = client.get(path)
        assert resp.status_code == 200, f"GET {path} returned {resp.status_code}"
        assert 'no-store' in resp.headers.get('Cache-Control', '')
        assert resp.headers.get('X-Frame-Options') == 'SAMEORIGIN'

    # Static assets should be cacheable (not forced no-store)
    css_resp = client.get('/static/css/app.css')
    assert css_resp.status_code == 200
    assert 'max-age' in css_resp.headers.get('Cache-Control', '')

    # Anonymous visit must NOT fabricate a session user_id
    with client.session_transaction() as sess:
        assert 'user_id' not in sess


@pytest.mark.parametrize('path', ['/how-it-works', '/pricing', '/contact', '/admin/login', '/admin/dashboard',
                                  '/features/launch', '/features/dashboard', '/guidance/api/gaps',
                                  '/api/career-options', '/api/role-skills/Backend Engineer',
                                  '/api/analyze-resume', '/api/saas/tiers', '/api/roadmap', '/api/insights'])
def test_removed_pages_and_apis_return_404(client, path):
    assert client.get(path).status_code == 404, path


def test_removed_post_endpoints_return_404(client):
    assert client.post('/contact/submit', json={'name': 'A'}).status_code == 404
    assert client.post('/api/mentor/ask', json={'question': 'How can I improve my ATS score?'}).status_code == 404
    assert client.post('/api/saas/upgrade', json={'tier': 'pro'}).status_code == 404
    assert client.post('/api/task-complete', json={'task_key': 'x'}).status_code == 404


def test_404_for_unknown_pages_and_api(client):
    assert client.get('/does-not-exist').status_code == 404
    r = client.get('/api/does-not-exist')
    assert r.status_code == 404
    assert r.get_json()['success'] is False


# ---------- Auth guards and registration ----------

def test_auth_guards_on_signed_in_pages(client):
    for protected in ['/app', '/app/start', '/app/gaps', '/app/plan', '/app/resume-lab',
                      '/app/resume-builder', '/auth/profile']:
        resp = client.get(protected)
        assert resp.status_code == 302, protected
        assert '/auth/login' in resp.headers['Location']

    assert client.get('/api/user/export-data').status_code == 401


def test_registration_rejects_weak_password(client):
    bad = register_user(client, password='123')
    assert bad.status_code == 200
    assert b'at least 8 characters' in bad.data


def test_login_and_logout(client):
    register_user(client, 'login@example.com', 'Password123!', 'Login Student')
    client.post('/auth/logout')
    bad = client.post('/auth/login', data={'email': 'login@example.com', 'password': 'wrong-pass'})
    assert bad.status_code == 200
    ok = client.post('/auth/login', data={'email': 'login@example.com', 'password': 'Password123!'})
    assert ok.status_code == 302
    assert client.get('/app').status_code == 200
    client.post('/auth/logout')
    assert client.get('/app').status_code == 302


# ---------- Old addresses redirect to the four stages (Section C) ----------

REDIRECTS = [
    ('/app/onboarding', '/app/start'),
    ('/guidance/onboarding', '/app/start'),
    ('/app/roadmap', '/app/plan'),
    ('/app/journey', '/app/plan'),
    ('/app/projects', '/app/plan'),
    ('/guidance/learning-path', '/app/plan'),
    ('/guidance/actions', '/app/plan'),
    ('/features/career-timeline', '/app/plan'),
    ('/features/skill-gap', '/app/gaps'),
    ('/features/target-role', '/app/gaps'),
    ('/guidance/skill-gaps', '/app/gaps'),
    ('/features/resume-health', '/app/resume-lab'),
    ('/features/application-readiness', '/app/resume-lab'),
    ('/guidance/resume-evolution', '/app/resume-lab'),
    ('/app/insights', '/app'),
    ('/features/weekly-checkin', '/app'),
    ('/features/decision-support', '/app'),
    ('/features/career-confidence', '/app'),
    ('/guidance', '/app'),
    ('/guidance/', '/app'),
]


@pytest.mark.parametrize('old,new', REDIRECTS)
def test_old_address_redirects_to_new_stage(client, old, new):
    resp = client.get(old)
    assert resp.status_code == 308, old
    assert resp.headers['Location'].endswith(new), (old, resp.headers['Location'])


def test_old_post_address_keeps_method_and_data(client):
    register_user(client, 'redirect@example.com', 'Password123!', 'Redirect Student')
    resp = client.post('/app/onboarding', data=START_FORM)
    assert resp.status_code == 308
    assert resp.headers['Location'].endswith('/app/start')


# ---------- Signed-in pages ----------

def test_signed_in_pages_load_and_user_isolation(app, client):
    register_user(client, 'usera@example.com', 'Password123!', 'User Alpha')
    for p in ['/app', '/app/start', '/app/gaps', '/app/plan', '/app/resume-lab',
              '/app/resume-builder', '/auth/profile']:
        r = client.get(p)
        assert r.status_code == 200, f"GET {p} failed with {r.status_code}"

    # Start: save a role and hours
    ob = client.post('/app/start', data={**START_FORM, 'interests': ['Tech'], 'goals': ['Land full-time role']})
    assert ob.status_code == 200 and ob.get_json()['success'] is True
    assert ob.get_json()['redirect'].endswith('/app')

    # Resume check (text) saves to the profile and does not wipe existing skills
    rl = client.post('/app/resume-lab/analyze-text', data={'resume_text': SAMPLE_RESUME, 'target_role': 'Backend Developer'})
    assert rl.status_code == 200
    rl_json = rl.get_json()
    assert rl_json['success'] is True
    assert 0 <= rl_json['result']['ats_score'] <= 100

    # Resume check (TXT upload)
    up = client.post('/app/resume-lab/analyze', data={
        'resume': (io.BytesIO(SAMPLE_RESUME.encode('utf-8')), 'aarav_resume.txt'),
        'target_role': 'Backend Developer',
    }, content_type='multipart/form-data')
    assert up.status_code == 200 and up.get_json()['success'] is True

    # Gaps create the tasks; the Plan page shows them
    client.get('/app/gaps')
    plan_html = client.get('/app/plan').get_data(as_text=True)
    assert 'This week' in plan_html and 'All tasks' in plan_html

    # Resume builder: XSS escaping, invalid GPA rejection, draft save, PDF export
    xss_val = client.post('/app/resume-builder/validate', json={
        'template_id': 'clean',
        'resume_data': {
            'personal': {'full_name': '<script>alert(1)</script>', 'email': 'a@b.com'},
            'summary': 'Backend engineer <img src=x onerror=alert(1)>',
            'skills': ['Python', 'SQL'],
        }
    }).get_json()
    assert '<script>alert(1)</script>' not in xss_val['preview_html']
    assert '&lt;script&gt;' in xss_val['preview_html']

    bad_gpa = client.post('/app/resume-builder/validate-field', json={
        'field_type': 'education',
        'data': {'degree': 'B.Tech', 'school': 'AKTU', 'graduation_year': '2026', 'gpa': 'nan'}
    }).get_json()
    assert bad_gpa['validation']['valid'] is False

    save_d = client.post('/app/resume-builder/save', json={
        'title': 'Backend Resume',
        'template_id': 'modern',
        'data': {'personal': {'full_name': 'User Alpha', 'email': 'usera@example.com'}, 'summary': 'Backend engineer', 'skills': ['Python', 'SQL']}
    }).get_json()
    assert save_d['success'] is True and save_d['id']

    pdf_resp = client.post('/app/resume-builder/export/pdf', json={
        'data': {'personal': {'full_name': 'User Alpha', 'email': 'usera@example.com'}, 'summary': 'Backend engineer', 'skills': ['Python', 'SQL']},
        'template_id': 'clean',
    })
    assert pdf_resp.status_code == 200
    assert pdf_resp.data.startswith(b'%PDF-1.4')

    # Account page shows no plan tier and no plan wording (plans are removed)
    account_html = client.get('/auth/profile').get_data(as_text=True)
    assert 'plan</span>' not in account_html and 'switch plans' not in account_html

    # Profile update persists; GDPR export does not leak the password hash
    client.post('/auth/profile', data={'action': 'update_profile', 'full_name': 'User Alpha Updated', 'bio': 'CS Senior', 'career_interest': 'Backend Engineer', 'experience_level': 'intermediate'})
    assert b'User Alpha Updated' in client.get('/auth/profile').data
    exp = client.get('/api/user/export-data')
    assert exp.status_code == 200
    exp_text = exp.data.decode('utf-8')
    assert 'password_hash' not in exp_text
    assert 'User Alpha Updated' in exp_text

    # Kept user endpoints: consent and onboarding progress. Preference endpoints were removed with the card.
    assert client.get('/api/user/onboarding-progress').get_json()['success'] is True
    assert client.get('/api/user/preferences').status_code == 404
    assert client.post('/api/user/preferences', json={'learning_pace': 'intensive'}).status_code == 404
    assert client.get('/api/user/recommendations').status_code == 404
    assert client.get('/api/user/consent').get_json()['success'] is True
    assert client.post('/api/user/consent', json={'consents': {'privacy_policy': True, 'analytics': False}}).get_json()['success'] is True

    # Password change & re-login
    pw_ch = client.post('/auth/profile', data={
        'action': 'change_password',
        'current_password': 'Password123!',
        'new_password': 'NewPassword456!',
        'confirm_password': 'NewPassword456!',
    }, follow_redirects=True)
    assert pw_ch.status_code == 200 and b'Password updated successfully' in pw_ch.data
    client.post('/auth/logout')
    relogin = client.post('/auth/login', data={'email': 'usera@example.com', 'password': 'NewPassword456!'}, follow_redirects=False)
    assert relogin.status_code == 302
    client.post('/auth/logout')


def test_docx_resume_upload_via_resume_check(client):
    import docx
    doc = docx.Document()
    doc.add_paragraph('Meera Nair | meera@example.com')
    doc.add_paragraph('EXPERIENCE: Built REST APIs in Python and SQL reducing query latency by 40%.')
    doc.add_paragraph('EDUCATION: B.Tech Computer Science 2026')
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    register_user(client, 'meera@example.com', 'Password123!', 'Meera Nair')
    resp = client.post('/app/resume-lab/analyze', data={
        'resume': (buf, 'meera_resume.docx'),
        'target_role': 'Backend Developer',
    }, content_type='multipart/form-data')
    assert resp.status_code == 200 and resp.get_json()['success'] is True
    assert resp.get_json()['result']['ats_score'] > 0


def test_bad_and_large_resume_files_are_rejected(client):
    register_user(client, 'files@example.com', 'Password123!', 'File Student')
    bad_type = client.post('/app/resume-lab/analyze', data={
        'resume': (io.BytesIO(b'MZ\x00binary'), 'malware.exe'),
    }, content_type='multipart/form-data')
    assert bad_type.status_code == 400 and bad_type.get_json()['success'] is False

    too_big = client.post('/app/resume-lab/analyze', data={
        'resume': (io.BytesIO(b'a' * (8 * 1024 * 1024 + 1)), 'huge.txt'),
    }, content_type='multipart/form-data')
    assert too_big.status_code == 400 and 'too large' in too_big.get_json()['error']

    short_text = client.post('/app/resume-lab/analyze-text', data={'resume_text': 'Too short'})
    assert short_text.status_code == 400


# ---------- Sign-in for resume checks and guest feedback ----------

def test_resume_check_requires_sign_in_and_saves_nothing_for_guests(app, client):
    # Guests are sent to sign in for both the paste and the upload routes
    paste = client.post('/app/resume-lab/analyze-text', data={'resume_text': SAMPLE_RESUME})
    assert paste.status_code == 302 and '/auth/login' in paste.headers['Location']
    upload = client.post('/app/resume-lab/analyze', data={
        'resume': (io.BytesIO(SAMPLE_RESUME.encode('utf-8')), 'guest_resume.txt'),
    }, content_type='multipart/form-data')
    assert upload.status_code == 302 and '/auth/login' in upload.headers['Location']
    with client.session_transaction() as sess:
        assert 'user_id' not in sess
    with app.app_context():
        db = get_db()
        assert db.execute('SELECT COUNT(*) FROM quick_analyses').fetchone()[0] == 0


def test_guest_feedback_is_accepted(client):
    fb = client.post('/api/user/feedback', json={'feedback_text': 'Clear next step.', 'rating': 5, 'feature': 'resume-lab'})
    assert fb.status_code == 200 and fb.get_json()['success'] is True


# ---------- Data isolation and CSRF ----------

def test_one_user_cannot_see_or_tick_another_users_tasks(app, client):
    register_user(client, 'owner@example.com', 'Password123!', 'Owner Student')
    owner = _uid(app, 'owner@example.com')
    client.post('/app/start', data=START_FORM)
    client.post('/app/resume-lab/analyze-text', data={'resume_text': SAMPLE_RESUME})
    client.get('/app/gaps')
    codes = _task_codes(app, owner)
    assert codes, 'owner should have tasks after visiting Gaps'
    client.post('/auth/logout')

    register_user(client, 'other@example.com', 'Password123!', 'Other Student')
    plan_html = client.get('/app/plan').get_data(as_text=True)
    assert 'Choose the job you are aiming for.' in plan_html  # no profile, so no tasks
    assert 'Learn the basics of' not in plan_html
    home_html = client.get('/app').get_data(as_text=True)
    assert 'Choose the job you are aiming for.' in home_html

    # The other user tries to tick the owner's task: nothing changes
    client.post(f'/app/plan/tasks/{codes[0]}/toggle', data={'done': '1'})
    with app.app_context():
        owner_tasks = repo.get_tasks(owner)
    assert all(not t['done'] for t in owner_tasks)


def test_csrf_rejects_posts_without_token_on_new_pages(app, client):
    register_user(client, 'csrf@example.com', 'Password123!', 'CSRF Student')
    app.config['WTF_CSRF_ENABLED'] = True
    try:
        assert client.post('/app/plan/tasks/python-1/toggle', data={'done': '1'}).status_code == 400
        assert client.post('/app/start', data=START_FORM).status_code == 400

        page = client.get('/app/start').get_data(as_text=True)
        token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
        ok = client.post('/app/start', data={**START_FORM, 'csrf_token': token})
        assert ok.status_code == 200 and ok.get_json()['success'] is True
    finally:
        app.config['WTF_CSRF_ENABLED'] = None


# ---------- Account deletion ----------

def test_account_deletion_removes_access_and_guide_data(app, client):
    register_user(client, 'delete@example.com', 'Password123!', 'Delete Student')
    uid = _uid(app, 'delete@example.com')
    client.post('/app/start', data=START_FORM)
    client.post('/app/resume-lab/analyze-text', data={'resume_text': SAMPLE_RESUME})
    client.get('/app/gaps')
    assert _task_codes(app, uid)

    del_r = client.post('/api/user/delete-account', json={'confirm': 'DELETE'})
    assert del_r.status_code == 200 and del_r.get_json()['success'] is True
    assert client.get('/app').status_code == 302
    assert _task_codes(app, uid) == []
