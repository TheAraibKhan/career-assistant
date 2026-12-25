"""Accessibility and GDPR compliance service."""
import json
from datetime import datetime
from database.db import get_db
from services.auth_service import lock_account_password_hash


class AccessibilityManager:
    """Ensure WCAG 2.1 AA compliance and accessibility."""

    WCAG_GUIDELINES = {
        'perceivable': {
            'text_alternatives': 'All images have alt text and descriptions',
            'distinguishable': 'Text has sufficient contrast (4.5:1 for normal text)',
            'readable': 'Text is readable without needing to activate assistive tech'
        },
        'operable': {
            'keyboard_accessible': 'All functionality available via keyboard',
            'navigation': 'Clear navigation and skip links',
            'seizure_prevention': 'No content flashes more than 3 times/second'
        },
        'understandable': {
            'readable_text': 'Text is written clearly and simply',
            'predictable': 'Pages operate predictably',
            'input_assistance': 'Users get help with errors'
        },
        'robust': {
            'compatibility': 'Works with assistive technologies',
            'markup': 'Valid HTML and proper semantic structure'
        }
    }

    @staticmethod
    def get_accessibility_checklist():
        return {
            'keyboard_navigation': {'status': 'implemented', 'details': 'Tab order, focus indicators, skip links'},
            'screen_reader': {'status': 'implemented', 'details': 'ARIA labels, semantic HTML, alt text'},
            'color_contrast': {'status': 'implemented', 'details': '4.5:1 ratio for all text'},
            'text_sizing': {'status': 'implemented', 'details': 'Responsive text, no fixed font sizes'},
            'dark_mode': {'status': 'implemented', 'details': 'Full dark mode support'},
            'focus_management': {'status': 'implemented', 'details': 'Clear focus indicators throughout'},
            'error_messages': {'status': 'implemented', 'details': 'Clear, accessible error messages'},
            'form_labels': {'status': 'implemented', 'details': 'Proper label associations'}
        }

    @staticmethod
    def log_accessibility_event(user_id, feature_used, assistive_tech=None):
        db = get_db()
        db.execute(
            '''INSERT INTO accessibility_usage (user_id, feature_used, assistive_tech, timestamp)
               VALUES (?, ?, ?, ?)''',
            (str(user_id), feature_used, assistive_tech, datetime.utcnow().isoformat())
        )
        db.commit()


