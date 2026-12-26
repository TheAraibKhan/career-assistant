"""Career guide rules (Section B).

Pure functions only: no database and no Flask here, so every rule can be
tested on its own. services/plan_service.py loads the data and calls these.
"""
import re

from services.catalog import build_idea, role_skills, all_skills, skill_aliases

GAP_LIMIT = 3
TASKS_PER_GAP = 3

# Stage labels in the order the guide moves through them.
STAGES = ['start', 'gaps', 'plan', 'progress']
STAGE_LABELS = {'start': 'Start', 'gaps': 'Gaps', 'plan': 'Plan', 'progress': 'Progress'}


def slugify(text):
    """Lower-case text with dashes between words: 'HTML and CSS' -> 'html-and-css'."""
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')


def task_code(skill, step):
    """Code for one task. Saving again never makes a second copy of the same task."""
    return f'{slugify(skill)}-{step}'


def tasks_for_skill(skill):
    """The three tasks for one skill gap, in order."""
    idea = build_idea(skill)
    titles = [
        f'Learn the basics of {skill}',
        f'Build {idea}',
        f'Add {skill} to your resume with one result',
    ]
    return [
        {'code': task_code(skill, step), 'skill': skill, 'step': step, 'title': title}
        for step, title in enumerate(titles, start=1)
    ]


def resume_mentions(resume_text, skills):
    """Skills named in the resume (canonical name or alias). Whole words, case-insensitive."""
    text = resume_text or ''
    found = []
    for skill in skills:
        terms = [skill] + [a for a in skill_aliases(skill) if a.lower() != skill.lower()]
        for term in terms:
            pattern = r'(?<!\w)' + re.escape(term) + r'(?!\w)'
            if re.search(pattern, text, re.IGNORECASE):
                found.append(skill)
                break
    return found


def skills_with_all_tasks_done(task_rows):
    """Skills whose three tasks are all marked done.

    task_rows: dicts with 'skill' and 'done' keys.
    """
    totals = {}
    for row in task_rows:
        total, done = totals.get(row['skill'], (0, 0))
        totals[row['skill']] = (total + 1, done + (1 if row['done'] else 0))
    return {
        skill for skill, (total, done) in totals.items()
        if total == TASKS_PER_GAP and done == TASKS_PER_GAP
    }


def skills_you_have(ticked, resume_text, done_skills):
    """Skills you have = ticked on Start, or named in the latest resume, or all tasks done.

    Returns a list with no repeats. Ticked skills come first, then resume
    mentions, then finished skills.
    """
    named = resume_mentions(resume_text, all_skills())
    have = []
    for skill in list(ticked or []) + named + sorted(done_skills or []):
        if skill not in have:
            have.append(skill)
    return have


def gaps_for_role(role_id, have):
    """Role skills you do not have yet, in role order, first three only."""
    have_set = set(have or [])
    missing = [skill for skill in role_skills(role_id) if skill not in have_set]
    return missing[:GAP_LIMIT]


def this_week_count(hours_per_week):
    """How many unfinished tasks to show this week: 2, 3 or 5."""
    if hours_per_week < 5:
        return 2
    if hours_per_week <= 10:
        return 3
    return 5


def this_week(unfinished_tasks, hours_per_week):
    """The first unfinished tasks, up to the weekly limit."""
    return list(unfinished_tasks)[:this_week_count(hours_per_week)]


def next_step(has_profile, has_resume, gap_list, finished_count, unfinished_count, next_task_title=''):
    """Pick the stage and the next step. Checked in this order.

    Returns a dict with: stage, title, button, target.
    'target' names the page the button opens. The template turns it into a URL.
    """
    if not has_profile:
        return {
            'stage': 'start',
            'title': 'Choose the job you are aiming for.',
            'button': 'Choose a role',
            'target': 'onboarding',
        }
    if not has_resume:
        return {
            'stage': 'start',
            'title': 'Add your resume so we can see what you already mention.',
            'button': 'Check my resume',
            'target': 'resume',
        }
    if finished_count == 0 and gap_list:
        if len(gap_list) >= GAP_LIMIT:
            title = 'These are the three skills to work on first.'
        else:
            title = 'These are the skills to work on first.'
        return {
            'stage': 'gaps',
            'title': title,
            'button': 'See my gaps',
            'target': 'gaps',
        }
    if unfinished_count:
        return {
            'stage': 'plan',
            'title': next_task_title,
            'button': 'Open my plan',
            'target': 'plan',
        }
    return {
        'stage': 'progress',
        'title': 'Your tasks are finished. Check your updated resume.',
        'button': 'Check again',
        'target': 'resume',
    }
