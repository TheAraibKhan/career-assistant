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
