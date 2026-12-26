"""
Resume Builder Service - Build resumes with live HTML preview, validation, and styled PDF/HTML/TXT export.
"""
import html
import math
import re
from datetime import datetime, timezone
from io import BytesIO
from typing import Dict, List


RESUME_TEMPLATES = {
    'clean': {
        'name': 'Classic ATS',
        'description': 'Clean single-column layout designed to parse reliably across all ATS platforms.',
        'preview': '━━━━━━━━━━━━━━━━━━━\n  Alex Morgan  |  alex@email.com\n━━━━━━━━━━━━━━━━━━━',
        'sections': ['header', 'summary', 'experience', 'projects', 'skills', 'education', 'certifications'],
        'styling': {
            'colors': ['#18181B', '#52525B'],
            'font': 'Helvetica, Arial, sans-serif',
            'pdf_font': 'Helvetica',
            'pdf_font_bold': 'Helvetica-Bold',
            'spacing': 'compact',
        }
    },
    'modern': {
        'name': 'Editorial Accent',
        'description': 'Clean typography with a subtle pine-green accent line for tech and product roles.',
        'preview': '───────────────────\n  Alex Morgan\n  Software Engineer\n───────────────────',
        'sections': ['header', 'summary', 'projects', 'experience', 'skills', 'education', 'certifications'],
        'styling': {
            'colors': ['#1B5E4A', '#374151'],
            'font': 'Helvetica, Arial, sans-serif',
            'pdf_font': 'Helvetica',
            'pdf_font_bold': 'Helvetica-Bold',
            'spacing': 'balanced',
        }
    },
    'professional': {
        'name': 'Executive Formal',
        'description': 'Structured, restrained serif layout suited for senior, corporate, and research roles.',
        'preview': '═══════════════════\n  ALEX MORGAN\n  Senior Specialist\n═══════════════════',
        'sections': ['header', 'summary', 'experience', 'skills', 'projects', 'education', 'certifications'],
        'styling': {
            'colors': ['#111827', '#4B5563'],
            'font': 'Georgia, Times New Roman, serif',
            'pdf_font': 'Times-Roman',
            'pdf_font_bold': 'Times-Bold',
            'spacing': 'formal',
        }
    }
}


def _esc(val) -> str:
    return html.escape(str(val or ''), quote=True)


