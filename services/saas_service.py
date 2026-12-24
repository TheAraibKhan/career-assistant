"""SaaS usage tracking, tier limits, and feature flags."""
from datetime import datetime
import json
from database.db import get_db


class UsageTracker:
    """Track and enforce daily/monthly usage limits across free/pro/business tiers."""

    @staticmethod
    def get_tier_limits(tier='free'):
        db = get_db()
        result = db.execute('SELECT * FROM tier_config WHERE tier = ?', (tier,)).fetchone()
        if result:
            return dict(result)
        defaults = {
            'free': {'tier': 'free', 'career_analyses_limit': 10, 'resume_uploads_limit': 5, 'chatbot_messages_limit': 50, 'features_json': json.dumps({'resume_parser': True, 'premium_insights': False, 'export': True}), 'price_monthly': 0.0},
            'pro': {'tier': 'pro', 'career_analyses_limit': 200, 'resume_uploads_limit': 100, 'chatbot_messages_limit': 1000, 'features_json': json.dumps({'resume_parser': True, 'premium_insights': True, 'export': True}), 'price_monthly': 12.0},
            'business': {'tier': 'business', 'career_analyses_limit': 999999, 'resume_uploads_limit': 999999, 'chatbot_messages_limit': 999999, 'features_json': json.dumps({'resume_parser': True, 'premium_insights': True, 'export': True, 'team_management': True}), 'price_monthly': 29.0},
        }
        return defaults.get(tier, defaults['free'])

    @staticmethod
    def can_use_feature(user_id, feature_type, tier='free'):
        limits = UsageTracker.get_tier_limits(tier)
        today = datetime.utcnow().strftime('%Y-%m-%d')
        db = get_db()
        uid = str(user_id)

        field_map = {
            'career_analysis': ('career_analyses_used', 'career_analyses_limit'),
            'resume_upload': ('resume_uploads_used', 'resume_uploads_limit'),
            'chatbot_message': ('chatbot_messages_used', 'chatbot_messages_limit'),
        }
        if feature_type not in field_map:
            return False, 'Unknown feature'

        used_col, limit_col = field_map[feature_type]
        limit = limits[limit_col]
        daily = db.execute(
            f'SELECT {used_col} FROM usage_tracking_daily WHERE user_id = ? AND date = ?',
            (uid, today)
        ).fetchone()
        used = daily[used_col] if daily else 0

        if used >= limit:
            return False, f'Daily limit reached for {feature_type.replace("_", " ")} ({used}/{limit}).'
        return True, f'{used}/{limit} used today'

    @staticmethod
    def increment_usage(user_id, feature_type):
        today = datetime.utcnow().strftime('%Y-%m-%d')
        year_month = datetime.utcnow().strftime('%Y-%m')
        now = datetime.utcnow().isoformat()
        db = get_db()
        uid = str(user_id)

        col_map = {
            'career_analysis': 'career_analyses_used',
            'resume_upload': 'resume_uploads_used',
            'chatbot_message': 'chatbot_messages_used',
        }
        col = col_map.get(feature_type)
        if not col:
            return False

        db.execute(
            'INSERT OR IGNORE INTO usage_tracking_daily (user_id, date, created_at) VALUES (?, ?, ?)',
            (uid, today, now)
        )
        db.execute(f'UPDATE usage_tracking_daily SET {col} = {col} + 1 WHERE user_id = ? AND date = ?', (uid, today))

        db.execute(
            'INSERT OR IGNORE INTO usage_tracking_monthly (user_id, year_month, created_at) VALUES (?, ?, ?)',
            (uid, year_month, now)
        )
        db.execute(f'UPDATE usage_tracking_monthly SET {col} = {col} + 1 WHERE user_id = ? AND year_month = ?', (uid, year_month))
        db.commit()
        return True

    @staticmethod
    def get_usage_summary(user_id, tier='free'):
        today = datetime.utcnow().strftime('%Y-%m-%d')
        db = get_db()
        uid = str(user_id)
        limits = UsageTracker.get_tier_limits(tier)
        daily = db.execute('SELECT * FROM usage_tracking_daily WHERE user_id = ? AND date = ?', (uid, today)).fetchone()

        ca_used = daily['career_analyses_used'] if daily else 0
        ru_used = daily['resume_uploads_used'] if daily else 0
        cb_used = daily['chatbot_messages_used'] if daily else 0

        return {
            'tier': tier,
            'career_analyses': {'used': ca_used, 'limit': limits['career_analyses_limit'], 'remaining': max(0, limits['career_analyses_limit'] - ca_used)},
            'resume_uploads': {'used': ru_used, 'limit': limits['resume_uploads_limit'], 'remaining': max(0, limits['resume_uploads_limit'] - ru_used)},
            'chatbot_messages': {'used': cb_used, 'limit': limits['chatbot_messages_limit'], 'remaining': max(0, limits['chatbot_messages_limit'] - cb_used)},
        }


