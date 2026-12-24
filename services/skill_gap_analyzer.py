"""Skill Gap Analysis Service - Unified schema with analysis_pipeline and features_routes."""
from database.db import get_db
from datetime import datetime
import json


def normalize_priority_gaps(raw):
    """Normalize priority_gaps regardless of whether stored as dict, list of dicts, or list of strings."""
    if not raw:
        return {'core_gaps': [], 'supporting_gaps': [], 'strengths': [], 'summary': ''}

    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            items = [s.strip() for s in raw.split(',') if s.strip()]
            return {
                'core_gaps': [{'skill': s, 'importance': 'high', 'why': 'Recommended for target role'} for s in items],
                'supporting_gaps': [],
                'strengths': [],
                'summary': f'Identified {len(items)} priority skills to develop.',
            }

    if isinstance(raw, dict):
        core = raw.get('core_gaps', []) or []
        supporting = raw.get('supporting_gaps', []) or []
        strengths = raw.get('strengths', []) or []
        summary = raw.get('summary', '') or ''
        # Ensure list entries are dicts with 'skill' key
        core = [g if isinstance(g, dict) else {'skill': str(g), 'importance': 'critical', 'why': 'Core requirement for target role'} for g in core]
        supporting = [g if isinstance(g, dict) else {'skill': str(g), 'importance': 'high', 'why': 'Strengthens role readiness'} for g in supporting]
        return {
            'core_gaps': core,
            'supporting_gaps': supporting,
            'strengths': strengths,
            'summary': summary or f'Identified {len(core)} core and {len(supporting)} supporting skill gaps.',
        }

    if isinstance(raw, list):
        core = []
        for g in raw:
            if isinstance(g, dict):
                core.append(g)
            else:
                core.append({'skill': str(g), 'importance': 'high', 'why': 'Identified as a priority gap from your resume analysis'})
        return {
            'core_gaps': core,
            'supporting_gaps': [],
            'strengths': [],
            'summary': f'Identified {len(core)} priority skill gaps from your resume analysis.',
        }

    return {'core_gaps': [], 'supporting_gaps': [], 'strengths': [], 'summary': ''}


