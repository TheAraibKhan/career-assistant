"""Compare the skills named in a job advert with the skills named in a resume.

Plain word matching against a fixed list. It cannot tell how well someone knows a skill.
"""
import re

from services.catalog import all_skills

# Other ways a skill is written.
ALIASES = {
    'REST APIs': ['rest api', 'restful', 'rest apis'],
    'HTML and CSS': ['html', 'css'],
    'JavaScript': ['js'],
    'CI/CD': ['ci cd', 'continuous integration', 'github actions', 'jenkins'],
    'Data visualisation': ['data visualization', 'dashboards'],
    'Testing': ['unit tests', 'unit testing', 'pytest'],
    'Test automation': ['automated testing', 'selenium', 'playwright'],
    'Deployment': ['deploy', 'deploying'],
}

# Skills that job adverts often name but the roles here do not list.
EXTRA_SKILLS = [
    'Java', 'C++', 'TypeScript', 'Node.js', 'Django', 'Flask', 'MongoDB', 'PostgreSQL', 'MySQL',
    'AWS', 'Azure', 'Kubernetes', 'Power BI', 'Tableau', 'Figma', 'Communication', 'Teamwork',
]


def find_skills(text):
    """Skills from the list that the text names, as whole words."""
    found = []
    for skill in all_skills() + EXTRA_SKILLS:
        for term in [skill, *ALIASES.get(skill, [])]:
            if re.search(r'(?<![\w+])%s(?![\w+])' % re.escape(term), text or '', re.IGNORECASE):
                found.append(skill)
                break
    return found


def compare(job_text, resume_text):
    """Which of the advert's skills the resume names, and which it does not."""
    wanted = find_skills(job_text)
    have = set(find_skills(resume_text))
    return {
        'wanted': wanted,
        'matched': [s for s in wanted if s in have],
        'missing': [s for s in wanted if s not in have],
    }