class SubscriptionManager:
    """Manage user tiers and subscriptions cleanly."""

    @staticmethod
    def create_subscription(user_id, tier='free'):
        db = get_db()
        uid = str(user_id)
        now = datetime.utcnow().isoformat()
        db.execute(
            '''INSERT INTO subscriptions (user_id, tier, status, current_period_start, created_at, updated_at)
               VALUES (?, ?, 'active', ?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET tier = excluded.tier, updated_at = excluded.updated_at''',
            (uid, tier, now, now, now)
        )
        db.commit()
        return {'user_id': uid, 'tier': tier, 'status': 'active'}

    @staticmethod
    def get_subscription(user_id):
        db = get_db()
        sub = db.execute('SELECT * FROM subscriptions WHERE user_id = ?', (str(user_id),)).fetchone()
        if sub:
            return dict(sub)
        return {'user_id': str(user_id), 'tier': 'free', 'status': 'active'}

    @staticmethod
    def upgrade_tier(user_id, new_tier):
        if new_tier not in ('free', 'pro', 'business'):
            return False, 'Invalid tier'
        db = get_db()
        uid = str(user_id)
        now = datetime.utcnow().isoformat()
        is_prem = 1 if new_tier in ('pro', 'business') else 0
        db.execute('UPDATE users SET tier = ?, is_premium = ?, updated_at = ? WHERE id = ?', (new_tier, is_prem, now, int(user_id)))
        db.execute(
            '''INSERT INTO subscriptions (user_id, tier, status, current_period_start, updated_at, created_at)
               VALUES (?, ?, 'active', ?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET tier = excluded.tier, status = 'active', updated_at = excluded.updated_at''',
            (uid, new_tier, now, now, now)
        )
        db.commit()
        return True, f'Plan updated to {new_tier}'

    @staticmethod
    def start_trial(user_id):
        db = get_db()
        uid = str(user_id)
        now = datetime.utcnow().isoformat()
        from datetime import timedelta
        ends = (datetime.utcnow() + timedelta(days=7)).isoformat()
        db.execute(
            '''INSERT INTO subscriptions (user_id, tier, status, trial_started_at, trial_ends_at, current_period_start, updated_at, created_at)
               VALUES (?, 'pro', 'trialing', ?, ?, ?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET tier = 'pro', status = 'trialing', trial_started_at = excluded.trial_started_at, trial_ends_at = excluded.trial_ends_at, updated_at = excluded.updated_at''',
            (uid, now, ends, now, now, now)
        )
        db.execute('UPDATE users SET tier = ?, is_premium = 1, updated_at = ? WHERE id = ?', ('pro', now, int(user_id)))
        db.commit()
        return {'success': True, 'tier': 'pro', 'trial_ends_at': ends}

    @staticmethod
    def cancel_subscription(user_id):
        return SubscriptionManager.upgrade_tier(user_id, 'free')
