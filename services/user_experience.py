"""User Experience, onboarding, personalization, and feedback service."""
from datetime import datetime
from database.db import get_db


class UserOnboarding:
    """Guided onboarding checklist and progress tracking."""

    ONBOARDING_STEPS = [
        {'id': 'profile', 'title': 'Complete your career profile', 'description': 'Add your skills, career interests, and goals', 'duration': '3 min', 'action': '/app'},
        {'id': 'resume', 'title': 'Analyze your resume in Resume Lab', 'description': 'Get an exact ATS parse score and keyword breakdown', 'duration': '2 min', 'action': '/app/resume-lab'},
        {'id': 'roadmap', 'title': 'Review your 30-day career roadmap', 'description': 'See the prioritized milestones built for your phase', 'duration': '3 min', 'action': '/app/roadmap'},
        {'id': 'gaps', 'title': 'Inspect your skill gaps & action plan', 'description': 'Turn missing skills into a concrete weekly plan', 'duration': '2 min', 'action': '/guidance/gaps'},
    ]

    @staticmethod
    def get_onboarding_progress(user_id):
        db = get_db()
        uid = str(user_id)
        now = datetime.utcnow().isoformat()

        result = db.execute(
            'SELECT * FROM onboarding_progress WHERE user_id = ?',
            (uid,)
        ).fetchone()

        if not result:
            db.execute(
                '''INSERT OR IGNORE INTO onboarding_progress (user_id, started_at, last_updated)
                   VALUES (?, ?, ?)''',
                (uid, now, now)
            )
            db.commit()
            return {
                'profile_complete': False,
                'resume_uploaded': False,
                'preferences_set': False,
                'tutorial_watched': False,
                'first_recommendation': False,
                'completion_percentage': 0,
                'steps': UserOnboarding.ONBOARDING_STEPS,
                'next_step': UserOnboarding.ONBOARDING_STEPS[0]
            }

        d = dict(result)
        return {
            'profile_complete': bool(d.get('profile_complete')),
            'resume_uploaded': bool(d.get('resume_uploaded')),
            'preferences_set': bool(d.get('preferences_set')),
            'tutorial_watched': bool(d.get('tutorial_watched')),
            'first_recommendation': bool(d.get('first_recommendation')),
            'completion_percentage': d.get('completion_percentage', 0),
            'started_at': d.get('started_at'),
            'steps': UserOnboarding.ONBOARDING_STEPS,
            'next_step': UserOnboarding._get_next_step(d)
        }

    @staticmethod
    def _get_next_step(progress):
        if not progress.get('profile_complete'):
            return UserOnboarding.ONBOARDING_STEPS[0]
        if not progress.get('resume_uploaded'):
            return UserOnboarding.ONBOARDING_STEPS[1]
        if not progress.get('preferences_set') and not progress.get('first_recommendation'):
            return UserOnboarding.ONBOARDING_STEPS[2]
        return UserOnboarding.ONBOARDING_STEPS[3]

    @staticmethod
    def update_onboarding_step(user_id, step_id, completed=True):
        db = get_db()
        uid = str(user_id)
        now = datetime.utcnow().isoformat()
        column_map = {
            'profile': 'profile_complete',
            'resume': 'resume_uploaded',
            'preferences': 'preferences_set',
            'tutorial': 'tutorial_watched',
            'first_rec': 'first_recommendation',
        }
        col = column_map.get(step_id)
        if not col:
            return None

        db.execute(
            'INSERT OR IGNORE INTO onboarding_progress (user_id, started_at, last_updated) VALUES (?, ?, ?)',
            (uid, now, now)
        )
        db.execute(f'UPDATE onboarding_progress SET {col} = ?, last_updated = ? WHERE user_id = ?', (int(bool(completed)), now, uid))

        prog = db.execute('SELECT * FROM onboarding_progress WHERE user_id = ?', (uid,)).fetchone()
        completed_steps = sum(1 for k in ['profile_complete', 'resume_uploaded', 'preferences_set', 'tutorial_watched', 'first_recommendation'] if prog[k])
        pct = int((completed_steps / 5) * 100)
        db.execute('UPDATE onboarding_progress SET completion_percentage = ? WHERE user_id = ?', (pct, uid))
        db.commit()
        return UserOnboarding.get_onboarding_progress(uid)


