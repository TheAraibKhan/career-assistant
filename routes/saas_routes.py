"""SaaS usage tracking, subscription tiers, and plan management routes."""
from flask import Blueprint, jsonify, request
from services.saas_service import UsageTracker, SubscriptionManager
from services.auth_service import login_required, get_authenticated_user_id

saas_bp = Blueprint('saas', __name__, url_prefix='/api/saas')


@saas_bp.route('/tiers', methods=['GET'])
def get_tiers():
    return jsonify({
        'success': True,
        'tiers': {
            'free': UsageTracker.get_tier_limits('free'),
            'pro': UsageTracker.get_tier_limits('pro'),
            'business': UsageTracker.get_tier_limits('business'),
        }
    })


@saas_bp.route('/usage', methods=['GET'])
@login_required
def get_usage():
    user_id = get_authenticated_user_id()
    sub = SubscriptionManager.get_subscription(user_id)
    tier = sub.get('tier', 'free')
    summary = UsageTracker.get_usage_summary(user_id, tier)
    return jsonify({'success': True, 'usage': summary, 'subscription': sub})


@saas_bp.route('/subscription', methods=['GET'])
@login_required
def get_subscription():
    user_id = get_authenticated_user_id()
    sub = SubscriptionManager.get_subscription(user_id)
    return jsonify({'success': True, 'subscription': sub})


@saas_bp.route('/upgrade', methods=['POST'])
@login_required
def upgrade_tier():
    user_id = get_authenticated_user_id()
    data = request.get_json(silent=True) or {}
    new_tier = str(data.get('tier', '')).lower().strip()
    ok, msg = SubscriptionManager.upgrade_tier(user_id, new_tier)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg, 'subscription': SubscriptionManager.get_subscription(user_id)})


@saas_bp.route('/start-trial', methods=['POST'])
@login_required
def start_trial():
    user_id = get_authenticated_user_id()
    res = SubscriptionManager.start_trial(user_id)
    return jsonify({'success': True, 'data': res})


@saas_bp.route('/cancel', methods=['POST'])
@login_required
def cancel_subscription():
    user_id = get_authenticated_user_id()
    ok, msg = SubscriptionManager.cancel_subscription(user_id)
    return jsonify({'success': ok, 'message': msg})
