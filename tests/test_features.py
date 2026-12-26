"""Checks for the score rules, job match, extra roles and progress page."""
from services import catalog, job_match
from services.ats_scorer import score_ats
from tests.conftest import register_user

RESUME = """Asha Rao
asha@example.com
Summary
Backend student who builds web services.
Experience
- Built an events site used by 200 students.
- Reduced load time by 30 percent.
Education
B.Tech Computer Science
Skills
Python, SQL, Git"""


def points(text):
    return {p['key']: p['points'] for p in score_ats(text)['parts']}


def test_numbers_written_as_words_after_them_count():
    assert points(RESUME)['metrics'] == 10


def test_missing_things_get_no_points():
    assert score_ats('hello')['ats_score'] == 0
    assert points('I have no education, no skills, no experience and no summary.')['sections'] == 0


def test_repeated_filler_is_not_scored():
    assert score_ats(RESUME + '\n' + 'banana ' * 400)['ats_score'] == 0


def test_verbs_only_count_at_the_start_of_a_bullet():
    assert points('built led designed developed improved managed')['action_verbs'] == 0


def test_total_is_the_sum_of_parts_and_each_part_has_a_reason():
    result = score_ats(RESUME)
    assert result['ats_score'] == sum(p['points'] for p in result['parts'])
    assert all(p['reason'] for p in result['parts'])


def test_job_match_splits_named_and_missing_skills():
    result = job_match.compare('We need Python, RESTful services and Docker.', 'I use Python.')
    assert result['matched'] == ['Python']
    assert result['missing'] == ['REST APIs', 'Docker']
    assert job_match.find_skills('JavaScript only') == ['JavaScript']


def test_every_skill_has_a_build_idea():
    assert len(catalog.ROLES) == 6
    assert all(catalog.build_idea(skill) for skill in catalog.all_skills())


def test_new_pages_need_sign_in(client):
    for path in ('/app/job-match', '/app/progress'):
        assert client.get(path).status_code == 302


def test_job_match_and_progress_pages(client):
    register_user(client, 'new@example.com', 'Password123!', 'New Student')
    assert 'Check your resume first' in client.get('/app/job-match').get_data(as_text=True)
    assert 'No finished tasks yet' in client.get('/app/progress').get_data(as_text=True)
    client.post('/app/start', data={'guide_role': 'devops-engineer', 'hours_per_week': '6'})
    client.post('/app/resume-lab/analyze-text', data={'resume_text': RESUME})
    page = client.post('/app/job-match', data={'job_text': 'Looking for Python and Docker skills for this role.'})
    assert 'names 1 of 2 skills' in page.get_data(as_text=True)
    client.get('/app/gaps')
    client.post('/app/plan/tasks/linux-1/toggle', data={'done': '1'})
    progress = client.get('/app/progress').get_data(as_text=True)
    assert 'Learn the basics of Linux' in progress
    assert str(score_ats(RESUME)['ats_score']) in progress
