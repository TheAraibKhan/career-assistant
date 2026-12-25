"""Phase 5 checks: the whole guide flow, user isolation, CSRF, uploads, wording and style rules.

Each test uses a fresh temporary database (see conftest.py). Nothing here touches career_data.db.
"""
import io
import re
from pathlib import Path

import pytest

from database.db import get_db
from repositories import guide_repository as repo
from tests.conftest import register_user


ROOT = Path(__file__).resolve().parent.parent

# Mentions Git only. Python, SQL and REST APIs stay missing, so the three gaps are known.
FLOW_RESUME = (
    'Aarav Kumar\n'
    'aarav@example.com\n'
    'Summary\n'
    'Team helper who uses Git every week.\n'
    'Experience\n'
    '- Helped the college club run its events on time.\n'
    'Education\n'
    'B.Tech Computer Science, University\n'
)

START_FORM = {
    'guide_role': 'backend-developer',
    'guide_skills': ['Git'],
    'hours_per_week': '6',
    'phase': 'college',
}

KEPT_SIGNED_IN_PAGES = ['/app', '/app/start', '/app/gaps', '/app/plan', '/app/resume-lab',
                        '/app/resume-builder', '/auth/profile']
KEPT_GUEST_PAGES = ['/', '/auth/login', '/auth/register', '/privacy', '/terms']

# Section E: words and phrases that must not appear in any visible text.
BANNED_PHRASES = [
    'unlock', 'elevate', 'empower', 'seamless', 'supercharge', 'journey-changing',
    'ai-powered', 'smart insights', 'next level', 'your desk', "editor's report",
    'get started', 'learn more', 'xp', 'streak', 'badge',
]

# Old addresses that must not be linked from any kept page (Section C).
REMOVED_PATHS = [
    '/app/insights', '/app/roadmap', '/app/journey', '/app/projects', '/features/', '/guidance/',
    '/pricing', '/contact', '/how-it-works', '/admin', '/api/saas', '/api/mentor',
    '/api/roadmap', '/api/task-complete', '/api/career-options', '/api/role-skills',
]


def _uid(app, email):
    with app.app_context():
        return str(get_db().execute('SELECT id FROM users WHERE email = ?', (email,)).fetchone()['id'])


def _task_codes(app, uid):
    with app.app_context():
        return [t['code'] for t in repo.get_tasks(uid)]


def _visible_text(html):
    """Text a reader sees or hears: visible text plus labels, titles and placeholders."""
    parts = []
    for attr in ('aria-label', 'title', 'placeholder', 'alt'):
        parts += re.findall(r'%s="([^"]*)"' % attr, html)
    html = re.sub(r'<(script|style)\b.*?</\1>', ' ', html, flags=re.S | re.I)
    html = re.sub(r'<[^>]+>', ' ', html)
    parts.append(html)
    text = ' '.join(parts)
    for ent, ch in (('&amp;', '&'), ('&middot;', '·'), ('&mdash;', '—'), ('&#39;', "'"), ('&quot;', '"')):
        text = text.replace(ent, ch)
    return re.sub(r'\s+', ' ', text)


# ---------- The whole flow ----------

def test_register_profile_resume_gaps_tick_and_dashboard_update(app, client):
    register_user(client, 'flow@example.com', 'Password123!', 'Flow Student')
    uid = _uid(app, 'flow@example.com')

    # 1. No profile yet: Start stage
    home = client.get('/app').get_data(as_text=True)
    assert 'Choose the job you are aiming for.' in home
    assert 'Choose a role' in home

    # 2. Profile saved: next step asks for a resume
    start = client.post('/app/start', data=START_FORM)
    assert start.status_code == 200 and start.get_json()['success'] is True
    home = client.get('/app').get_data(as_text=True)
    assert 'Add your resume so we can see what you already mention.' in home
    assert 'Check my resume' in home

    # 3. Resume check saved: next step is the gaps
    check = client.post('/app/resume-lab/analyze-text', data={'resume_text': FLOW_RESUME})
    assert check.status_code == 200 and check.get_json()['success'] is True
    assert 0 <= check.get_json()['result']['ats_score'] <= 100
    home = client.get('/app').get_data(as_text=True)
    assert 'These are the three skills to work on first.' in home
    assert 'See my gaps' in home

    # 4. Gaps page creates the tasks: 3 gaps x 3 tasks
    gaps = client.get('/app/gaps').get_data(as_text=True)
    for skill in ('Python', 'SQL', 'REST APIs'):
        assert skill in gaps
    codes = _task_codes(app, uid)
    assert len(codes) == 9
    assert '0 of 9 tasks done.' in client.get('/app/plan').get_data(as_text=True)

    # 5. Tick one task: plan and dashboard both update
    tick = client.post(f'/app/plan/tasks/{codes[0]}/toggle', data={'done': '1'})
    assert tick.status_code == 302
    assert '1 of 9 tasks done.' in client.get('/app/plan').get_data(as_text=True)
    home = client.get('/app').get_data(as_text=True)
    assert '1 of 9 tasks done.' in home
    assert 'Open my plan' in home

    # 6. Tick every task: dashboard says the tasks are finished
    for code in codes[1:]:
        client.post(f'/app/plan/tasks/{code}/toggle', data={'done': '1'})
    home = client.get('/app').get_data(as_text=True)
    assert '9 of 9 tasks done.' in home
    assert 'Your tasks are finished. Check your updated resume.' in home
    assert 'Check again' in home

    # 7. Export includes the guide data that is new in this redesign
    export = client.get('/api/user/export-data').get_json()
    assert export['guide_profile']['role'] == 'backend-developer'
    assert len(export['guide_tasks']) == 9
    assert all(t['done'] for t in export['guide_tasks'])
    assert 'password_hash' not in str(export)