def _normalize_latin1_punctuation(text: str) -> str:
    """Replace common Unicode punctuation with crisp ASCII equivalents before Latin-1 encoding."""
    replacements = {
        '\u2014': ' - ',   # em dash
        '\u2013': '-',     # en dash
        '\u2018': "'",     # left single quote
        '\u2019': "'",     # right single quote
        '\u201c': '"',     # left double quote
        '\u201d': '"',     # right double quote
        '\u2022': '-',     # bullet
        '\u00b7': '|',     # middle dot
        '\u2026': '...',   # ellipsis
        '\u00a0': ' ',     # non-breaking space
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    return text


class ResumeFieldValidator:
    """Validates resume input fields and provides concrete suggestions."""

    ACTION_VERBS = [
        ('Developed', 'Building & engineering'),
        ('Designed', 'Architecture & UX'),
        ('Led', 'Ownership & leadership'),
        ('Managed', 'Execution & delivery'),
        ('Implemented', 'Shipping features'),
        ('Improved', 'Quality & performance'),
        ('Increased', 'Growth & impact'),
        ('Reduced', 'Efficiency & cost'),
        ('Optimized', 'Speed & reliability'),
        ('Deployed', 'Release & operations'),
        ('Architected', 'System design'),
        ('Collaborated', 'Cross-team work'),
        ('Mentored', 'Coaching & guidance'),
        ('Automated', 'Tooling & workflows'),
    ]

    @staticmethod
    def validate_education(data: Dict) -> Dict:
        errors = []
        warnings = []

        if not str(data.get('degree', '')).strip():
            errors.append('Degree is required (e.g., B.Tech, B.S., M.S.)')
        if not str(data.get('school', '')).strip():
            errors.append('Institution / university name is required')
        if not str(data.get('graduation_year', '')).strip():
            errors.append('Graduation year is required')

        gpa = data.get('gpa')
        if gpa is not None and str(gpa).strip() != '':
            try:
                gpa_float = float(str(gpa).strip())
                if not math.isfinite(gpa_float) or gpa_float < 0:
                    errors.append('GPA must be a valid positive number (e.g., 3.75)')
                elif gpa_float < 2.5:
                    warnings.append('Only list your GPA if it strengthens your application (typically 3.0+).')
                elif gpa_float > 10.0:
                    errors.append('GPA value looks invalid (expected 0.0-4.0 scale or 0-10 CGPA).')
            except ValueError:
                errors.append('GPA must be numeric (e.g., 3.75)')

        return {
            'valid': len(errors) == 0,
            'errors': errors,
            'warnings': warnings,
            'suggestions': [
                'Format clearly, e.g. "B.Tech in Computer Science"',
                'Add 2-4 relevant courses if you are early in your degree',
            ]
        }

    @staticmethod
    def validate_experience(data: Dict) -> Dict:
        errors = []
        suggestions = []

        if not str(data.get('job_title', '')).strip():
            errors.append('Job title is required')
        if not str(data.get('company', '')).strip():
            errors.append('Company or organization name is required')

        description = str(data.get('description', '')).strip()
        if not description:
            errors.append('Add bullet points describing your work')
        else:
            if len(description) < 40:
                suggestions.append('Add 1-2 more lines explaining the problem, your action, and the result.')
            has_action_verb = any(
                re.search(r'\b' + re.escape(v.lower()) + r'\b', description.lower())
                for v, _ in ResumeFieldValidator.ACTION_VERBS
            )
            if not has_action_verb:
                suggestions.append('Start bullets with concrete action verbs like Built, Reduced, or Shipped.')
            if not re.search(r'\d+[%xKMB]?', description):
                suggestions.append('Quantify outcomes where possible (e.g. "reduced response time by 35%").')

        return {
            'valid': len(errors) == 0,
            'errors': errors,
            'suggestions': suggestions[:3],
            'action_verb_examples': [f'{v} — {cat}' for v, cat in ResumeFieldValidator.ACTION_VERBS[:6]]
        }

    @staticmethod
    def validate_project(data: Dict) -> Dict:
        errors = []
        suggestions = []

        if not str(data.get('title', '')).strip():
            errors.append('Project title is required')
        if not str(data.get('description', '')).strip():
            errors.append('Project description is required')
        if not str(data.get('tech_stack', '')).strip():
            suggestions.append('List the exact languages and frameworks used.')
        if not str(data.get('github_link', '')).strip() and not str(data.get('demo_link', '')).strip():
            suggestions.append('Add a GitHub repository or live demo URL so reviewers can verify your work.')

        description = str(data.get('description', '')).strip()
        if description and len(description) < 30:
            suggestions.append('Describe what you built, the technical challenge, and the outcome.')

        return {
            'valid': len(errors) == 0,
            'errors': errors,
            'suggestions': suggestions,
            'tech_stack_examples': ['Python', 'JavaScript', 'React', 'Node.js', 'SQL', 'Docker']
        }

    @staticmethod
    def validate_skills(skills_list: List[str]) -> Dict:
        clean = [str(s).strip() for s in (skills_list or []) if str(s).strip()]
        errors = []
        suggestions = []

        if len(clean) == 0:
            errors.append('Add at least one core skill.')
        elif len(clean) < 5:
            suggestions.append(f'Add {5 - len(clean)} more relevant tools or technologies.')
        elif len(clean) > 24:
            suggestions.append('Keep skills focused (12-20 strongest matches) rather than an exhaustive list.')

        return {
            'valid': len(errors) == 0,
            'errors': errors,
            'suggestions': suggestions,
            'count': len(clean),
            'recommended_count': 15
        }


class ResumeBuilder:
    """Main resume builder service."""

    @staticmethod
    def get_templates() -> List[Dict]:
        return [
            {
                'id': key,
                'name': template['name'],
                'description': template['description'],
                'preview': template['preview'],
                'sections': template['sections'],
            }
            for key, template in RESUME_TEMPLATES.items()
        ]

    @staticmethod
    def create_draft(user_id: str, template_id: str = 'clean') -> Dict:
        if template_id not in RESUME_TEMPLATES:
            template_id = 'clean'
        template = RESUME_TEMPLATES[template_id]
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        return {
            'id': f"resume_{int(now_dt.timestamp() * 1000)}",
            'user_id': str(user_id),
            'title': 'Untitled Resume',
            'template_id': template_id,
            'template_name': template['name'],
            'created_at': now,
            'updated_at': now,
            'data': {
                'personal': {
                    'full_name': '',
                    'email': '',
                    'phone': '',
                    'location': '',
                    'website': '',
                    'linkedin': ''
                },
                'summary': '',
                'education': [],
                'experience': [],
                'projects': [],
                'skills': [],
                'certifications': []
            },
            'status': 'draft'
        }

    @staticmethod
    def validate_resume_data(resume_data: Dict) -> Dict:
        issues = {
            'errors': [],
            'warnings': [],
            'suggestions': [],
            'sections_score': {}
        }

        personal = resume_data.get('personal', {}) or {}
        if not str(personal.get('full_name', '')).strip():
            issues['errors'].append('Full name is required')
        if not str(personal.get('email', '')).strip():
            issues['errors'].append('Email address is required')
        if not str(resume_data.get('summary', '')).strip():
            issues['suggestions'].append('Add a concise 2-3 sentence summary targeting your desired role')

        if not resume_data.get('education'):
            issues['warnings'].append('Add your education background')
        else:
            issues['sections_score']['education'] = min(100, len(resume_data['education']) * 50)

        if not resume_data.get('experience'):
            issues['warnings'].append('Add work experience, internships, or leadership roles')
        else:
            issues['sections_score']['experience'] = min(100, len(resume_data['experience']) * 50)

        if not resume_data.get('projects'):
            issues['suggestions'].append('Include 1-2 hands-on projects with links')
        else:
            issues['sections_score']['projects'] = min(100, len(resume_data['projects']) * 50)

        skills = [s for s in (resume_data.get('skills') or []) if str(s).strip()]
        if not skills:
            issues['warnings'].append('Add your core technical and professional skills')
        elif len(skills) < 5:
            issues['suggestions'].append(f'Add {5 - len(skills)} more relevant skills')
        else:
            issues['sections_score']['skills'] = min(100, len(skills) * 8)

        total_possible = 4
        sections_completed = len([v for v in issues['sections_score'].values() if v > 0])
        completeness = int((sections_completed / total_possible) * 100)

        return {
            'valid': len(issues['errors']) == 0,
            **issues,
            'completeness': completeness,
            'sections_completed': sections_completed,
            'sections_total': total_possible,
            'next_steps': [
                s for group in [issues['errors'], issues['warnings'], issues['suggestions']]
                for s in group
            ][:4]
        }

    @staticmethod
    def export_to_text(resume_data: Dict) -> str:
        """Export ATS-safe clean plain text resume."""
        personal = resume_data.get('personal', {}) or {}
        lines = []
        name = str(personal.get('full_name', '')).strip() or 'Your Name'
        lines.append(name.upper())
        contact_parts = [
            str(personal.get(k, '')).strip()
            for k in ('email', 'phone', 'location', 'linkedin', 'website')
            if str(personal.get(k, '')).strip()
        ]
        if contact_parts:
            lines.append(' | '.join(contact_parts))

        summary = str(resume_data.get('summary', '')).strip()
        if summary:
            lines.extend(['', 'PROFESSIONAL SUMMARY', summary])

        if resume_data.get('experience'):
            lines.extend(['', 'EXPERIENCE'])
            for exp in resume_data['experience']:
                role = str(exp.get('job_title', '')).strip()
                company = str(exp.get('company', '')).strip()
                dates = ' - '.join(p for p in [str(exp.get('start_date', '')).strip(), str(exp.get('end_date', '')).strip()] if p)
                lines.append(f"{role} | {company}" + (f" ({dates})" if dates else ""))
                if exp.get('description'):
                    lines.append(str(exp['description']).strip())

        if resume_data.get('projects'):
            lines.extend(['', 'PROJECTS'])
            for proj in resume_data['projects']:
                title = str(proj.get('title', '')).strip()
                tech = str(proj.get('tech_stack', '')).strip()
                lines.append(f"{title}" + (f" - {tech}" if tech else ""))
                if proj.get('description'):
                    lines.append(str(proj['description']).strip())
                links = [str(proj.get(k, '')).strip() for k in ('github_link', 'demo_link') if str(proj.get(k, '')).strip()]
                if links:
                    lines.append('Links: ' + ' | '.join(links))

        if resume_data.get('education'):
            lines.extend(['', 'EDUCATION'])
            for edu in resume_data['education']:
                deg = ' in '.join(p for p in [str(edu.get('degree', '')).strip(), str(edu.get('major', '')).strip()] if p)
                school = str(edu.get('school', '')).strip()
                yr = str(edu.get('graduation_year', '')).strip()
                gpa = str(edu.get('gpa', '')).strip()
                meta = ' | '.join(p for p in [school, yr, f"GPA: {gpa}" if gpa else ''] if p)
                lines.append(f"{deg}" + (f" - {meta}" if meta else ""))

        skills = [str(s).strip() for s in (resume_data.get('skills') or []) if str(s).strip()]
        if skills:
            lines.extend(['', 'SKILLS', ', '.join(skills)])

        certs = [c for c in (resume_data.get('certifications') or []) if str(c.get('name', c) if isinstance(c, dict) else c).strip()]
        if certs:
            lines.extend(['', 'CERTIFICATIONS'])
            for cert in certs:
                if isinstance(cert, dict):
                    cname = str(cert.get('name', '')).strip()
                    issuer = str(cert.get('issuer', '')).strip()
                    yr = str(cert.get('year', '')).strip()
                    meta = ' | '.join(p for p in [issuer, yr] if p)
                    lines.append(f"{cname}" + (f" - {meta}" if meta else ""))
                else:
                    lines.append(str(cert).strip())

        return '\n'.join(lines).strip() + '\n'

    @staticmethod
    def export_to_html(resume_data: Dict, template_id: str = 'clean') -> str:
        """Generate safely HTML-escaped preview/export of resume."""
        template = RESUME_TEMPLATES.get(template_id, RESUME_TEMPLATES['clean'])
        personal = resume_data.get('personal', {}) or {}
        c0, c1 = template['styling']['colors'][0], template['styling']['colors'][1]
        font = template['styling']['font']

        name = _esc(personal.get('full_name', '') or 'Your Name')
        contact_parts = [
            _esc(personal.get(k, '')).strip()
            for k in ('email', 'phone', 'location', 'linkedin', 'website')
            if str(personal.get(k, '')).strip()
        ]
        contact_html = ' &middot; '.join(contact_parts)
        summary = _esc(resume_data.get('summary', '')).strip()

        sections_map = {}

        if summary:
            sections_map['summary'] = f'<section><h2>Professional Summary</h2><p>{summary}</p></section>'

        exp_list = resume_data.get('experience') or []
        if exp_list:
            items = []
            for exp in exp_list:
                role = _esc(exp.get('job_title', ''))
                company = _esc(exp.get('company', ''))
                dates = _esc(' - '.join(p for p in [str(exp.get('start_date', '')).strip(), str(exp.get('end_date', '')).strip()] if p))
                desc = _esc(exp.get('description', '')).replace('\n', '<br>')
                items.append(
                    f'<div class="entry"><div class="entry-head"><strong>{role}</strong>'
                    f'<span class="muted">{company}{(" &middot; " + dates) if dates else ""}</span></div>'
                    f'<p>{desc}</p></div>'
                )
            sections_map['experience'] = f'<section><h2>Experience</h2>{"".join(items)}</section>'

        proj_list = resume_data.get('projects') or []
        if proj_list:
            items = []
            for proj in proj_list:
                title = _esc(proj.get('title', ''))
                tech = _esc(proj.get('tech_stack', ''))
                desc = _esc(proj.get('description', '')).replace('\n', '<br>')
                links = []
                if str(proj.get('github_link', '')).strip():
                    links.append(_esc(proj.get('github_link', '')))
                if str(proj.get('demo_link', '')).strip():
                    links.append(_esc(proj.get('demo_link', '')))
                link_line = f'<div class="muted">{" | ".join(links)}</div>' if links else ''
                items.append(
                    f'<div class="entry"><div class="entry-head"><strong>{title}</strong>'
                    f'{f"<span class=muted>{tech}</span>" if tech else ""}</div>'
                    f'<p>{desc}</p>{link_line}</div>'
                )
            sections_map['projects'] = f'<section><h2>Projects</h2>{"".join(items)}</section>'

        edu_list = resume_data.get('education') or []
        if edu_list:
            items = []
            for edu in edu_list:
                deg = _esc(' in '.join(p for p in [str(edu.get('degree', '')).strip(), str(edu.get('major', '')).strip()] if p))
                school = _esc(edu.get('school', ''))
                yr = _esc(edu.get('graduation_year', ''))
                gpa = _esc(edu.get('gpa', ''))
                meta = ' &middot; '.join(p for p in [school, yr, f'GPA: {gpa}' if gpa else ''] if p)
                items.append(f'<div class="entry"><div class="entry-head"><strong>{deg}</strong><span class="muted">{meta}</span></div></div>')
            sections_map['education'] = f'<section><h2>Education</h2>{"".join(items)}</section>'

        skills = [_esc(s) for s in (resume_data.get('skills') or []) if str(s).strip()]
        if skills:
            sections_map['skills'] = f'<section><h2>Skills</h2><p>{", ".join(skills)}</p></section>'

        certs = resume_data.get('certifications') or []
        cert_items = []
        for cert in certs:
            if isinstance(cert, dict):
                cname = _esc(cert.get('name', '')).strip()
                if not cname:
                    continue
                issuer = _esc(cert.get('issuer', '')).strip()
                yr = _esc(cert.get('year', '')).strip()
                meta = ' &middot; '.join(p for p in [issuer, yr] if p)
                cert_items.append(f'<div class="entry"><div class="entry-head"><strong>{cname}</strong><span class="muted">{meta}</span></div></div>')
            elif str(cert).strip():
                cert_items.append(f'<div class="entry"><div class="entry-head"><strong>{_esc(cert).strip()}</strong></div></div>')
        if cert_items:
            sections_map['certifications'] = f'<section><h2>Certifications</h2>{"".join(cert_items)}</section>'

        ordered_sections = [
            sections_map[key] for key in template['sections'] if key in sections_map
        ]

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>{name} — Resume</title>
  <style>
    body {{ font-family: {font}; color: #18181B; max-width: 760px; margin: 36px auto; padding: 0 24px; line-height: 1.55; }}
    header {{ border-bottom: 2px solid {c0}; padding-bottom: 12px; margin-bottom: 18px; }}
    h1 {{ margin: 0 0 4px; font-size: 24px; letter-spacing: -0.02em; color: {c0}; }}
    .contact {{ font-size: 13px; color: {c1}; }}
    section {{ margin-bottom: 18px; }}
    h2 {{ font-size: 12px; text-transform: uppercase; letter-spacing: 0.08em; color: {c0}; border-bottom: 1px solid #E5E5E0; padding-bottom: 4px; margin: 0 0 10px; }}
    .entry {{ margin-bottom: 10px; }}
    .entry-head {{ display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; }}
    .entry p {{ margin: 4px 0 0; font-size: 13.5px; }}
    .muted {{ color: {c1}; font-size: 13px; }}
  </style>
</head>
<body>
  <header>
    <h1>{name}</h1>
    <div class="contact">{contact_html}</div>
  </header>
  {"".join(ordered_sections)}
</body>
</html>"""

    @staticmethod
    def export_to_pdf_filename(full_name: str) -> str:
        safe_name = "".join(c for c in (full_name or 'Resume') if c.isalnum() or c in (' ', '-', '_')).strip()
        return f"{safe_name or 'Resume'}_Resume.pdf"

    @staticmethod
    def get_resume_suggestions(resume_data: Dict, user_phase: str = 'college') -> Dict:
        education = resume_data.get('education') or []
        experience = resume_data.get('experience') or []
        projects = resume_data.get('projects') or []
        skills = resume_data.get('skills') or []

        suggestions = {'strengths': [], 'improvements': [], 'quick_wins': []}

        if len(skills) >= 8:
            suggestions['strengths'].append(f'{len(skills)} skills listed with clear coverage')
        if len(projects) >= 2:
            suggestions['strengths'].append('Multiple hands-on projects demonstrate practical execution')
        if len(experience) >= 1:
            suggestions['strengths'].append('Work or internship experience included')

        if len(skills) < 8:
            suggestions['improvements'].append('Expand your skills section to 8-14 role-relevant tools')
        if not projects:
            suggestions['improvements'].append('Add 1-2 concrete projects with measurable outcomes and repository links')
        if user_phase == 'college' and not education:
            suggestions['improvements'].append('Include your degree, institution, and expected graduation year')

        if not str(resume_data.get('summary', '')).strip():
            suggestions['quick_wins'].append('Add a 2-line role-specific summary right under your contact details')
        else:
            suggestions['quick_wins'].append('Tighten each experience bullet to start with an action verb and include a metric')

        return suggestions


def _pdf_escape(text: str) -> str:
    clean = _normalize_latin1_punctuation(str(text or ''))
    safe = clean.encode('latin-1', 'replace').decode('latin-1')
    return safe.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')


class ResumePDFGenerator:
    """Generates styled, ATS-friendly PDF 1.4 documents honoring template_id.

    Uses ReportLab when installed for crisp typography, accent rules, and multi-page flow;
    falls back cleanly to a zero-dependency PDF 1.4 writer if ReportLab is unavailable.
    """

    @staticmethod
    def generate_pdf(resume_data: Dict, template_id: str = 'clean') -> BytesIO:
        template = RESUME_TEMPLATES.get(template_id, RESUME_TEMPLATES['clean'])
        try:
            return ResumePDFGenerator._generate_reportlab_pdf(resume_data, template)
        except Exception:
            return ResumePDFGenerator._generate_fallback_pdf(resume_data, template)

    @staticmethod
    def _generate_reportlab_pdf(resume_data: Dict, template: Dict) -> BytesIO:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib import colors
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable

        out = BytesIO()
        doc = SimpleDocTemplate(
            out,
            pagesize=letter,
            leftMargin=0.68 * inch,
            rightMargin=0.68 * inch,
            topMargin=0.62 * inch,
            bottomMargin=0.62 * inch,
        )

        accent = colors.HexColor(template['styling']['colors'][0])
        muted = colors.HexColor(template['styling']['colors'][1])
        ink = colors.HexColor('#18181B')
        rule_color = colors.HexColor('#E5E5E0')
        font_reg = template['styling'].get('pdf_font', 'Helvetica')
        font_bold = template['styling'].get('pdf_font_bold', 'Helvetica-Bold')

        s_name = ParagraphStyle('Name', fontName=font_bold, fontSize=18, leading=22, textColor=accent, spaceAfter=3)
        s_contact = ParagraphStyle('Contact', fontName=font_reg, fontSize=9.5, leading=13, textColor=muted, spaceAfter=6)
        s_h2 = ParagraphStyle('H2', fontName=font_bold, fontSize=10, leading=14, textColor=accent, spaceBefore=10, spaceAfter=3)
        s_entry = ParagraphStyle('Entry', fontName=font_bold, fontSize=10, leading=13.5, textColor=ink, spaceBefore=4, spaceAfter=1)
        s_meta = ParagraphStyle('Meta', fontName=font_reg, fontSize=9, leading=12, textColor=muted, spaceAfter=2)
        s_body = ParagraphStyle('Body', fontName=font_reg, fontSize=9.8, leading=13.8, textColor=ink, spaceAfter=4)

        def p_text(val: str) -> str:
            return _esc(_normalize_latin1_punctuation(str(val or ''))).replace('\n', '<br/>')

        personal = resume_data.get('personal', {}) or {}
        name = str(personal.get('full_name', '')).strip() or 'Your Name'
        contact_parts = [
            str(personal.get(k, '')).strip()
            for k in ('email', 'phone', 'location', 'linkedin', 'website')
            if str(personal.get(k, '')).strip()
        ]

        story = [Paragraph(p_text(name), s_name)]
        if contact_parts:
            story.append(Paragraph(p_text(' | '.join(contact_parts)), s_contact))
        story.append(HRFlowable(width='100%', thickness=1.5, color=accent, spaceBefore=2, spaceAfter=6))

        def add_section_heading(title: str):
            story.append(Paragraph(p_text(title.upper()), s_h2))
            story.append(HRFlowable(width='100%', thickness=0.6, color=rule_color, spaceBefore=0, spaceAfter=5))

        builders = {}

        summary = str(resume_data.get('summary', '')).strip()
        if summary:
            def _build_summary():
                add_section_heading('Professional Summary')
                story.append(Paragraph(p_text(summary), s_body))
            builders['summary'] = _build_summary

        exp_list = resume_data.get('experience') or []
        if exp_list:
            def _build_exp():
                add_section_heading('Experience')
                for exp in exp_list:
                    role = str(exp.get('job_title', '')).strip()
                    company = str(exp.get('company', '')).strip()
                    dates = ' - '.join(p for p in [str(exp.get('start_date', '')).strip(), str(exp.get('end_date', '')).strip()] if p)
                    head = f"{role} | {company}" if (role and company) else (role or company)
                    if head:
                        story.append(Paragraph(p_text(head), s_entry))
                    if dates:
                        story.append(Paragraph(p_text(dates), s_meta))
                    if exp.get('description'):
                        story.append(Paragraph(p_text(exp['description'].strip()), s_body))
            builders['experience'] = _build_exp

        proj_list = resume_data.get('projects') or []
        if proj_list:
            def _build_proj():
                add_section_heading('Projects')
                for proj in proj_list:
                    title = str(proj.get('title', '')).strip()
                    tech = str(proj.get('tech_stack', '')).strip()
                    head = f"{title} - {tech}" if (title and tech) else (title or tech)
                    if head:
                        story.append(Paragraph(p_text(head), s_entry))
                    if proj.get('description'):
                        story.append(Paragraph(p_text(proj['description'].strip()), s_body))
                    links = [str(proj.get(k, '')).strip() for k in ('github_link', 'demo_link') if str(proj.get(k, '')).strip()]
                    if links:
                        story.append(Paragraph(p_text(' | '.join(links)), s_meta))
            builders['projects'] = _build_proj

        edu_list = resume_data.get('education') or []
        if edu_list:
            def _build_edu():
                add_section_heading('Education')
                for edu in edu_list:
                    deg = ' in '.join(p for p in [str(edu.get('degree', '')).strip(), str(edu.get('major', '')).strip()] if p)
                    school = str(edu.get('school', '')).strip()
                    yr = str(edu.get('graduation_year', '')).strip()
                    gpa = str(edu.get('gpa', '')).strip()
                    meta = ' | '.join(p for p in [school, yr, f"GPA: {gpa}" if gpa else ''] if p)
                    if deg:
                        story.append(Paragraph(p_text(deg), s_entry))
                    if meta:
                        story.append(Paragraph(p_text(meta), s_meta))
            builders['education'] = _build_edu

        skills = [str(s).strip() for s in (resume_data.get('skills') or []) if str(s).strip()]
        if skills:
            def _build_skills():
                add_section_heading('Skills')
                story.append(Paragraph(p_text(', '.join(skills)), s_body))
            builders['skills'] = _build_skills

        certs = resume_data.get('certifications') or []
        if certs:
            def _build_certs():
                items = []
                for cert in certs:
                    if isinstance(cert, dict):
                        cname = str(cert.get('name', '')).strip()
                        if not cname:
                            continue
                        meta = ' | '.join(p for p in [str(cert.get('issuer', '')).strip(), str(cert.get('year', '')).strip()] if p)
                        items.append((cname, meta))
                    elif str(cert).strip():
                        items.append((str(cert).strip(), ''))
                if items:
                    add_section_heading('Certifications')
                    for cname, meta in items:
                        story.append(Paragraph(p_text(cname), s_entry))
                        if meta:
                            story.append(Paragraph(p_text(meta), s_meta))
            builders['certifications'] = _build_certs

        for sec_key in template['sections']:
            if sec_key in builders:
                builders[sec_key]()

        story.append(Spacer(1, 2))
        doc.build(story)
        out.seek(0)
        return out

    @staticmethod
    def _generate_fallback_pdf(resume_data: Dict, template: Dict) -> BytesIO:
        plain = ResumeBuilder.export_to_text(resume_data)
        raw_lines = []
        for line in plain.splitlines():
            line = line.replace('\t', '    ')
            while len(line) > 92:
                cut = line.rfind(' ', 0, 92)
                if cut <= 20:
                    cut = 92
                raw_lines.append(line[:cut])
                line = line[cut:].lstrip()
            raw_lines.append(line)

        per_page = 48
        pages_lines = [raw_lines[i:i + per_page] for i in range(0, max(1, len(raw_lines)), per_page)]

        font_reg_name = template['styling'].get('pdf_font', 'Helvetica')
        font_bold_name = template['styling'].get('pdf_font_bold', 'Helvetica-Bold')

        objects = []

        def add_obj(content: bytes) -> int:
            objects.append(content)
            return len(objects)

        add_obj(b"<< /Type /Catalog /Pages 2 0 R >>")
        add_obj(b"")
        font_reg = add_obj(f"<< /Type /Font /Subtype /Type1 /BaseFont /{font_reg_name} >>".encode('latin-1'))
        font_bold = add_obj(f"<< /Type /Font /Subtype /Type1 /BaseFont /{font_bold_name} >>".encode('latin-1'))

        page_ids = []
        for p_lines in pages_lines:
            cmds = ["BT", "1 0 0 1 54 748 Tm"]
            for idx, line in enumerate(p_lines):
                escaped = _pdf_escape(line)
                is_heading = (idx == 0) or (line.isupper() and len(line) <= 32 and bool(line.strip()))
                font_ref = f"/F{font_bold if is_heading else font_reg}"
                size = 14 if idx == 0 else (11 if is_heading else 10)
                leading = 20 if idx == 0 else (16 if is_heading else 13.5)
                cmds.append(f"{font_ref} {size} Tf")
                if idx > 0:
                    cmds.append(f"0 -{leading:.1f} Td")
                cmds.append(f"({escaped}) Tj")
            cmds.append("ET")
            stream_bytes = '\n'.join(cmds).encode('latin-1')
            stream_obj = add_obj(
                f"<< /Length {len(stream_bytes)} >>\nstream\n".encode('latin-1') + stream_bytes + b"\nendstream"
            )
            page_obj = add_obj(
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F{font_reg} {font_reg} 0 R /F{font_bold} {font_bold} 0 R >> >> "
                f"/Contents {stream_obj} 0 R >>".encode('latin-1')
            )
            page_ids.append(page_obj)

        kids = ' '.join(f'{pid} 0 R' for pid in page_ids)
        objects[1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode('latin-1')

        out = BytesIO()
        out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = [0]
        for idx, obj in enumerate(objects, start=1):
            offsets.append(out.tell())
            out.write(f"{idx} 0 obj\n".encode('latin-1'))
            out.write(obj)
            out.write(b"\nendobj\n")

        xref_pos = out.tell()
        out.write(f"xref\n0 {len(objects) + 1}\n".encode('latin-1'))
        out.write(b"0000000000 65535 f \n")
        for off in offsets[1:]:
            out.write(f"{off:010d} 00000 n \n".encode('latin-1'))
        out.write(
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode('latin-1')
        )
        out.seek(0)
        return out
