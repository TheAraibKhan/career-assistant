"""End-to-end backend, security, data-integrity, and route tests."""
import io
import json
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


def test_public_pages_and_headers(client):
    for path in ['/', '/how-it-works', '/pricing', '/privacy', '/terms', '/contact', '/auth/login', '/auth/register', '/admin/login']:
        resp = client.get(path)
        assert resp.status_code == 200, f"GET {path} returned {resp.status_code}"
        assert 'no-store' in resp.headers.get('Cache-Control', '')

    # Static assets should be cacheable (not forced no-store)
    css_resp = client.get('/static/css/app.css')
    assert css_resp.status_code == 200
    assert 'max-age' in css_resp.headers.get('Cache-Control', '')

    # Anonymous visit must NOT fabricate a session user_id
    with client.session_transaction() as sess:
        assert 'user_id' not in sess

    # Legacy API regression: /api/career-options must not 500
    co = client.get('/api/career-options')
    assert co.status_code == 200
    assert co.get_json()['success'] is True
    assert len(co.get_json()['options']) >= 4

    rs = client.get('/api/role-skills/Backend Engineer')
    assert rs.status_code == 200
    assert 'Python' in rs.get_json()['required_skills']


def test_404_and_contact_submission(client):
    assert client.get('/does-not-exist').status_code == 404
    r = client.get('/api/does-not-exist')
    assert r.status_code == 404
    assert r.get_json()['success'] is False

    # Contact submission persists cleanly
    bad = client.post('/contact/submit', json={'name': 'A', 'email': 'bad', 'subject': 'x', 'message': 'short'})
    assert bad.status_code == 400
    ok = client.post('/contact/submit', json={
        'name': 'Neha Verma',
        'email': 'neha@example.com',
        'subject': 'Question about Resume Lab',
        'message': 'Does Resume Lab support DOCX files exported from Google Docs?'
    })
    assert ok.status_code == 200
    assert ok.get_json()['success'] is True


def test_auth_guards_and_registration_validation(client):
    # Unauthenticated access redirects to login (or 401 for API)
    for protected in ['/app', '/app/roadmap', '/app/resume-lab', '/app/resume-builder', '/app/insights', '/guidance', '/guidance/resume-evolution', '/features/target-role', '/auth/profile']:
        resp = client.get(protected)
        assert resp.status_code == 302
        assert '/auth/login' in resp.headers['Location']

    assert client.get('/api/profile').status_code == 401
    assert client.get('/admin/dashboard').status_code == 302

    # Weak password rejected
    bad = register_user(client, password='123')
    assert bad.status_code == 200
    assert b'at least 8 characters' in bad.data


