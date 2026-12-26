"""Fixed career data (Section A).

Three roles. Skills are listed in order of importance.
Each skill has a build idea, resume-matching aliases, and a free study resource.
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

# Synonyms, US/UK spellings, and common tool variants matched in resumes
SKILL_ALIASES = {
    'Python': ['python', 'python3', 'django', 'flask', 'fastapi', 'pandas'],
    'SQL': ['sql', 'postgresql', 'postgres', 'mysql', 'sqlite', 'mariadb', 'tsql', 'pl/sql'],
    'REST APIs': ['rest apis', 'rest api', 'restful', 'restful api', 'restful apis', 'openapi', 'swagger', 'json api'],
    'Git': ['git', 'github', 'gitlab', 'bitbucket', 'version control'],
    'Testing': ['testing', 'pytest', 'unittest', 'jest', 'vitest', 'cypress', 'playwright', 'unit tests', 'integration tests', 'tdd'],
    'Deployment': ['deployment', 'deploy', 'deployed', 'docker', 'ci/cd', 'github actions', 'render', 'vercel', 'heroku', 'aws', 'linux'],
    'HTML and CSS': ['html and css', 'html/css', 'html5', 'css3', 'html', 'css', 'tailwind', 'sass', 'scss'],
    'JavaScript': ['javascript', 'js', 'es6', 'typescript', 'node.js', 'nodejs'],
    'React': ['react', 'reactjs', 'react.js', 'next.js', 'nextjs'],
    'Accessibility': ['accessibility', 'a11y', 'wcag', 'aria', 'screen reader'],
    'Excel': ['excel', 'microsoft excel', 'google sheets', 'pivot table', 'pivot tables', 'vlookup', 'xlookup'],
    'Statistics': ['statistics', 'statistical', 'probability', 'regression', 'hypothesis testing', 'a/b testing'],
    'Data visualisation': [
        'data visualisation', 'data visualization', 'tableau', 'power bi', 'powerbi',
        'matplotlib', 'seaborn', 'plotly', 'looker', 'dashboards',
    ],
}

# Curated free study starting points for each skill
LEARNING_RESOURCES = {
    'Python': {'title': 'Official Python Tutorial', 'url': 'https://docs.python.org/3/tutorial/'},
    'SQL': {'title': 'SQLBolt Interactive Lessons', 'url': 'https://sqlbolt.com/'},
    'REST APIs': {'title': 'MDN HTTP & REST Overview', 'url': 'https://developer.mozilla.org/en-US/docs/Web/HTTP'},
    'Git': {'title': 'Pro Git Book (Free)', 'url': 'https://git-scm.com/book/en/v2'},
    'Testing': {'title': 'pytest Getting Started', 'url': 'https://docs.pytest.org/en/stable/getting-started.html'},
    'Deployment': {'title': 'Render & Docker Quickstart', 'url': 'https://docs.docker.com/get-started/'},
    'HTML and CSS': {'title': 'MDN Learn HTML & CSS', 'url': 'https://developer.mozilla.org/en-US/docs/Learn'},
    'JavaScript': {'title': 'JavaScript.info Guide', 'url': 'https://javascript.info/'},
    'React': {'title': 'Official React Learn Guide', 'url': 'https://react.dev/learn'},
    'Accessibility': {'title': 'web.dev Learn Accessibility', 'url': 'https://web.dev/learn/accessibility'},
    'Excel': {'title': 'Microsoft Excel Video Training', 'url': 'https://support.microsoft.com/en-us/excel'},
    'Statistics': {'title': 'Khan Academy Statistics', 'url': 'https://www.khanacademy.org/math/statistics-probability'},
    'Data visualisation': {'title': 'From Data to Viz Guide', 'url': 'https://www.data-to-viz.com/'},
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


def skill_aliases(skill):
    """Return all lowercase search terms (canonical + synonyms) for a skill."""
    aliases = SKILL_ALIASES.get(skill)
    if aliases:
        return list(aliases)
    return [skill.lower()]


def learning_resource(skill):
    """Return {'title': ..., 'url': ...} for a skill, or None."""
    return LEARNING_RESOURCES.get(skill)


def all_skills():
    """Return every skill once, in the order it first appears across the roles."""
    seen = []
    for role in ROLES:
        for skill in role['skills']:
            if skill not in seen:
                seen.append(skill)
    return seen