class PersonalizationEngine:
    """Personalized experience settings and adaptive recommendations."""

    LEARNING_STYLES = {
        'visual': {'description': 'Diagrams, screenshots, and structured examples'},
        'hands-on': {'description': 'Interactive exercises and building real projects'},
        'reading': {'description': 'Clear guides and technical documentation'},
        'structured': {'description': 'Step-by-step milestones with checkpoints'},
    }

    @staticmethod
    def get_user_preferences(user_id):
        db = get_db()
        uid = str(user_id)
        result = db.execute('SELECT * FROM user_preferences WHERE user_id = ?', (uid,)).fetchone()
        if result:
            return dict(result)
        return {
            'user_id': uid,
            'communication_style': 'direct',
            'learning_pace': 'balanced',
            'goal_orientation': 'career',
            'notification_frequency': 'daily',
            'dark_mode': 0,
            'email_updates': 1,
            'show_tips': 1,
        }

    @staticmethod
    def update_user_preferences(user_id, preferences_dict):
        db = get_db()
        uid = str(user_id)
        now = datetime.utcnow().isoformat()
        allowed = ['communication_style', 'learning_pace', 'goal_orientation', 'notification_frequency', 'dark_mode', 'email_updates', 'show_tips']
        current = PersonalizationEngine.get_user_preferences(uid)
        merged = {k: preferences_dict.get(k, current.get(k)) for k in allowed}
        db.execute('''
            INSERT INTO user_preferences
            (user_id, communication_style, learning_pace, goal_orientation,
             notification_frequency, dark_mode, email_updates, show_tips, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                communication_style = excluded.communication_style,
                learning_pace = excluded.learning_pace,
                goal_orientation = excluded.goal_orientation,
                notification_frequency = excluded.notification_frequency,
                dark_mode = excluded.dark_mode,
                email_updates = excluded.email_updates,
                show_tips = excluded.show_tips,
                updated_at = excluded.updated_at
        ''', (
            uid,
            merged['communication_style'],
            merged['learning_pace'],
            merged['goal_orientation'],
            merged['notification_frequency'],
            int(bool(merged['dark_mode'])),
            int(bool(merged['email_updates'])),
            int(bool(merged['show_tips'])),
            now,
        ))
        db.commit()
        return merged

    @staticmethod
    def generate_personalized_recommendations(user_id, user_stats=None, preferences=None):
        if not preferences:
            preferences = PersonalizationEngine.get_user_preferences(user_id)
        if not user_stats:
            user_stats = {'tasks_completed': 0, 'career_readiness': 0}

        recs = []
        pace = preferences.get('learning_pace', 'balanced')
        readiness = user_stats.get('career_readiness', 0)

        if readiness < 30:
            recs.append({
                'title': 'Lock in your target role & baseline',
                'description': 'Complete your profile and run Resume Lab so every recommendation maps to a real target.',
                'action': '/app/resume-lab',
                'priority': 'high'
            })
        elif readiness < 65:
            recs.append({
                'title': 'Close your top 2 skill gaps',
                'description': 'Dedicate structured weekly blocks to the exact missing skills blocking your target role.',
                'action': '/guidance/gaps',
                'priority': 'high'
            })
        else:
            recs.append({
                'title': 'Tailor your resume and start targeted applications',
                'description': 'Your readiness is strong. Customize your Resume Builder export for specific job descriptions.',
                'action': '/app/resume-builder',
                'priority': 'high'
            })

        if pace == 'intensive':
            recs.append({
                'title': 'Weekly sprint review',
                'description': 'Schedule 2 focused skill-building blocks and 1 project milestone each week.',
                'action': '/guidance/actions',
                'priority': 'medium'
            })
        else:
            recs.append({
                'title': 'Consistent 45-minute daily block',
                'description': 'Steady daily execution beats sporadic cramming for long-term skill retention.',
                'action': '/app/roadmap',
                'priority': 'medium'
            })
        return recs


class FeedbackSystem:
    """Collect and summarize user feedback."""

    @staticmethod
    def submit_feedback(user_id, feedback_text, rating=None, feature=None):
        db = get_db()
        db.execute(
            '''INSERT INTO user_feedback (user_id, feedback_text, rating, feature, submitted_at)
               VALUES (?, ?, ?, ?, ?)''',
            (str(user_id) if user_id is not None else None, feedback_text.strip(), rating, feature, datetime.utcnow().isoformat())
        )
        db.commit()
        return True

    @staticmethod
    def get_feedback_summary():
        db = get_db()
        total = db.execute('SELECT COUNT(*) FROM user_feedback').fetchone()[0]
        avg_rating = db.execute('SELECT AVG(rating) FROM user_feedback WHERE rating IS NOT NULL').fetchone()[0]
        by_feature = [dict(r) for r in db.execute(
            'SELECT feature, COUNT(*) as count FROM user_feedback WHERE feature IS NOT NULL GROUP BY feature'
        ).fetchall()]
        return {
            'total_feedback': total,
            'average_rating': round(avg_rating, 2) if avg_rating else None,
            'by_feature': by_feature
        }