def test_full_user_workspace_and_data_isolation(app, client):
    # Register User A
    res = register_user(client, 'usera@example.com', 'Password123!', 'User Alpha')
    assert res.status_code == 302

    # Verify all authenticated workspace & guidance pages return 200
    pages = [
        '/app', '/app/onboarding', '/app/roadmap', '/app/journey', '/app/projects',
        '/app/resume-lab', '/app/resume-builder', '/app/insights',
        '/guidance', '/guidance/onboarding', '/guidance/gaps',
        '/guidance/learning-path', '/guidance/actions', '/guidance/resume-evolution',
        '/features/launch', '/features/target-role', '/features/skill-gap',
        '/features/resume-health', '/features/career-confidence',
        '/features/career-timeline', '/features/weekly-checkin',
        '/features/decision-support', '/features/application-readiness',
        '/auth/profile',
    ]
    for p in pages:
        r = client.get(p)
        assert r.status_code == 200, f"GET {p} failed with {r.status_code}"

    # Save profile onboarding
    ob = client.post('/app/onboarding', data={
        'phase': 'college',
        'skills': 'Python, SQL, Git, Flask',
        'interests': ['Tech', 'Data & Analytics'],
        'goals': ['Land full-time role'],
        'daily_time': '2',
    })
    assert ob.status_code == 200 and ob.get_json()['success'] is True

    # Run Resume Lab text analysis — MUST NOT wipe existing profile skills!
    rl = client.post('/app/resume-lab/analyze-text', data={
        'resume_text': SAMPLE_RESUME,
        'target_role': 'Backend Engineer',
    })
    assert rl.status_code == 200
    rl_json = rl.get_json()
    assert rl_json['success'] is True
    assert 0 <= rl_json['result']['ats_score'] <= 100
    assert rl_json['result']['saved_to_profile'] is True

    prof_after_rl = client.get('/api/profile').get_json()['profile']
    assert 'Python' in prof_after_rl['profile']['skills']
    assert 'Flask' in prof_after_rl['profile']['skills']

    # File upload analysis (TXT)
    up = client.post('/app/resume-lab/analyze', data={
        'resume': (io.BytesIO(SAMPLE_RESUME.encode('utf-8')), 'aarav_resume.txt'),
        'target_role': 'Backend Engineer',
    }, content_type='multipart/form-data')
    assert up.status_code == 200 and up.get_json()['success'] is True

    # Resume Builder: XSS escaping, invalid GPA rejection, draft save, valid PDF export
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

    # Task complete regression test (was crashing on sqlite3.Row.get() & double XP)
    t1 = client.post('/api/task-complete', json={'task_key': 'test_task_1', 'task_title': 'Finish SQL joins'}).get_json()
    assert t1['success'] is True and t1.get('xp_earned') == 30
    xp_after_1 = t1['stats']['total_xp']
    t2 = client.post('/api/task-complete', json={'task_key': 'test_task_1', 'task_title': 'Finish SQL joins'}).get_json()
    assert t2['success'] is True and t2.get('already_completed') is True
    assert t2['stats']['total_xp'] == xp_after_1  # no double XP!

    # Persistent roadmap, journey, project toggles
    assert client.post('/api/roadmap-step/toggle', json={'step_key': 's1', 'title': 'Git basics'}).get_json()['completed'] is True
    assert client.post('/api/journey/toggle', json={'phase': 'foundation', 'milestone_index': 0, 'title': 'Pick role'}).get_json()['completed'] is True
    assert client.post('/api/project/toggle', json={'project_id': 'capstone-core', 'step_index': 0, 'total_steps': 4}).get_json()['status'] == 'in_progress'

    # Grounded Career Advisor chat
    adv = client.post('/api/mentor/ask', json={'question': 'How can I improve my ATS score?'}).get_json()
    assert adv['success'] is True
    assert 'User Alpha' in adv['response'] or 'ATS' in adv['response']

    # Guidance onboarding & action completion persistence
    g_onb = client.post('/guidance/onboarding', data={
        'education_level': 'bachelors',
        'experience_level': 'beginner',
        'career_goals': 'Backend Engineer',
        'current_skills': 'Python, SQL',
        'interests': ['tech'],
        'available_hours_per_week': '12',
        'target_timeline_months': '6',
    })
    assert g_onb.status_code == 302
    acts = client.get('/guidance/api/actions').get_json()['actions']['today']
    assert len(acts) >= 1
    first_aid = acts[0]['id']
    comp = client.post('/guidance/api/actions/complete', json={'action_id': first_aid}).get_json()
    assert comp['success'] is True

    # Application readiness & weekly check-in persistence
    ar = client.post('/features/application-readiness', data={'target_role': 'Backend Engineer', 'job_description': 'Python SQL Docker REST APIs'})
    assert ar.status_code == 200 and b'Match for Backend Engineer' in ar.data

    wc = client.post('/features/weekly-checkin', data={'areas_of_progress': 'Built API', 'challenges': 'Time', 'actions_planned': 'Deploy', 'confidence_rating': '4'}, follow_redirects=True)
    assert wc.status_code == 200 and b'Built API' in wc.data

    # Profile update actually persists fields
    client.post('/auth/profile', data={'action': 'update_profile', 'full_name': 'User Alpha Updated', 'bio': 'CS Senior', 'career_interest': 'Backend Engineer', 'experience_level': 'intermediate'})
    assert b'User Alpha Updated' in client.get('/auth/profile').data

    # GDPR Export does not leak password_hash
    exp = client.get('/api/user/export-data')
    assert exp.status_code == 200
    exp_text = exp.data.decode('utf-8')
    assert 'password_hash' not in exp_text
    assert 'User Alpha Updated' in exp_text

    # Admin session isolation: signing into admin must NOT log out user session
    client.post('/admin/login', data={'username': 'admin', 'password': 'TestAdminPass123!'})
    assert client.get('/admin/dashboard').status_code == 200
    assert client.get('/app').status_code == 200  # user still signed in!

    # Additional workspace, guidance, user, and legacy API endpoints
    assert client.get('/api/roadmap').get_json()['success'] is True
    assert client.get('/api/insights').get_json()['success'] is True
    assert client.get('/api/mentor/history').get_json()['success'] is True
    assert client.get('/api/user/onboarding-progress').get_json()['success'] is True
    assert client.get('/api/user/preferences').get_json()['success'] is True
    assert client.post('/api/user/preferences', json={'learning_pace': 'intensive', 'show_tips': False}).get_json()['success'] is True
    assert client.get('/api/user/consent').get_json()['success'] is True
    assert client.post('/api/user/consent', json={'consents': {'privacy_policy': True, 'analytics': False}}).get_json()['success'] is True
    assert client.get('/guidance/api/gaps').get_json()['success'] is True
    assert client.get('/guidance/api/learning-path').get_json()['success'] is True

    # Feature persistence: target-role, skill-gap, career-timeline, decision-support
    tr = client.post('/features/target-role', data={'role_id': 'backend-engineer'}, follow_redirects=True)
    assert tr.status_code == 200 and b'Backend Software Engineer' in tr.data
    sg = client.post('/features/skill-gap', data={'action': 'recalculate'}, follow_redirects=True)
    assert sg.status_code == 200
    tl = client.post('/features/career-timeline', data={'target_role': 'Backend Software Engineer', 'current_level': 'intermediate', 'timeline_months': '4'}, follow_redirects=True)
    assert tl.status_code == 200 and b'4-month plan' in tl.data
    ds = client.post('/features/decision-support', data={'decision_context': 'Project vs Course', 'question': 'Should I build an API project or take another video course?', 'option_a': 'Build API', 'option_b': 'Video course'})
    assert ds.status_code == 200 and b'Recommendation' in ds.data

    # Legacy /api/analyze-resume works cleanly and does NOT fake user_id for guests
    legacy = client.post('/api/analyze-resume', data={'resume_text': SAMPLE_RESUME})
    assert legacy.status_code == 200 and legacy.get_json()['success'] is True

    # Password change & re-login flow
    pw_ch = client.post('/auth/profile', data={
        'action': 'change_password',
        'current_password': 'Password123!',
        'new_password': 'NewPassword456!',
        'confirm_password': 'NewPassword456!',
    }, follow_redirects=True)
    assert pw_ch.status_code == 200 and b'Password updated successfully' in pw_ch.data

    # Logout user & sign back in with new password
    client.get('/auth/logout')
    relogin = client.post('/auth/login', data={'email': 'usera@example.com', 'password': 'NewPassword456!'}, follow_redirects=False)
    assert relogin.status_code == 302
    client.get('/auth/logout')

    # DOCX upload parsing test via Resume Lab
    import docx
    doc = docx.Document()
    doc.add_paragraph('Meera Nair | meera@example.com')
    doc.add_paragraph('EXPERIENCE: Built REST APIs in Python and SQL reducing query latency by 40%.')
    doc.add_paragraph('EDUCATION: B.Tech Computer Science 2026')
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    register_user(client, 'meera@example.com', 'Password123!', 'Meera Nair')
    docx_resp = client.post('/app/resume-lab/analyze', data={
        'resume': (buf, 'meera_resume.docx'),
        'target_role': 'Backend Engineer',
    }, content_type='multipart/form-data')
    assert docx_resp.status_code == 200 and docx_resp.get_json()['success'] is True
    assert docx_resp.get_json()['result']['ats_score'] > 0
    client.get('/auth/logout')

    # Register User B -> verify User B has zero leakage of User A's drafts/activity
    register_user(client, 'userb@example.com', 'Password123!', 'User Beta')
    b_prof = client.get('/api/profile').get_json()['profile']
    assert b_prof['user']['full_name'] == 'User Beta'
    assert b_prof['stats']['total_xp'] == 0
    assert 'Flask' not in b_prof['profile']['skills']

    # User B GDPR delete account removes access cleanly
    del_r = client.post('/api/user/delete-account', json={'confirm': 'DELETE'})
    assert del_r.status_code == 200 and del_r.get_json()['success'] is True
    assert client.get('/app').status_code == 302


