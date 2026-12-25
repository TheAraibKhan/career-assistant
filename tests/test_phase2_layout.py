"""Phase 2 checks: one layout, one menu, area tabs, and home wording."""
import re
from tests.conftest import register_user


SIGNED_IN_PAGES = [
    '/app', '/app/insights', '/features/weekly-checkin', '/features/decision-support',
    '/features/career-confidence', '/app/roadmap', '/app/journey', '/app/projects',
    '/guidance/actions', '/guidance/learning-path', '/features/career-timeline',
    '/features/skill-gap', '/features/target-role', '/app/resume-lab', '/app/resume-builder',
    '/features/resume-health', '/guidance/resume-evolution', '/features/application-readiness',
    '/auth/profile', '/app/onboarding', '/guidance/onboarding', '/guidance/gaps',
    '/features/launch',
]


def _signed_in(client):
    register_user(client, 'layout@example.com', 'Password123!', 'Layout Student')


def _menu_labels(html):
    block = re.search(r'<nav class="site-nav app-menu".*?</nav>', html, re.S)
    assert block, 'signed-in header must have one main menu'
    return re.findall(r'class="site-nav-link[^"]*"[^>]*>([^<]+)</a>|<button[^>]*>(Sign out)</button>', block.group(0))


def _tab_labels(html):
    nav = re.search(r'<nav class="area-tabs".*?</nav>', html, re.S)
    if not nav:
        return []
    return re.findall(r'<a href="[^"]+" class="area-tab[^"]*"[^>]*>([^<]+)</a>', nav.group(0))


def test_every_signed_in_page_uses_one_header_and_no_sidebar(client):
    _signed_in(client)
    for path in SIGNED_IN_PAGES:
        resp = client.get(path)
        assert resp.status_code == 200, f'{path} returned {resp.status_code}'
        html = resp.get_data(as_text=True)
        assert html.count('class="site-header app-header"') == 1, path
        assert 'app-sidebar' not in html, path
        assert 'nav-section' not in html, path
        assert 'app-topbar' not in html, path
        assert 'id="app-menu-toggle"' in html, path


def test_menu_has_exactly_home_plan_resume_account_and_sign_out(client):
    _signed_in(client)
    html = client.get('/app').get_data(as_text=True)
    labels = [a or b for a, b in _menu_labels(html)]
    assert labels == ['Home', 'Plan', 'Resume', 'Account', 'Sign out']
    # Sign out must stay a POST form with a CSRF token
    assert 'action="/auth/logout" class="header-signout-form"' in html


def test_area_tabs_match_the_phase_2_lists(client):
    _signed_in(client)
    assert _tab_labels(client.get('/app').get_data(as_text=True)) == [
        'Dashboard', 'Insights', 'Weekly check-in', 'Decision support', 'Confidence',
    ]
    assert _tab_labels(client.get('/app/roadmap').get_data(as_text=True)) == [
        'Roadmap', '16-week journey', 'Action plan', 'Learning path', 'Timeline',
        'Projects', 'Skill gaps', 'Target role', 'Guidance',
    ]
    assert _tab_labels(client.get('/app/resume-lab').get_data(as_text=True)) == [
        'Check', 'Builder', 'Health', 'Evolution', 'Job match',
    ]
    assert _tab_labels(client.get('/auth/profile').get_data(as_text=True)) == []


def test_current_tab_and_menu_item_are_marked(client):
    _signed_in(client)
    plan = client.get('/app/journey').get_data(as_text=True)
    assert re.search(r'class="area-tab active"[^>]*aria-current="page">16-week journey<', plan)
    assert re.search(r'class="site-nav-link active"[^>]*aria-current="page">Plan<', plan)
    resume = client.get('/app/resume-builder').get_data(as_text=True)
    assert re.search(r'class="area-tab active"[^>]*aria-current="page">Builder<', resume)


def test_menu_toggle_is_wired_to_the_menu(client):
    _signed_in(client)
    html = client.get('/app').get_data(as_text=True)
    assert 'aria-controls="app-menu"' in html
    assert 'id="app-menu"' in html


def test_dashboard_extends_shared_layout(client):
    _signed_in(client)
    html = client.get('/app').get_data(as_text=True)
    assert 'area-tabs' in html and 'app-menu' in html
    assert 'Your next step' in html


def test_guest_home_has_no_signed_in_menu_and_correct_footer(client):
    resp = client.get('/')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'app-menu' not in html
    assert 'Sign out' not in html
    assert 'Career Assistant: a study and job-readiness guide for students.' in html
    assert 'Know where you stand. Know what to do next.' in html


def test_resume_checker_wording_is_gone_from_home_and_footer(client):
    _signed_in(client)
    for path in ['/', '/app']:
        html = client.get(path).get_data(as_text=True)
        assert 'resume checker' not in html.lower(), path