class SkillGapAnalyzer:
    """Analyze skill gaps and provide learning prioritization."""

    SKILL_IMPORTANCE_MAP = {
        'software-engineering': {
            'core': [
                {'skill': 'Programming Fundamentals', 'importance': 'critical', 'why': 'Foundation for all development work'},
                {'skill': 'Version Control (Git)', 'importance': 'critical', 'why': 'Essential for team collaboration and code management'},
                {'skill': 'Data Structures & Algorithms', 'importance': 'critical', 'why': 'Required for technical interviews and problem-solving'},
                {'skill': 'Problem Solving', 'importance': 'critical', 'why': 'Core of engineering work'},
            ],
            'supporting': [
                {'skill': 'Testing & Debugging', 'importance': 'high', 'why': 'Ensures code quality and reliability'},
                {'skill': 'System Design', 'importance': 'high', 'why': 'Needed for senior roles and scalable solutions'},
                {'skill': 'Database Design', 'importance': 'high', 'why': 'Required for data-driven applications'},
            ]
        },
        'data-science': {
            'core': [
                {'skill': 'Python Programming', 'importance': 'critical', 'why': 'Primary tool for data analysis and ML'},
                {'skill': 'Statistics & Math', 'importance': 'critical', 'why': 'Foundation for ML and data interpretation'},
                {'skill': 'SQL', 'importance': 'critical', 'why': 'Required for data extraction and manipulation'},
                {'skill': 'Data Visualization', 'importance': 'critical', 'why': 'Communicate insights clearly'},
            ],
            'supporting': [
                {'skill': 'Machine Learning', 'importance': 'high', 'why': 'Key for advanced data roles'},
                {'skill': 'Cloud Platforms', 'importance': 'high', 'why': 'Needed for production ML systems'},
            ]
        },
        'product-management': {
            'core': [
                {'skill': 'User Research', 'importance': 'critical', 'why': 'Understand what users actually need'},
                {'skill': 'Product Strategy', 'importance': 'critical', 'why': 'Drive product direction and decisions'},
                {'skill': 'Data Analysis', 'importance': 'critical', 'why': 'Make data-driven product decisions'},
                {'skill': 'Communication', 'importance': 'critical', 'why': 'Align engineering, design, and business teams'},
            ],
            'supporting': [
                {'skill': 'Design Thinking', 'importance': 'high', 'why': 'Solve ambiguous problems systematically'},
                {'skill': 'Agile Methodologies', 'importance': 'high', 'why': 'Work effectively in modern product teams'},
            ]
        },
        'design': {
            'core': [
                {'skill': 'Visual Design', 'importance': 'critical', 'why': 'Core of your craft'},
                {'skill': 'User Experience (UX)', 'importance': 'critical', 'why': 'Design around user needs, not aesthetics alone'},
                {'skill': 'Design Tools', 'importance': 'critical', 'why': 'Execute and iterate on interfaces efficiently'},
                {'skill': 'Communication', 'importance': 'critical', 'why': 'Present and justify design trade-offs'},
            ],
            'supporting': [
                {'skill': 'Prototyping', 'importance': 'high', 'why': 'Test flows before writing production code'},
                {'skill': 'User Research', 'importance': 'high', 'why': 'Validate design assumptions with evidence'},
            ]
        },
    }

    @staticmethod
    def analyze_gaps(user_id, profile=None):
        """Analyze skill gaps based on student or workspace profile."""
        from services.student_profile_service import StudentProfileService

        if not profile:
            profile = StudentProfileService.get_profile(user_id)

        if not profile:
            return None

        career_goal = str(profile.get('career_goals') or '').lower()
        interests = [str(i).lower() for i in (profile.get('interests') or [])]
        current_skills = [str(s) for s in (profile.get('current_skills') or profile.get('skills') or [])]

        relevant_category = SkillGapAnalyzer._find_relevant_category(career_goal + ' ' + ' '.join(interests))

        gaps = {
            'core_gaps': [],
            'supporting_gaps': [],
            'strengths': current_skills,
            'summary': ''
        }

        skills_map = SkillGapAnalyzer.SKILL_IMPORTANCE_MAP.get(relevant_category, SkillGapAnalyzer.SKILL_IMPORTANCE_MAP['software-engineering'])
        current_lower = [s.lower() for s in current_skills]

        for skill_item in skills_map.get('core', []):
            skill_lower = skill_item['skill'].lower()
            tokens = [t for t in skill_lower.replace('(', '').replace(')', '').split() if len(t) > 2]
            matched = any(any(tok in cs for tok in tokens) or cs in skill_lower for cs in current_lower)
            if not matched:
                gaps['core_gaps'].append(dict(skill_item))

        for skill_item in skills_map.get('supporting', []):
            skill_lower = skill_item['skill'].lower()
            tokens = [t for t in skill_lower.replace('(', '').replace(')', '').split() if len(t) > 2]
            matched = any(any(tok in cs for tok in tokens) or cs in skill_lower for cs in current_lower)
            if not matched:
                gaps['supporting_gaps'].append(dict(skill_item))

        gaps['summary'] = SkillGapAnalyzer._generate_gap_summary(gaps, profile)
        SkillGapAnalyzer._save_gap_analysis(user_id, gaps, current_skills=current_skills)
        return gaps

    @staticmethod
    def _find_relevant_category(career_goal):
        goal_lower = str(career_goal or '').lower()
        if any(w in goal_lower for w in ['software', 'engineer', 'developer', 'coding', 'web', 'frontend', 'backend']):
            return 'software-engineering'
        if any(w in goal_lower for w in ['data', 'science', 'analytics', 'machine learning', 'ai']):
            return 'data-science'
        if any(w in goal_lower for w in ['product', 'management', 'business']):
            return 'product-management'
        if any(w in goal_lower for w in ['design', 'designer', 'ux', 'ui']):
            return 'design'
        return 'software-engineering'

    @staticmethod
    def _generate_gap_summary(gaps, profile):
        core_gap_count = len(gaps['core_gaps'])
        supporting_gap_count = len(gaps['supporting_gaps'])
        if core_gap_count == 0 and supporting_gap_count == 0:
            return "You already cover the core requirements for this track. Focus on deeper projects and interview readiness."
        if core_gap_count <= 2:
            return f"You are close. Closing {core_gap_count} core gap{'s' if core_gap_count != 1 else ''} will make you competitive for target roles."
        weeks = max(4, core_gap_count * 3)
        return f"Focus on {core_gap_count} core skill{'s' if core_gap_count != 1 else ''} first — plan roughly {weeks} weeks of deliberate practice."

    @staticmethod
    def _save_gap_analysis(user_id, gaps, current_skills=None):
        db = get_db()
        uid = str(user_id)
        now = datetime.utcnow().isoformat()
        try:
            existing = db.execute('SELECT id FROM skill_gap_analysis WHERE user_id = ?', (uid,)).fetchone()
            gaps_json = json.dumps({
                'core_gaps': gaps['core_gaps'],
                'supporting_gaps': gaps['supporting_gaps'],
                'strengths': gaps.get('strengths', current_skills or []),
                'summary': gaps['summary'],
            })
            curr_json = json.dumps(gaps.get('strengths', current_skills or []))
            req_skills = [g['skill'] for g in gaps['core_gaps']] + [g['skill'] for g in gaps['supporting_gaps']]
            req_json = json.dumps(req_skills)
            est_weeks = max(2, len(gaps['core_gaps']) * 3)

            if existing:
                db.execute(
                    '''UPDATE skill_gap_analysis
                       SET current_skills = ?, required_skills = ?, gap_count = ?,
                           priority_gaps = ?, estimated_learning_weeks = ?, updated_at = ?
                       WHERE user_id = ?''',
                    (curr_json, req_json, len(req_skills), gaps_json, est_weeks, now, uid)
                )
            else:
                db.execute(
                    '''INSERT INTO skill_gap_analysis
                       (user_id, current_skills, required_skills, gap_count, priority_gaps,
                        estimated_learning_weeks, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                    (uid, curr_json, req_json, len(req_skills), gaps_json, est_weeks, now, now)
                )
            db.commit()
        except Exception:
            db.rollback()

    @staticmethod
    def get_gap_analysis(user_id):
        """Retrieve normalized gap analysis for user, always preserving strengths."""
        db = get_db()
        uid = str(user_id)
        try:
            result = db.execute('SELECT * FROM skill_gap_analysis WHERE user_id = ?', (uid,)).fetchone()
            if not result:
                return None

            curr_skills = []
            if result['current_skills']:
                try:
                    curr_skills = json.loads(result['current_skills'])
                except Exception:
                    curr_skills = []

            normalized = normalize_priority_gaps(result['priority_gaps'])
            if curr_skills and not normalized.get('strengths'):
                normalized['strengths'] = curr_skills

            if not normalized['core_gaps'] and not normalized['supporting_gaps'] and not normalized['summary']:
                return None
            return normalized
        except Exception:
            return None

    @staticmethod
    def format_gap_explanation(gap_item):
        if not isinstance(gap_item, dict):
            gap_item = {'skill': str(gap_item), 'why': 'Important for career progression'}
        return {
            'skill': gap_item.get('skill', ''),
            'importance': gap_item.get('importance', 'high'),
            'why_matters': gap_item.get('why', 'Important for career success'),
            'suggested_timeframe': SkillGapAnalyzer._estimate_learning_time(gap_item.get('skill', ''))
        }

    @staticmethod
    def _estimate_learning_time(skill):
        skill_lower = str(skill or '').lower()
        if any(w in skill_lower for w in ['fundamentals', 'basics', 'intro', 'git']):
            return '2–4 weeks'
        if any(w in skill_lower for w in ['design', 'thinking', 'analysis', 'sql', 'testing']):
            return '4–6 weeks'
        if any(w in skill_lower for w in ['machine learning', 'data science', 'system design']):
            return '8–12 weeks'
        return '4–8 weeks'