def test_guest_feedback_and_saas_endpoints(client):
    # Guest feedback works (user_id nullable)
    fb = client.post('/api/user/feedback', json={'feedback_text': 'Very clean Resume Lab!', 'rating': 5, 'feature': 'resume-lab'})
    assert fb.status_code == 200 and fb.get_json()['success'] is True

    # Tiers endpoint works publicly; usage requires auth
    assert client.get('/api/saas/tiers').status_code == 200
    assert client.get('/api/saas/usage').status_code == 401

    # Legacy /api/analyze-resume as guest must NOT fabricate session['user_id']
    guest_an = client.post('/api/analyze-resume', data={'resume_text': SAMPLE_RESUME})
    assert guest_an.status_code == 200 and guest_an.get_json()['user_id'] is None
    with client.session_transaction() as sess:
        assert 'user_id' not in sess

    register_user(client, 'saas@example.com', 'Password123!', 'SaaS User')
    assert client.get('/api/saas/usage').status_code == 200
    up = client.post('/api/saas/upgrade', json={'tier': 'pro'}).get_json()
    assert up['success'] is True and up['subscription']['tier'] == 'pro'

    # Admin wrong password rejected; admin logout does NOT log out regular user
    bad_admin = client.post('/admin/login', data={'username': 'admin', 'password': 'wrong'})
    assert bad_admin.status_code == 200 and b'Invalid admin credentials' in bad_admin.data
    ok_admin = client.post('/admin/login', data={'username': 'admin', 'password': 'TestAdminPass123!'})
    assert ok_admin.status_code == 302
    assert client.get('/admin/dashboard').status_code == 200
    client.get('/admin/logout')
    assert client.get('/admin/dashboard').status_code == 302
    assert client.get('/app').status_code == 200  # user session unaffected!
