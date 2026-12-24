"""Generates career insights, achievements, and user-scoped activity heatmaps."""
from datetime import datetime, timedelta


def generate_insights(profile_data, stats, skills_data, resume_data=None, user_id=None):
    """Build metrics, skill breakdown, recommendations, and achievements."""
    skills_list = profile_data.get('skills', [])

    readiness = stats.get('career_readiness', 0)
    xp = stats.get('total_xp', 0)
    streak = stats.get('current_streak', 0)

    # Deterministic readiness/consistency index derived from real progress
    percentile = min(
        99,
        max(
            5,
            int(readiness * 0.55 + min(25, xp / 40.0) + min(15, streak * 2.5)),
        ),
    )

    metrics = {
        'career_readiness': readiness,
        'xp_earned': xp,
        'streak_days': streak,
        'percentile': percentile,
    }

    # Skill breakdown derived from user's actual skills and recorded progress
    skill_breakdown = {}
    for skill in skills_list[:8]:
        skill_info = skills_data.get(skill, {})
        base = skill_info.get('totalXp', 0)
        tasks = skill_info.get('tasksCompleted', 0)
        proficiency = min(98, int(base // 3 + tasks * 10)) if (base > 0 or tasks > 0) else 15
        skill_breakdown[skill] = proficiency

    recommendations = _build_recommendations(profile_data, stats, resume_data)
    achievements = _compute_achievements(stats, resume_data)
    activity_heatmap = _build_activity_heatmap(user_id)

    return {
        'success': True,
        'metrics': metrics,
        'skill_breakdown': skill_breakdown,
        'recommendations': recommendations,
        'achievements': achievements,
        'activity_heatmap': activity_heatmap,
    }


def _build_recommendations(profile_data, stats, resume_data):
    """Generate concrete recommendations based on real user state."""
    recs = []
    skills_list = profile_data.get('skills', [])
    primary_skill = skills_list[0] if skills_list else 'your primary skill'

    readiness = stats.get('career_readiness', 0)
    streak = stats.get('current_streak', 0)
    tasks = stats.get('tasks_completed', 0)

    if not skills_list:
        recs.append({
            'icon': 'profile',
            'title': 'Complete your career profile',
            'description': 'Select your current skills, target phase, and goals so we can tailor your roadmap and gap analysis.',
            'href': '/app',
            'cta': 'Set up profile',
        })
    elif readiness < 35:
        recs.append({
            'icon': 'foundation',
            'title': f'Strengthen {primary_skill} fundamentals',
            'description': f'Complete focused practice tasks and build a small proof-of-work project in {primary_skill}.',
            'href': '/app/roadmap',
            'cta': 'Open roadmap',
        })
    elif readiness < 65:
        recs.append({
            'icon': 'growth',
            'title': 'Close high-priority skill gaps',
            'description': f'You are building momentum in {primary_skill}. Review your gap analysis to target the exact missing skills.',
            'href': '/guidance/gaps',
            'cta': 'Review gaps',
        })
    else:
        recs.append({
            'icon': 'ready',
            'title': 'Tailor your resume for target roles',
            'description': 'Your foundation is solid. Match your resume keywords and project bullets to specific job descriptions.',
            'href': '/app/resume-lab',
            'cta': 'Open Resume Lab',
        })

    if not resume_data or not resume_data.get('ats_score'):
        recs.append({
            'icon': 'resume',
            'title': 'Run your first ATS resume check',
            'description': 'Upload or paste your resume in Resume Lab to get an exact ATS parse score and missing keyword breakdown.',
            'href': '/app/resume-lab',
            'cta': 'Analyze resume',
        })
    else:
        ats = resume_data['ats_score']
        if ats < 60:
            recs.append({
                'icon': 'alert',
                'title': f'Raise your ATS score ({ats}/100)',
                'description': 'Fix formatting blockers, missing sections, and weak bullets flagged in Resume Lab.',
                'href': '/app/resume-lab',
                'cta': 'See fixes',
            })
        elif ats < 80:
            recs.append({
                'icon': 'improve',
                'title': f'Push your ATS score past 80 ({ats}/100)',
                'description': 'Add quantified outcomes and role-specific technical keywords in the Resume Builder.',
                'href': '/app/resume-builder',
                'cta': 'Edit resume',
            })

    goals = profile_data.get('goals', [])
    if goals and tasks < 5:
        recs.append({
            'icon': 'action',
            'title': f'Execute next step for "{goals[0]}"',
            'description': 'Work through your prioritized daily action list to turn career goals into measurable proof.',
            'href': '/guidance/actions',
            'cta': 'View action plan',
        })

    if streak >= 3:
        recs.append({
            'icon': 'streak',
            'title': f'{streak}-day active streak',
            'description': 'Steady daily progress compounds faster than occasional weekend marathons.',
            'href': '/app',
            'cta': 'Log today\'s work',
        })

    return recs


def _compute_achievements(stats, resume_data):
    """Compute achievements based on real recorded user activity."""
    ats_score = (resume_data or {}).get('ats_score', 0)
    all_achievements = [
        {'id': 'first_task', 'label': 'First Step', 'detail': 'Complete 1 task', 'key': 'tasks_completed', 'val': 1, 'earned': stats.get('tasks_completed', 0) >= 1},
        {'id': 'five_tasks', 'label': '5 Tasks Done', 'detail': 'Complete 5 tasks', 'key': 'tasks_completed', 'val': 5, 'earned': stats.get('tasks_completed', 0) >= 5},
        {'id': 'ten_tasks', 'label': '10 Tasks Done', 'detail': 'Complete 10 tasks', 'key': 'tasks_completed', 'val': 10, 'earned': stats.get('tasks_completed', 0) >= 10},
        {'id': 'streak_3', 'label': '3-Day Streak', 'detail': 'Stay active 3 days', 'key': 'current_streak', 'val': 3, 'earned': stats.get('current_streak', 0) >= 3},
        {'id': 'streak_7', 'label': '7-Day Streak', 'detail': 'Stay active 7 days', 'key': 'current_streak', 'val': 7, 'earned': stats.get('current_streak', 0) >= 7},
        {'id': 'ats_75', 'label': 'ATS Ready', 'detail': 'Score 75+ on resume', 'key': 'ats_score', 'val': 75, 'earned': ats_score >= 75},
        {'id': 'ready_50', 'label': 'Halfway Ready', 'detail': 'Reach 50% readiness', 'key': 'career_readiness', 'val': 50, 'earned': stats.get('career_readiness', 0) >= 50},
        {'id': 'ready_75', 'label': 'Career Ready', 'detail': 'Reach 75% readiness', 'key': 'career_readiness', 'val': 75, 'earned': stats.get('career_readiness', 0) >= 75},
    ]
    return [
        {
            'id': a['id'],
            'name': a['label'],
            'description': a['detail'],
            'earned': a['earned'],
        }
        for a in all_achievements
    ]


def _build_activity_heatmap(user_id=None):
    """Build 5-week x 7-day activity heatmap strictly scoped to the authenticated user."""
    try:
        if user_id is None:
            return [['none'] * 7 for _ in range(5)]
        from database.db import get_db
        db = get_db()

        today = datetime.utcnow().date()
        start_date = today - timedelta(days=34)

        rows = db.execute(
            '''SELECT SUBSTR(created_at, 1, 10) as activity_date, COUNT(*) as count
               FROM activity_log
               WHERE user_id = ? AND created_at >= ?
               GROUP BY SUBSTR(created_at, 1, 10)''',
            (str(user_id), start_date.isoformat())
        ).fetchall()

        day_counts = {row['activity_date']: row['count'] for row in rows}

        heatmap = []
        for week in range(5):
            week_row = []
            for day in range(7):
                date_offset = week * 7 + day
                check_date = (start_date + timedelta(days=date_offset)).isoformat()
                count = day_counts.get(check_date, 0)
                if count == 0:
                    level = 'none'
                elif count == 1:
                    level = 'low'
                elif count <= 3:
                    level = 'med'
                elif count <= 5:
                    level = 'high'
                else:
                    level = 'max'
                week_row.append(level)
            heatmap.append(week_row)

        return heatmap
    except Exception:
        return [['none'] * 7 for _ in range(5)]
