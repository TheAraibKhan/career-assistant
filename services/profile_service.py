"""Unified user profile service (prevents data loss and bridges workspace + guidance profiles)."""
import json
from datetime import datetime, timezone


def get_user_profile(user_id):
    """Build a complete, consistent profile dict for the given user."""
    from database.db import get_db
    from services.auth_service import get_user_by_id, get_safe_user_dict

    db = get_db()
    uid = str(user_id)
    user_row = get_user_by_id(user_id)
    user = get_safe_user_dict(user_row) or {}

    onboarding = _get_onboarding(db, uid) or {}
    stats = _get_stats(db, uid, onboarding)
    skills_data = _get_skill_progress(db, uid, onboarding)
    resume_data = _get_resume_data(db, uid)

    # Ensure resume skills supplement profile view if profile has few skills
    skills = list(onboarding.get('skills', []))
    if not skills and resume_data.get('skills_found'):
        skills = list(resume_data['skills_found'][:8])

    return {
        'user': {
            'id': user.get('id'),
            'name': user.get('full_name', 'Member'),
            'full_name': user.get('full_name', 'Member'),
            'email': user.get('email', ''),
            'bio': user.get('bio', ''),
            'career_interest': user.get('career_interest', ''),
            'experience_level': user.get('experience_level', 'beginner'),
            'tier': user.get('tier', 'free'),
            'phase': onboarding.get('phase', 'college'),
            'created_at': user.get('created_at'),
        },
        'profile': {
            'skills': skills,
            'interests': onboarding.get('interests', []),
            'goals': onboarding.get('goals', []),
            'daily_time': onboarding.get('daily_time', 1),
            'primary_skill': skills[0] if skills else 'Python',
            'completed': bool(onboarding),
        },
        'stats': stats,
        'skills': skills_data,
        'resume_data': resume_data,
    }


def update_user_profile(user_id, profile_data):
    """Merge and save profile changes without wiping existing fields or resume data."""
    from database.db import get_db

    db = get_db()
    uid = str(user_id)
    now = datetime.now(timezone.utc).isoformat()
    profile_data = profile_data or {}

    # Handle resume_data updates separately so they never wipe user_profiles!
    resume_data = profile_data.get('resume_data')
    if resume_data:
        _save_resume_data(db, uid, resume_data, now)
        # Also enrich skills from resume if present without deleting existing skills
        resume_skills = resume_data.get('skills') or []
        if resume_skills:
            existing_ob = _get_onboarding(db, uid)
            existing_skills = list((existing_ob or {}).get('skills', []))
            merged_skills = list(dict.fromkeys(existing_skills + [str(s) for s in resume_skills if s]))[:15]
            if merged_skills != existing_skills:
                profile_data = dict(profile_data)
                profile_data['skills'] = merged_skills

    existing = _get_onboarding(db, uid) or {}
    has_profile_fields = any(k in profile_data for k in ('skills', 'interests', 'phase', 'goals', 'daily_time'))

    if has_profile_fields:
        skills = profile_data['skills'] if 'skills' in profile_data else existing.get('skills', [])
        interests = profile_data['interests'] if 'interests' in profile_data else existing.get('interests', [])
        phase = profile_data.get('phase') or existing.get('phase') or 'college'
        goals = profile_data['goals'] if 'goals' in profile_data else existing.get('goals', [])
        daily_time = int(profile_data.get('daily_time') or existing.get('daily_time') or 1)
        primary_skill = skills[0] if skills else 'Python'

        db.execute('''
            INSERT INTO user_profiles 
            (user_id, skills, interests, phase, goals, daily_time, primary_skill, updated_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, COALESCE(
                (SELECT created_at FROM user_profiles WHERE user_id = ?),
                ?
            ))
            ON CONFLICT(user_id) DO UPDATE SET
                skills = excluded.skills,
                interests = excluded.interests,
                phase = excluded.phase,
                goals = excluded.goals,
                daily_time = excluded.daily_time,
                primary_skill = excluded.primary_skill,
                updated_at = excluded.updated_at
        ''', (
            uid,
            json.dumps(skills),
            json.dumps(interests),
            phase,
            json.dumps(goals),
            daily_time,
            primary_skill,
            now,
            uid,
            now,
        ))

        for skill in skills:
            if not skill:
                continue
            db.execute('''
                INSERT OR IGNORE INTO skill_progress
                (user_id, skill_name, proficiency_level, tasks_completed, total_xp, last_updated)
                VALUES (?, ?, 1, 0, 0, ?)
            ''', (uid, str(skill), now))

        db.execute('''
            INSERT OR IGNORE INTO user_stats
            (user_id, total_xp, current_streak, longest_streak, tasks_completed,
             career_readiness, skills_tracked, created_at, updated_at)
            VALUES (?, 0, 0, 0, 0, 15, ?, ?, ?)
        ''', (uid, len(skills), now, now))

        db.execute(
            'UPDATE user_stats SET skills_tracked = MAX(skills_tracked, ?), updated_at = ? WHERE user_id = ?',
            (len(skills), now, uid)
        )

        # Sync into student_profiles so /guidance/* sees onboarding data immediately
        _sync_to_student_profile(db, uid, skills, interests, goals, phase, daily_time, now)

        # Mark onboarding progress step
        db.execute('''
            INSERT INTO onboarding_progress
            (user_id, profile_complete, completion_percentage, started_at, last_updated)
            VALUES (?, 1, 35, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                profile_complete = 1,
                completion_percentage = MAX(completion_percentage, 35),
                last_updated = excluded.last_updated
        ''', (uid, now, now))

    if resume_data:
        db.execute('''
            INSERT INTO onboarding_progress
            (user_id, resume_uploaded, completion_percentage, started_at, last_updated)
            VALUES (?, 1, 65, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                resume_uploaded = 1,
                completion_percentage = MAX(completion_percentage, 65),
                last_updated = excluded.last_updated
        ''', (uid, now, now))

    db.commit()
    return get_user_profile(uid)


