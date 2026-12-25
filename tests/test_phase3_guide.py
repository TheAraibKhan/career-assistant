"""Phase 3 checks: Section A catalog, Section B rules, Section D wording.

One test per rule. The rule functions are pure, so most tests call them directly.
The service and page tests use a fresh temporary database (see conftest.py).
"""
import re

from database.db import get_db
from repositories import guide_repository as repo
from services import catalog, guide_rules, plan_service
from services.ats_scorer import score_ats
from services.accessibility import GDPRCompliance
from tests.conftest import register_user


EMAIL = 'guide@example.com'

BLANK_RESUME = (
    'Aarav Kumar\n'
    'aarav@example.com\n'
    'Summary\n'
    'Experience\n'
    '- Helped the team deliver work on time\n'
    'Education\n'
    'B.Tech, University\n'
)

SAMPLE_RESUME = (
    'Aarav Kumar\n'
    'aarav@example.com\n'
    '+91 9876543210\n'
    'Summary\n'
    'Experience\n'
    '- Built a Python script that cleaned 5000 rows\n'
    '- Improved reporting time by 30%\n'
    'Education\n'
    'B.Tech, University\n'
    'Skills\n'
    'Git, Python\n'
)


def _uid(app, email=EMAIL):
    with app.app_context():
        row = get_db().execute('SELECT id FROM users WHERE email = ?', (email,)).fetchone()
        return str(row['id'])


def _signed_in(client, app):
    register_user(client, EMAIL, 'Password123!', 'Guide Student')
    return _uid(app)


def _add_resume(app, uid, text=SAMPLE_RESUME, created_at='2026-12-24T10:00:00'):
    score = score_ats(text)['ats_score']
    with app.app_context():
        get_db().execute(
            '''INSERT INTO quick_analyses (user_id, resume_text, target_role, ats_score,
               overall_score, skills_found, recommendations, created_at)
               VALUES (?, ?, '', ?, ?, '[]', '[]', ?)''',
            (uid, text, score, score, created_at)
        )
        get_db().commit()
    return score


def _save_start(client, role='backend-developer', skills=(), hours='6'):
    data = {'guide_role': role, 'hours_per_week': hours, 'phase': 'college'}
    data['guide_skills'] = list(skills)
    return client.post('/app/onboarding', data=data)


def _snap(app, uid):
    with app.app_context():
        return plan_service.snapshot(uid)


def _task_rows(app, uid):
    with app.app_context():
        return repo.get_tasks(uid)


# ---------- Section A: catalog ----------

def test_catalog_lists_match_section_a():
    assert [r['name'] for r in catalog.ROLES] == [
        'Backend Developer', 'Frontend Developer', 'Data Analyst',
    ]
    assert catalog.role_skills('backend-developer') == [
        'Python', 'SQL', 'REST APIs', 'Git', 'Testing', 'Deployment']
    assert catalog.role_skills('frontend-developer') == [
        'HTML and CSS', 'JavaScript', 'Git', 'React', 'Accessibility', 'Testing']
    assert catalog.role_skills('data-analyst') == [
        'SQL', 'Excel', 'Python', 'Statistics', 'Data visualisation', 'Git']


def test_every_role_skill_has_a_build_idea():
    for skill in catalog.all_skills():
        assert catalog.build_idea(skill), skill
    assert catalog.build_idea('Python') == 'a script that cleans a CSV file'


def test_unknown_role_has_no_skills():
    assert catalog.role_skills('astronaut') == []
    assert catalog.get_role('astronaut') is None


# ---------- Section B: task titles and codes ----------

def test_three_tasks_per_gap_use_the_section_b_titles():
    tasks = guide_rules.tasks_for_skill('REST APIs')
    assert [t['title'] for t in tasks] == [
        'Learn the basics of REST APIs',
        'Build a to-do API with create, read, update and delete',
        'Add REST APIs to your resume with one result',
    ]


def test_task_code_is_skill_plus_step_and_stable():
    assert guide_rules.task_code('HTML and CSS', 2) == 'html-and-css-2'
    first = guide_rules.tasks_for_skill('Git')
    second = guide_rules.tasks_for_skill('Git')
    assert [t['code'] for t in first] == [t['code'] for t in second]


# ---------- Section B: skills you have ----------

def test_resume_mention_is_whole_word_and_case_insensitive():
    text = 'Used GIT daily. Worked on a digital product. PostgreSQL and sql server.'
    assert guide_rules.resume_mentions(text, ['Git']) == ['Git']
    assert guide_rules.resume_mentions(text, ['SQL']) == ['SQL']
    assert guide_rules.resume_mentions('Github profile', ['Git']) == []
    assert guide_rules.resume_mentions('digital', ['Git']) == []