def test_removed_preferences_card_and_endpoints_are_gone(app, client):
    register_user(client, 'prefs@example.com', 'Password123!', 'Prefs Student')
    account = client.get('/auth/profile').get_data(as_text=True)
    assert 'Workspace Preferences' not in account
    assert 'learning_pace' not in account
    assert 'Check-in reminder' not in account
    assert client.get('/api/user/preferences').status_code == 404
    assert client.get('/api/user/recommendations').status_code == 404
    settings = client.get('/auth/settings')
    assert settings.status_code == 302 and settings.headers['Location'].endswith('/auth/profile')


def test_resume_check_offers_the_three_guide_roles_and_matches_them(app, client):
    register_user(client, 'roles5@example.com', 'Password123!', 'Roles Student')
    html = client.get('/app/resume-lab').get_data(as_text=True)
    for name in ('Backend Developer', 'Frontend Developer', 'Data Analyst'):
        assert f'value="{name}"' in html
    for old in ('Backend Engineer', 'Data Scientist', 'Product Manager'):
        assert old not in html
    check = client.post('/app/resume-lab/analyze-text', data={
        'resume_text': FLOW_RESUME, 'target_role': 'Backend Developer',
    })
    match = check.get_json()['result']['role_match']
    assert match['target_role'] == 'Backend Developer'
    assert 'Python' in match['missing_skills']


def test_start_page_asks_only_for_job_skills_and_hours(app, client):
    register_user(client, 'start5@example.com', 'Password123!', 'Start Student')
    html = client.get('/app/start').get_data(as_text=True)
    for gone in ('What stage are you currently in?', 'Career interests', 'Primary goals'):
        assert gone not in html
    for field in ('guide_role', 'guide_skills', 'hours_per_week'):
        assert f'name="{field}"' in html
    no_job = client.post('/app/start', data={'guide_skills': ['Git'], 'hours_per_week': '6'})
    assert no_job.status_code == 400 and no_job.get_json()['success'] is False


# ---------- Isolation ----------

def test_second_user_cannot_see_or_tick_the_first_users_data(app, client):
    register_user(client, 'alpha5@example.com', 'Password123!', 'Alpha Student')
    client.post('/app/start', data=START_FORM)
    client.post('/app/resume-lab/analyze-text', data={'resume_text': FLOW_RESUME + 'ZephyrLabs internship\n'})
    client.get('/app/gaps')
    alpha_codes = _task_codes(app, _uid(app, 'alpha5@example.com'))
    assert alpha_codes
    client.get('/auth/logout')

    register_user(client, 'beta5@example.com', 'Password123!', 'Beta Student')
    assert 'ZephyrLabs' not in client.get('/app/resume-lab').get_data(as_text=True)
    assert 'Choose the job you are aiming for.' in client.get('/app/plan').get_data(as_text=True)
    export = client.get('/api/user/export-data').get_data(as_text=True)
    assert 'ZephyrLabs' not in export
    assert alpha_codes[0] not in export

    client.post(f'/app/plan/tasks/{alpha_codes[0]}/toggle', data={'done': '1'})
    with app.app_context():
        assert all(not t['done'] for t in repo.get_tasks(_uid(app, 'alpha5@example.com')))


# ---------- CSRF ----------

def test_csrf_rejects_resume_check_task_tick_and_profile_save_without_token(app, client):
    register_user(client, 'csrf5@example.com', 'Password123!', 'CSRF Student')
    client.post('/app/start', data=START_FORM)  # CSRF is off in tests here; the token is read below
    app.config['WTF_CSRF_ENABLED'] = True
    try:
        assert client.post('/app/resume-lab/analyze-text', data={'resume_text': FLOW_RESUME}).status_code == 400
        assert client.post('/app/plan/tasks/python-1/toggle', data={'done': '1'}).status_code == 400
        assert client.post('/auth/profile', data={'action': 'update_profile', 'full_name': 'Changed'}).status_code == 400

        page = client.get('/app/start').get_data(as_text=True)
        token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
        ok = client.post('/app/resume-lab/analyze-text', data={'resume_text': FLOW_RESUME, 'csrf_token': token})
        assert ok.status_code == 200 and ok.get_json()['success'] is True
    finally:
        app.config['WTF_CSRF_ENABLED'] = None


# ---------- Uploads ----------

