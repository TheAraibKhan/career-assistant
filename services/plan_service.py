"""Career guide service: saves the profile, creates tasks and builds the page data.

Rules live in services/guide_rules.py. Job data lives in services/catalog.py.
SQL lives in repositories/guide_repository.py.
"""
from datetime import datetime, timezone

from repositories import guide_repository as repo
from services import catalog, guide_rules
from services.ats_scorer import score_ats

HOURS_MIN = 1
HOURS_MAX = 40


def _now():
    return datetime.now(timezone.utc).isoformat()


def validate_profile(role_id, skills, hours):
    """Check the Start form. Returns (role_id, clean_skills, hours). Raises ValueError."""
    if catalog.get_role(role_id) is None:
        raise ValueError('Choose one of the three jobs.')
    known = set(catalog.all_skills())
    clean_skills = []
    for skill in skills or []:
        if skill in known and skill not in clean_skills:
            clean_skills.append(skill)
    try:
        hours = int(hours)
    except (TypeError, ValueError):
        raise ValueError('Enter the hours you can study each week as a whole number.')
    if not HOURS_MIN <= hours <= HOURS_MAX:
        raise ValueError(f'Hours per week must be between {HOURS_MIN} and {HOURS_MAX}.')
    return role_id, clean_skills, hours


def _skills_you_have(profile, tasks, resume_text):
    done = guide_rules.skills_with_all_tasks_done(tasks)
    return guide_rules.skills_you_have(profile['skills'], resume_text, done)


def _latest_resume_text(uid):
    latest = repo.get_latest_resume(uid)
    return latest['resume_text'] if latest else ''


def save_profile(uid, role_id, skills, hours):
    """Save Start. Unfinished tasks that no longer apply are removed. Finished tasks stay."""
    role_id, skills, hours = validate_profile(role_id, skills, hours)
    repo.save_profile(uid, role_id, skills, hours, _now())
    sync_tasks(uid, create=False)


def sync_tasks(uid, create=True):
    """Remove unfinished tasks that no longer apply. If create is True, add tasks for the current gaps."""
    profile = repo.get_profile(uid)
    if profile is None:
        return
    tasks = repo.get_tasks(uid)
    have = _skills_you_have(profile, tasks, _latest_resume_text(uid))
    gap_list = guide_rules.gaps_for_role(profile['role'], have)
    wanted = [task for skill in gap_list for task in guide_rules.tasks_for_skill(skill)]
    repo.delete_unfinished_except(uid, [task['code'] for task in wanted])
    if create:
        now = _now()
        for task in wanted:
            repo.insert_task_if_missing(uid, task, now)


def set_task_done(uid, code, done):
    """Tick or un-tick one task. Returns False if the task does not belong to this user."""
    return repo.set_task_done(uid, code, bool(done), _now())


def _score_parts(latest):
    """Return cached score parts if stored, else compute from score_ats()."""
    if latest.get('score_parts'):
        return [dict(part) for part in latest['score_parts']]
    return [dict(part) for part in score_ats(latest.get('resume_text', '')).get('parts', [])]


def snapshot(uid):
    """Everything the guide pages need, read in one place."""
    profile = repo.get_profile(uid)
    latest = repo.get_latest_resume(uid)
    tasks = repo.get_tasks(uid)
    resume_text = latest['resume_text'] if latest else ''

    have = _skills_you_have(profile, tasks, resume_text) if profile else []
    gap_list = guide_rules.gaps_for_role(profile['role'], have) if profile else []

    finished = [t for t in tasks if t['done']]
    unfinished = [t for t in tasks if not t['done']]
    hours = profile['hours_per_week'] if profile else 0
    next_info = guide_rules.next_step(
        has_profile=profile is not None,
        has_resume=latest is not None,
        gap_list=gap_list,
        finished_count=len(finished),
        unfinished_count=len(unfinished),
        next_task_title=unfinished[0]['title'] if unfinished else '',
    )

    parts = _score_parts(latest) if latest else []
    role = catalog.get_role(profile['role']) if profile else None

    return {
        'has_profile': profile is not None,
        'has_resume': latest is not None,
        'role_id': profile['role'] if profile else '',
        'role_name': role['name'] if role else '',
        'hours_per_week': hours,
        'ticked_skills': profile['skills'] if profile else [],
        'have': have,
        'gaps': [
            {
                'skill': s,
                'build_idea': catalog.build_idea(s),
                'resource': catalog.learning_resource(s),
            }
            for s in gap_list
        ],
        'tasks': tasks,
        'done_count': len(finished),
        'total_count': len(tasks),
        'this_week': guide_rules.this_week(unfinished, hours) if profile else [],
        'scores': repo.get_recent_scores(uid, 5),
        'score_parts': parts,
        'score_total': latest['ats_score'] if latest else None,
        'next': next_info,
    }