def test_skills_you_have_is_ticked_plus_resume_plus_finished():
    done = guide_rules.skills_with_all_tasks_done([
        {'skill': 'Excel', 'done': True}, {'skill': 'Excel', 'done': True},
        {'skill': 'Excel', 'done': True},
        {'skill': 'SQL', 'done': True}, {'skill': 'SQL', 'done': False},
        {'skill': 'SQL', 'done': True},
    ])
    assert done == {'Excel'}
    have = guide_rules.skills_you_have(['Python'], 'I know Git', done)
    assert have == ['Python', 'Git', 'Excel']


# ---------- Section B: gaps ----------

def test_gaps_are_role_order_minus_have_first_three():
    have = ['SQL', 'Git']
    assert guide_rules.gaps_for_role('backend-developer', have) == [
        'Python', 'REST APIs', 'Testing']


def test_gaps_empty_when_every_role_skill_is_had():
    have = catalog.role_skills('data-analyst')
    assert guide_rules.gaps_for_role('data-analyst', have) == []


# ---------- Section B: this week ----------

def test_this_week_count_by_hours():
    assert guide_rules.this_week_count(4) == 2
    assert guide_rules.this_week_count(5) == 3
    assert guide_rules.this_week_count(10) == 3
    assert guide_rules.this_week_count(11) == 5
    assert guide_rules.this_week(['a', 'b', 'c', 'd', 'e', 'f'], 11) == ['a', 'b', 'c', 'd', 'e']


# ---------- Section B: stage and next action ----------

def test_next_step_checked_in_order():
    gaps = ['Python']
    assert guide_rules.next_step(False, False, gaps, 0, 0)['button'] == 'Choose a role'
    assert guide_rules.next_step(True, False, gaps, 0, 0)['button'] == 'Check my resume'
    assert guide_rules.next_step(True, True, gaps, 0, 0)['button'] == 'See my gaps'
    assert guide_rules.next_step(True, True, gaps, 1, 4)['stage'] == 'plan'
    assert guide_rules.next_step(True, True, [], 0, 0)['stage'] == 'progress'


def test_next_step_wording_matches_section_d():
    step = guide_rules.next_step(False, False, [], 0, 0)
    assert step['title'] == 'Choose the job you are aiming for.'
    step = guide_rules.next_step(True, False, [], 0, 0)
    assert step['title'] == 'Add your resume so we can see what you already mention.'
    step = guide_rules.next_step(True, True, ['a', 'b', 'c'], 0, 3)
    assert step['title'] == 'These are the three skills to work on first.'
    step = guide_rules.next_step(True, True, [], 3, 0)
    assert step['title'] == 'Your tasks are finished. Check your updated resume.'
    assert step['button'] == 'Check again'


# ---------- Section B: saving the profile ----------

def test_saving_start_twice_does_not_duplicate_tasks(client, app):
    uid = _signed_in(client, app)
    _add_resume(app, uid)
    _save_start(client, skills=['Git'])
    _save_start(client, skills=['Git'])
    client.get('/app/gaps')
    codes = [t['code'] for t in _task_rows(app, uid)]
    assert len(codes) == len(set(codes)) == 9


def test_profile_change_removes_unfinished_but_keeps_finished(client, app):
    uid = _signed_in(client, app)
    _add_resume(app, uid, text=BLANK_RESUME)
    _save_start(client, role='backend-developer')
    client.get('/app/gaps')
    client.post('/app/plan/tasks/python-1/toggle', data={'done': '1'})
    assert 'rest-apis-1' in {t['code'] for t in _task_rows(app, uid)}

    _save_start(client, role='data-analyst')
    after = {t['code']: t for t in _task_rows(app, uid)}
    assert after['python-1']['done'] is True          # finished: kept
    assert 'rest-apis-1' not in after                  # unfinished and no longer a gap: removed

    client.get('/app/gaps')
    codes = {t['code'] for t in _task_rows(app, uid)}
    assert 'sql-1' in codes and 'excel-1' in codes     # new gaps for the data analyst role


def test_visiting_gaps_creates_tasks(client, app):
    uid = _signed_in(client, app)
    _add_resume(app, uid)
    _save_start(client, role='backend-developer', skills=['Git'])
    assert _task_rows(app, uid) == []
    response = client.get('/app/gaps')
    assert response.status_code == 200
    # Git (ticked) and Python (in the resume) are not gaps. The first three gaps are SQL, REST APIs, Testing.
    codes = [t['code'] for t in _task_rows(app, uid)]
    assert codes == [
        'sql-1', 'sql-2', 'sql-3',
        'rest-apis-1', 'rest-apis-2', 'rest-apis-3',
        'testing-1', 'testing-2', 'testing-3',
    ]


def test_finishing_three_tasks_marks_skill_as_had(client, app):
    uid = _signed_in(client, app)
    _add_resume(app, uid, text=BLANK_RESUME)
    _save_start(client, role='backend-developer')
    client.get('/app/gaps')
    assert 'Python' not in _snap(app, uid)['have']
    for step in (1, 2):
        client.post('/app/plan/tasks/python-%d/toggle' % step, data={'done': '1'})
    assert 'Python' not in _snap(app, uid)['have']   # two of three is not enough
    client.post('/app/plan/tasks/python-3/toggle', data={'done': '1'})
    snap = _snap(app, uid)
    assert 'Python' in snap['have']
    assert 'Python' not in [g['skill'] for g in snap['gaps']]