def test_bad_and_large_resume_files_are_rejected_for_a_signed_in_user(app, client):
    register_user(client, 'files5@example.com', 'Password123!', 'Files Student')
    uid = _uid(app, 'files5@example.com')

    exe = client.post('/app/resume-lab/analyze', data={
        'resume': (io.BytesIO(b'MZ\x90\x00 not a resume'), 'virus.exe'),
    }, content_type='multipart/form-data')
    assert exe.status_code == 400
    assert 'Unsupported file format' in exe.get_json()['error']

    old_word = client.post('/app/resume-lab/analyze', data={
        'resume': (io.BytesIO(b'\xd0\xcf\x11\xe0 old word file'), 'old_resume.doc'),
    }, content_type='multipart/form-data')
    assert old_word.status_code == 400
    assert 'PDF, DOCX, or TXT' in old_word.get_json()['error']

    big = client.post('/app/resume-lab/analyze', data={
        'resume': (io.BytesIO(b'a' * (9 * 1024 * 1024)), 'big_resume.txt'),
    }, content_type='multipart/form-data')
    assert big.status_code == 400
    assert 'too large' in big.get_json()['error']

    with app.app_context():
        assert repo.get_latest_resume(uid) is None


# ---------- Wording (Section D and E) ----------

@pytest.mark.parametrize('path', KEPT_GUEST_PAGES)
def test_guest_pages_have_no_banned_words_or_exclamation_marks(client, path):
    _assert_clean_wording(client.get(path).get_data(as_text=True), path)


def test_signed_in_pages_have_no_banned_words_or_exclamation_marks(client):
    register_user(client, 'words5@example.com', 'Password123!', 'Words Student')
    client.post('/app/start', data=START_FORM)
    for path in KEPT_SIGNED_IN_PAGES:
        _assert_clean_wording(client.get(path).get_data(as_text=True), path)


def _assert_clean_wording(html, path):
    text = _visible_text(html).lower()
    for phrase in BANNED_PHRASES:
        assert not re.search(r'\b%s\b' % re.escape(phrase), text), (path, phrase)
    assert '!' not in _visible_text(html), path
    assert not re.search('[\U0001F300-\U0001FAFF\u2600-\u27BF]', _visible_text(html)), path


def test_kept_pages_do_not_link_to_removed_addresses(client):
    register_user(client, 'links5@example.com', 'Password123!', 'Links Student')
    client.post('/app/start', data=START_FORM)
    pages = KEPT_SIGNED_IN_PAGES + ['/app/plan']
    for path in pages:
        html = client.get(path).get_data(as_text=True)
        targets = re.findall(r'(?:href|action)="([^"#]*)"', html)
        for target in targets:
            for removed in REMOVED_PATHS:
                assert not target.startswith(removed), (path, target)


# ---------- Motion and colour rules ----------

def _css():
    return (ROOT / 'static' / 'css' / 'app.css').read_text(encoding='utf-8')


def test_animation_only_in_home_resume(app):
    """Section E: animation only on the home resume (and the progress bar, which only uses a transition)."""
    css = _css()
    # Every rule that sets an animation must sit under the home resume (.desk).
    for match in re.finditer(r'animation\s*:', css):
        open_brace = css.rfind('{', 0, match.start())
        prev_close = css.rfind('}', 0, open_brace)
        selector = css[prev_close + 1:open_brace]
        if '@keyframes' in selector:
            continue
        assert '.desk' in selector, selector.strip()
    assert 'riseIn' not in css
    assert 'is-enhanced' not in css


def test_no_raw_colours_below_the_token_block():
    css = _css()
    token_end = css.index('/* =====', css.index(':root'))
    below = css[token_end:]
    assert not re.search(r'#[0-9a-fA-F]{3,8}\b', below)
    assert not re.search(r'\b(rgb|rgba|hsl|hsla)\(', below)
    for path in (ROOT / 'templates').rglob('*.html'):
        text = path.read_text(encoding='utf-8')
        assert not re.search(r'#[0-9a-fA-F]{6}\b|\b(rgb|rgba|hsl|hsla)\(', text), path.name


def test_no_unsafe_html_helpers_in_templates():
    for path in (ROOT / 'templates').rglob('*.html'):
        text = path.read_text(encoding='utf-8')
        assert '|safe' not in text, path.name
    for path in (ROOT / 'static' / 'js').rglob('*.js'):
        code = path.read_text(encoding='utf-8')
        code = re.sub(r'/\*.*?\*/', ' ', code, flags=re.S)  # comments may mention innerHTML
        code = re.sub(r'//[^\n]*', ' ', code)
        assert not re.search(r'\.innerHTML\s*\+?=|insertAdjacentHTML|outerHTML\s*=|document\.write', code), path.name
    for path in (ROOT / 'templates').rglob('*.html'):
        code = re.sub(r'<script\b.*?</script>', lambda m: re.sub(r'//[^\n]*', ' ', m.group(0)), path.read_text(encoding='utf-8'), flags=re.S)
        assert not re.search(r'\.innerHTML\s*\+?=|insertAdjacentHTML|outerHTML\s*=|document\.write', code), path.name