def _save_resume_data(db, uid, resume_data, now):
    """Persist resume analysis results to quick_analyses and resume_health."""
    skills_found = resume_data.get('skills') or resume_data.get('skills_found') or []
    ats_score = int(resume_data.get('ats_score') or 0)
    overall_score = int(resume_data.get('overall_score') or ats_score)
    recommendations = resume_data.get('recommendations') or []
    target_role = resume_data.get('target_role') or resume_data.get('professional_level') or ''

    score_parts = resume_data.get('score_parts')
    score_parts_json = json.dumps(score_parts) if score_parts is not None else None
    db.execute(
        '''INSERT INTO quick_analyses
           (user_id, resume_text, target_role, ats_score, overall_score,
            skills_found, recommendations, score_parts_json, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        (
            uid,
            str(resume_data.get('resume_text', ''))[:5000],
            target_role,
            ats_score,
            overall_score,
            json.dumps(skills_found),
            json.dumps(recommendations),
            score_parts_json,
            now,
        )
    )

    # Also upsert resume_health
    existing = db.execute('SELECT id FROM resume_health WHERE user_id = ?', (uid,)).fetchone()
    fmt = int(resume_data.get('formatting_score') or resume_data.get('scores', {}).get('format', ats_score))
    kw = int(resume_data.get('keyword_score') or resume_data.get('scores', {}).get('keywords', ats_score))
    comp = int(resume_data.get('completeness_score') or resume_data.get('scores', {}).get('completeness', ats_score))
    if existing:
        db.execute(
            '''UPDATE resume_health
               SET ats_score = ?, keyword_score = ?, formatting_score = ?,
                   content_completeness = ?, overall_health = ?, suggestions = ?,
                   last_analyzed_at = ?, updated_at = ?
               WHERE user_id = ?''',
            (ats_score, kw, fmt, comp, overall_score, json.dumps(recommendations[:6]), now, now, uid)
        )
    else:
        db.execute(
            '''INSERT INTO resume_health
               (user_id, ats_score, keyword_score, formatting_score, content_completeness,
                overall_health, suggestions, last_analyzed_at, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            (uid, ats_score, kw, fmt, comp, overall_score, json.dumps(recommendations[:6]), now, now, now)
        )


def _sync_to_student_profile(db, uid, skills, interests, goals, phase, daily_time, now):
    """Keep guidance student_profiles aligned with workspace user_profiles."""
    phase_map = {
        'pre-college': 'high-school',
        'college': 'bachelors',
        'post-college': 'bachelors',
    }
    exp_map = {
        'pre-college': 'beginner',
        'college': 'beginner',
        'post-college': 'intermediate',
    }
    existing = db.execute('SELECT id FROM student_profiles WHERE user_id = ?', (uid,)).fetchone()
    mapped_interests = [str(i).lower().replace(' ', '-') for i in (interests or [])]
    goal_text = goals[0] if goals else ''
    if existing:
        db.execute(
            '''UPDATE student_profiles
               SET interests = ?, current_skills = ?, career_goals = COALESCE(NULLIF(?, ''), career_goals),
                   available_hours_per_week = ?, updated_at = ?
               WHERE user_id = ?''',
            (json.dumps(mapped_interests), json.dumps(skills), goal_text, max(5, daily_time * 5), now, uid)
        )
    else:
        db.execute(
            '''INSERT INTO student_profiles
               (user_id, education_level, interests, current_skills, career_goals,
                experience_level, available_hours_per_week, target_timeline_months, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 6, ?, ?)''',
            (
                uid,
                phase_map.get(phase, 'bachelors'),
                json.dumps(mapped_interests),
                json.dumps(skills),
                goal_text,
                exp_map.get(phase, 'beginner'),
                max(5, daily_time * 5),
                now,
                now,
            )
        )


def _get_onboarding(db, uid):
    try:
        result = db.execute(
            "SELECT skills, interests, phase, goals, daily_time FROM user_profiles WHERE user_id = ?",
            (uid,)
        ).fetchone()
        if result:
            return {
                'skills': json.loads(result['skills'] or '[]'),
                'interests': json.loads(result['interests'] or '[]'),
                'phase': result['phase'] or 'college',
                'goals': json.loads(result['goals'] or '[]'),
                'daily_time': result['daily_time'] or 1,
                'completed': True,
            }
    except Exception:
        pass
    return None


def _get_stats(db, uid, onboarding):
    try:
        stats_row = db.execute(
            'SELECT total_xp, tasks_completed, career_readiness, current_streak, longest_streak, skills_tracked FROM user_stats WHERE user_id = ?',
            (uid,)
        ).fetchone()
        skills_count = len(onboarding.get('skills', [])) if onboarding else 0
        return {
            'total_xp': stats_row['total_xp'] if stats_row else 0,
            'tasks_completed': stats_row['tasks_completed'] if stats_row else 0,
            'career_readiness': stats_row['career_readiness'] if stats_row else 0,
            'current_streak': stats_row['current_streak'] if stats_row else 0,
            'longest_streak': stats_row['longest_streak'] if stats_row else 0,
            'skills_tracked': max(stats_row['skills_tracked'] if stats_row else 0, skills_count),
        }
    except Exception:
        return {
            'total_xp': 0,
            'tasks_completed': 0,
            'career_readiness': 0,
            'current_streak': 0,
            'longest_streak': 0,
            'skills_tracked': 0,
        }


def _get_skill_progress(db, uid, onboarding):
    skills_list = onboarding.get('skills', []) if onboarding else []
    skills_data = {}
    for skill in skills_list:
        try:
            skill_row = db.execute(
                'SELECT proficiency_level, tasks_completed, total_xp FROM skill_progress WHERE user_id = ? AND skill_name = ?',
                (uid, skill)
            ).fetchone()
            skills_data[skill] = {
                'level': skill_row['proficiency_level'] if skill_row else 1,
                'tasksCompleted': skill_row['tasks_completed'] if skill_row else 0,
                'totalXp': skill_row['total_xp'] if skill_row else 0,
            }
        except Exception:
            skills_data[skill] = {'level': 1, 'tasksCompleted': 0, 'totalXp': 0}
    return skills_data


def _get_resume_data(db, uid):
    try:
        row = db.execute(
            '''SELECT ats_score, overall_score, skills_found, recommendations, target_role, created_at
               FROM quick_analyses WHERE user_id = ?
               ORDER BY created_at DESC LIMIT 1''',
            (uid,)
        ).fetchone()
        if row:
            return {
                'ats_score': row['ats_score'] or 0,
                'overall_score': row['overall_score'] or 0,
                'skills_found': json.loads(row['skills_found'] or '[]'),
                'skills': json.loads(row['skills_found'] or '[]'),
                'recommendations': json.loads(row['recommendations'] or '[]'),
                'target_role': row['target_role'] or '',
                'last_analyzed': row['created_at'],
            }
        health = db.execute(
            'SELECT ats_score, overall_health, suggestions, last_analyzed_at FROM resume_health WHERE user_id = ?',
            (uid,)
        ).fetchone()
        if health:
            return {
                'ats_score': health['ats_score'] or 0,
                'overall_score': health['overall_health'] or 0,
                'skills_found': [],
                'skills': [],
                'recommendations': json.loads(health['suggestions'] or '[]'),
                'target_role': '',
                'last_analyzed': health['last_analyzed_at'],
            }
    except Exception:
        pass
    return {
        'ats_score': 0,
        'overall_score': 0,
        'skills_found': [],
        'skills': [],
        'recommendations': [],
        'target_role': '',
        'last_analyzed': None,
    }


def get_phase_label(phase):
    labels = {
        'pre-college': 'Pre-College',
        'college': 'College',
        'post-college': 'Post-College',
    }
    return labels.get(phase, 'Member')
