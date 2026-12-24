"""Career catalog helpers & recommendation functions (extends career_engine)."""
from services.career_engine import CAREER_DATABASE, ROLE_SKILL_REQUIREMENTS, get_career_recommendation

CAREER_OPTIONS = {
    'Backend Engineer': {
        'description': 'Design APIs, relational databases, authentication, and scalable server-side systems.',
        'avg_salary': '₹7–22 LPA / $85k–$150k',
        'salary_range': '₹7–22 LPA / $85k–$150k',
        'demand': 'Very High',
        'growth_outlook': 'Strong',
        'required_skills': ['Python', 'SQL', 'REST APIs', 'Git', 'Data Structures', 'System Design'],
        'nice_to_have_skills': ['Docker', 'CI/CD', 'Redis', 'Testing'],
    },
    'Frontend Engineer': {
        'description': 'Build fast, accessible web applications with modern JavaScript, React, and clean UI architecture.',
        'avg_salary': '₹6–18 LPA / $75k–$135k',
        'salary_range': '₹6–18 LPA / $75k–$135k',
        'demand': 'High',
        'growth_outlook': 'Strong',
        'required_skills': ['JavaScript', 'React', 'HTML/CSS', 'Git', 'REST APIs', 'Testing'],
        'nice_to_have_skills': ['TypeScript', 'Web Performance', 'Accessibility'],
    },
    'Full-Stack Engineer': {
        'description': 'Deliver end-to-end web products spanning responsive interfaces, backend services, and databases.',
        'avg_salary': '₹7–20 LPA / $80k–$140k',
        'salary_range': '₹7–20 LPA / $80k–$140k',
        'demand': 'Very High',
        'growth_outlook': 'Strong',
        'required_skills': ['JavaScript', 'Python', 'SQL', 'REST APIs', 'Git', 'HTML/CSS'],
        'nice_to_have_skills': ['React', 'Docker', 'Deployment', 'Testing'],
    },
    'Data Scientist': {
        'description': 'Analyze complex datasets, build predictive models, and translate statistical findings into decisions.',
        'avg_salary': '₹8–24 LPA / $95k–$160k',
        'salary_range': '₹8–24 LPA / $95k–$160k',
        'demand': 'High',
        'growth_outlook': 'High',
        'required_skills': ['Python', 'SQL', 'Statistics', 'Pandas', 'Machine Learning', 'Data Visualization'],
        'nice_to_have_skills': ['Scikit-Learn', 'A/B Testing', 'Cloud Platforms'],
    },
    'Data Engineer': {
        'description': 'Build reliable batch and streaming pipelines, data warehouses, and clean analytical schemas.',
        'avg_salary': '₹8–22 LPA / $90k–$150k',
        'salary_range': '₹8–22 LPA / $90k–$150k',
        'demand': 'Very High',
        'growth_outlook': 'High',
        'required_skills': ['SQL', 'Python', 'ETL Pipelines', 'Data Modeling', 'Git'],
        'nice_to_have_skills': ['Spark', 'Airflow', 'Cloud Data Warehouses'],
    },
    'Product Designer': {
        'description': 'Research user needs, design accessible workflows and design systems, and validate interactive prototypes.',
        'avg_salary': '₹5–16 LPA / $70k–$125k',
        'salary_range': '₹5–16 LPA / $70k–$125k',
        'demand': 'Moderate–High',
        'growth_outlook': 'Steady',
        'required_skills': ['Figma', 'User Research', 'Wireframing', 'Prototyping', 'Design Systems'],
        'nice_to_have_skills': ['Accessibility', 'HTML/CSS', 'Usability Testing'],
    },
    'Product Manager': {
        'description': 'Define product metrics, run user discovery, write crisp specs, and align teams around measurable outcomes.',
        'avg_salary': '₹7–20 LPA / $85k–$145k',
        'salary_range': '₹7–20 LPA / $85k–$145k',
        'demand': 'Moderate–High',
        'growth_outlook': 'Steady',
        'required_skills': ['User Research', 'Product Strategy', 'Data Analysis', 'Communication', 'Roadmap Planning'],
        'nice_to_have_skills': ['SQL', 'Wireframing', 'A/B Testing'],
    },
}

# Attach CAREER_OPTIONS & helpers directly to services.career_engine module for clean imports
import services.career_engine as _ce
_ce.CAREER_OPTIONS = CAREER_OPTIONS


def get_required_skills(role: str):
    if role in CAREER_OPTIONS:
        return list(CAREER_OPTIONS[role]['required_skills'])
    if role in ROLE_SKILL_REQUIREMENTS:
        return list(ROLE_SKILL_REQUIREMENTS[role].get('core', []))
    # Fuzzy match
    low = str(role or '').lower().strip()
    for name, info in CAREER_OPTIONS.items():
        if low in name.lower() or name.lower() in low:
            return list(info['required_skills'])
    return list(CAREER_OPTIONS['Full-Stack Engineer']['required_skills'])


def get_career_details(role: str):
    if role in CAREER_OPTIONS:
        return CAREER_OPTIONS[role]
    low = str(role or '').lower().strip()
    for name, info in CAREER_OPTIONS.items():
        if low in name.lower() or name.lower() in low:
            return info
    return CAREER_OPTIONS['Full-Stack Engineer']


def recommend_career(known_skills, interest='tech', level='beginner'):
    skills_low = [str(s).lower().strip() for s in (known_skills or []) if str(s).strip()]
    int_low = str(interest or '').lower().strip()

    if int_low in ('design', 'ui', 'ux'):
        return 'Product Designer'
    if int_low in ('business', 'product', 'management'):
        return 'Product Manager'

    best_role = 'Backend Engineer'
    best_score = -1
    for role_name, info in CAREER_OPTIONS.items():
        req = [r.lower() for r in info['required_skills']]
        score = sum(1 for r in req if any(r in s or s in r for s in skills_low))
        if score > best_score:
            best_score = score
            best_role = role_name
    return best_role


_ce.get_required_skills = get_required_skills
_ce.get_career_details = get_career_details
_ce.recommend_career = recommend_career
