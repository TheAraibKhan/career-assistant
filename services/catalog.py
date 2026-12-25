"""Fixed career data (Section A).

Three roles. Skills are listed in order of importance.
Each skill has one build idea for a small project.
"""

ROLES = [
    {
        'id': 'backend-developer',
        'name': 'Backend Developer',
        'skills': ['Python', 'SQL', 'REST APIs', 'Git', 'Testing', 'Deployment'],
    },
    {
        'id': 'frontend-developer',
        'name': 'Frontend Developer',
        'skills': ['HTML and CSS', 'JavaScript', 'Git', 'React', 'Accessibility', 'Testing'],
    },
    {
        'id': 'data-analyst',
        'name': 'Data Analyst',
        'skills': ['SQL', 'Excel', 'Python', 'Statistics', 'Data visualisation', 'Git'],
    },
]

BUILD_IDEAS = {
    'Python': 'a script that cleans a CSV file',
    'SQL': 'a small library database with five queries',
    'REST APIs': 'a to-do API with create, read, update and delete',
    'Git': 'a public repository with a clear README',
    'Testing': 'five tests for one of your projects',
    'Deployment': 'one project online with a public link',
    'HTML and CSS': 'a responsive personal page',
    'JavaScript': 'a quiz that keeps score',
    'React': 'a searchable list of items',
    'Accessibility': 'a keyboard-friendly form',
    'Excel': 'a monthly budget with a pivot table',
    'Statistics': 'a short summary of a public dataset',
    'Data visualisation': 'a one-page dashboard of three charts',
}


def get_role(role_id):
    """Return the role dict for an id, or None."""
    for role in ROLES:
        if role['id'] == role_id:
            return role
    return None


def role_skills(role_id):
    """Return the ordered skill list for a role id (empty list if unknown)."""
    role = get_role(role_id)
    return list(role['skills']) if role else []


def build_idea(skill):
    """Return the build idea text for a skill (empty string if unknown)."""
    return BUILD_IDEAS.get(skill, '')


def all_skills():
    """Return every skill once, in the order it first appears across the roles."""
    seen = []
    for role in ROLES:
        for skill in role['skills']:
            if skill not in seen:
                seen.append(skill)
    return seen