def test_tick_is_private_to_each_user(client, app):
    uid_a = _signed_in(client, app)
    _add_resume(app, uid_a)
    _save_start(client, role='backend-developer')
    client.get('/app/gaps')
    client.get('/auth/logout')
    register_user(client, 'other@example.com', 'Password123!', 'Other Student')
    uid_b = _uid(app, 'other@example.com')
    assert uid_b != uid_a
    client.post('/app/plan/tasks/python-1/toggle', data={'done': '1'})
    assert all(not t['done'] for t in _task_rows(app, uid_a))


# ---------- Section B: progress and score ----------

def test_progress_counts_done_of_total(client, app):
    uid = _signed_in(client, app)
    _add_resume(app, uid)
    _save_start(client, role='backend-developer')
    client.get('/app/gaps')
    client.post('/app/plan/tasks/sql-1/toggle', data={'done': '1'})
    snap = _snap(app, uid)
    assert snap['done_count'] == 1
    assert snap['total_count'] == 9


def test_score_parts_add_up_to_the_stored_score(client, app):
    uid = _signed_in(client, app)
    score = _add_resume(app, uid)
    _save_start(client, role='backend-developer')
    snap = _snap(app, uid)
    assert snap['score_total'] == score
    assert sum(p['points'] for p in snap['score_parts']) == score
    assert sum(p['max'] for p in snap['score_parts']) == 100


def test_last_five_scores_only(client, app):
    uid = _signed_in(client, app)
    for day in range(1, 8):
        _add_resume(app, uid, created_at=f'2026-12-{day:02d}T10:00:00')
    with app.app_context():
        scores = repo.get_recent_scores(uid, 5)
    assert len(scores) == 5


# ---------- Storage, deletion and privacy ----------

def test_account_deletion_removes_guide_rows(client, app):
    uid = _signed_in(client, app)
    _add_resume(app, uid)
    _save_start(client, role='backend-developer')
    client.get('/app/gaps')
    with app.app_context():
        GDPRCompliance.delete_user_data(uid)
        profile = get_db().execute('SELECT 1 FROM guide_profiles WHERE user_id = ?', (uid,)).fetchone()
        tasks = get_db().execute('SELECT 1 FROM guide_tasks WHERE user_id = ?', (uid,)).fetchone()
    assert profile is None
    assert tasks is None


# ---------- Section D and E: pages ----------

BANNED = ['unlock', 'elevate', 'empower', 'seamless', 'supercharge', 'journey-changing',
          'ai-powered', 'smart insights', 'next level', 'your desk', "editor's report", 'xp', 'streak']


def _visible_text(html):
    text = re.sub(r'<script.*?</script>', ' ', html, flags=re.S)
    text = re.sub(r'<style.*?</style>', ' ', text, flags=re.S)
    text = re.sub(r'<[^>]+>', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()


def test_dashboard_shows_stage_bar_and_next_step(client, app):
    _signed_in(client, app)
    html = client.get('/app').get_data(as_text=True)
    assert '<h1>Your next step</h1>' in html
    assert 'class="stage-bar"' in html
    assert 'Choose the job you are aiming for.' in html
    assert '>Choose a role<' in html


def test_dashboard_order_is_stage_next_week_progress(client, app):
    uid = _signed_in(client, app)
    _add_resume(app, uid)
    _save_start(client, role='backend-developer')
    client.get('/app/gaps')
    html = client.get('/app').get_data(as_text=True)
    stage = html.index('class="stage-bar"')
    nxt = html.index('class="guide-card guide-next"')
    week = html.index('id="week-heading"')
    progress = html.index('id="progress-heading"')
    assert stage < nxt < week < progress


def test_gaps_page_says_mention_is_not_proof(client, app):
    uid = _signed_in(client, app)
    _add_resume(app, uid)
    _save_start(client, role='backend-developer', skills=['Git'])
    html = client.get('/app/gaps').get_data(as_text=True)
    assert 'A skill named in your resume is a mention, not proof that you can use it.' in html


def test_guide_pages_use_no_banned_words_or_exclamation_marks(client, app):
    uid = _signed_in(client, app)
    _add_resume(app, uid)
    _save_start(client, role='backend-developer')
    for path in ('/app', '/app/gaps', '/app/plan', '/app/onboarding'):
        text = _visible_text(client.get(path).get_data(as_text=True)).lower()
        for word in BANNED:
            assert not re.search(r'(?<!\w)' + re.escape(word) + r'(?!\w)', text), (path, word)
        assert '!' not in text, path


def test_empty_plan_uses_section_d_wording(client, app):
    _signed_in(client, app)
    html = client.get('/app/plan').get_data(as_text=True)
    assert 'Choose the job you are aiming for.' in html