class GDPRCompliance:
    """GDPR export and right-to-erasure implementation."""

    @staticmethod
    def export_user_data(user_id):
        """Export all user data in machine-readable JSON format."""
        db = get_db()
        uid = str(user_id)
        user_data = {
            'export_date': datetime.utcnow().isoformat(),
            'account': None,
            'submissions': [],
            'profile': None,
            'student_profile': None,
            'quick_analyses': [],
            'resume_health': None,
            'resume_drafts': [],
            'chat_history': [],
            'preferences': None,
            'achievements': [],
            'goals': [],
            'actions': [],
            'learning_path': [],
            'feedback': [],
            'guide_profile': None,
            'guide_tasks': [],
        }

        try:
            u = db.execute('SELECT id, email, full_name, bio, career_interest, experience_level, tier, created_at FROM users WHERE id = ?', (user_id,)).fetchone()
            if u:
                user_data['account'] = dict(u)
        except Exception:
            pass

        for key, sql in [
            ('submissions', 'SELECT * FROM submissions WHERE user_id = ?'),
            ('quick_analyses', 'SELECT * FROM quick_analyses WHERE user_id = ?'),
            ('resume_drafts', 'SELECT id, title, template_id, updated_at FROM resume_drafts WHERE user_id = ?'),
            ('chat_history', 'SELECT * FROM chat_history WHERE user_id = ?'),
            ('achievements', 'SELECT * FROM user_achievements WHERE user_id = ?'),
            ('goals', 'SELECT * FROM user_goals WHERE user_id = ?'),
            ('actions', 'SELECT * FROM action_plans WHERE user_id = ?'),
            ('learning_path', 'SELECT * FROM learning_paths WHERE user_id = ?'),
            ('feedback', 'SELECT * FROM user_feedback WHERE user_id = ?'),
            ('guide_tasks', 'SELECT * FROM guide_tasks WHERE user_id = ?'),
        ]:
            try:
                user_data[key] = [dict(r) for r in db.execute(sql, (uid,)).fetchall()]
            except Exception:
                pass

        for key, sql in [
            ('profile', 'SELECT * FROM user_profiles WHERE user_id = ?'),
            ('student_profile', 'SELECT * FROM student_profiles WHERE user_id = ?'),
            ('resume_health', 'SELECT * FROM resume_health WHERE user_id = ?'),
            ('preferences', 'SELECT * FROM user_preferences WHERE user_id = ?'),
            ('guide_profile', 'SELECT * FROM guide_profiles WHERE user_id = ?'),
        ]:
            try:
                row = db.execute(sql, (uid,)).fetchone()
                if row:
                    user_data[key] = dict(row)
            except Exception:
                pass

        return json.dumps(user_data, indent=2, default=str)

    @staticmethod
    def delete_user_data(user_id):
        """Delete all personal user data across every user-owned table and deactivate account."""
        db = get_db()
        uid = str(user_id)

        # Delete child goal_milestones via goal_id (goal_milestones has no user_id column)
        try:
            goal_ids = [r['id'] for r in db.execute('SELECT id FROM user_goals WHERE user_id = ?', (uid,)).fetchall()]
            for gid in goal_ids:
                db.execute('DELETE FROM goal_milestones WHERE goal_id = ?', (gid,))
        except Exception:
            pass

        tables_to_clear = [
            'submissions',
            'quick_analyses',
            'resume_drafts',
            'chat_history',
            'chatbot_analytics',
            'user_stats',
            'activity_log',
            'task_completion',
            'skill_progress',
            'user_project_progress',
            'user_journey_progress',
            'user_roadmap_step_progress',
            'user_interactions',
            'onboarding_progress',
            'user_preferences',
            'user_achievements',
            'user_goals',
            'subscriptions',
            'notification_queue',
            'career_timeline',
            'resume_health',
            'resume_sections',
            'skill_gap_analysis',
            'confidence_index',
            'weekly_checkins',
            'decision_support',
            'career_milestones',
            'application_readiness',
            'gdpr_consent_log',
            'student_profiles',
            'learning_paths',
            'resume_evolution_plans',
            'action_plans',
            'guidance_sessions',
            'user_profiles',
            'user_roadmap',
            'user_insights',
            'data_sync_log',
            'usage_tracking_daily',
            'usage_tracking_monthly',
            'user_feedback',
            'accessibility_usage',
            'guide_profiles',
            'guide_tasks',
        ]

        for table in tables_to_clear:
            try:
                db.execute(f'DELETE FROM {table} WHERE user_id = ?', (uid,))
            except Exception:
                pass

        # Anonymize and lock user account while respecting password_hash NOT NULL
        try:
            now = datetime.utcnow().isoformat()
            db.execute(
                '''UPDATE users
                   SET email = ?, password_hash = ?, full_name = 'Deleted User',
                       bio = '', career_interest = '', is_active = 0, updated_at = ?
                   WHERE id = ?''',
                (f'deleted_{user_id}_{int(datetime.utcnow().timestamp())}@invalid.local',
                 lock_account_password_hash(), now, int(user_id))
            )
            db.commit()
            return True
        except Exception:
            db.rollback()
            return False

    @staticmethod
    def log_consent(user_id, consent_type, version='1.0'):
        db = get_db()
        now = datetime.utcnow().isoformat()
        db.execute(
            '''INSERT INTO gdpr_consent_log (user_id, consent_type, version, agreed_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(user_id, consent_type) DO UPDATE SET
                   version = excluded.version, agreed_at = excluded.agreed_at''',
            (str(user_id), consent_type, version, now)
        )
        db.commit()


class ConsentManager:
    """Manage user consent and preferences."""

    CONSENT_TYPES = {
        'terms_of_service': 'Terms of Service - Required to use platform',
        'privacy_policy': 'Privacy Policy - How we handle your data',
        'marketing_emails': 'Marketing Emails - Receive updates about new features',
        'analytics': 'Analytics - Help us improve by tracking usage',
        'cookies': 'Cookies - Improve your experience with preferences',
        'data_processing': 'Data Processing - We process data as described'
    }

    @staticmethod
    def get_user_consent_status(user_id):
        db = get_db()
        consents = db.execute(
            '''SELECT consent_type, agreed_at, version
               FROM gdpr_consent_log
               WHERE user_id = ? AND agreed_at IS NOT NULL''',
            (str(user_id),)
        ).fetchall()
        return {c['consent_type']: dict(c) for c in consents}

    @staticmethod
    def update_consents(user_id, consents_dict):
        db = get_db()
        now = datetime.utcnow().isoformat()
        for consent_type, is_agreed in consents_dict.items():
            if consent_type not in ConsentManager.CONSENT_TYPES:
                continue
            db.execute(
                '''INSERT INTO gdpr_consent_log (user_id, consent_type, agreed_at, version)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(user_id, consent_type) DO UPDATE SET
                       agreed_at = excluded.agreed_at, version = excluded.version''',
                (str(user_id), consent_type, now if is_agreed else None, '1.0')
            )
        db.commit()
