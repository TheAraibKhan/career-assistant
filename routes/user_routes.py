"""User profile, feedback, and GDPR privacy routes."""
from flask import Blueprint, jsonify, request, session, Response
from services.user_experience import UserOnboarding, PersonalizationEngine, FeedbackSystem
from services.accessibility import GDPRCompliance, ConsentManager, AccessibilityManager
from services.auth_service import login_required, get_authenticated_user_id

user_bp = Blueprint('user', __name__, url_prefix='/api/user')


@user_bp.route('/onboarding-progress', methods=['GET'])
@login_required
def get_onboarding_progress():
    user_id = get_authenticated_user_id()
    progress = UserOnboarding.get_onboarding_progress(user_id)
    return jsonify({'success': True, 'data': progress})


@user_bp.route('/onboarding-step', methods=['POST'])
@login_required
def update_onboarding_step():
    user_id = get_authenticated_user_id()
    data = request.get_json(silent=True) or {}
    step_id = data.get('step_id')
    completed = bool(data.get('completed', True))
    if not step_id:
        return jsonify({'success': False, 'error': 'step_id is required'}), 400
    progress = UserOnboarding.update_onboarding_step(user_id, step_id, completed)
    return jsonify({'success': True, 'data': progress})


@user_bp.route('/preferences', methods=['GET'])
@login_required
def get_preferences():
    user_id = get_authenticated_user_id()
    prefs = PersonalizationEngine.get_user_preferences(user_id)
    return jsonify({'success': True, 'data': prefs})


@user_bp.route('/preferences', methods=['POST'])
@login_required
def update_preferences():
    user_id = get_authenticated_user_id()
    data = request.get_json(silent=True) or {}
    prefs = PersonalizationEngine.update_user_preferences(user_id, data)
    UserOnboarding.update_onboarding_step(user_id, 'preferences', True)
    return jsonify({'success': True, 'data': prefs})


@user_bp.route('/recommendations', methods=['GET'])
@login_required
def get_recommendations():
    user_id = get_authenticated_user_id()
    from services.profile_service import get_user_profile
    profile = get_user_profile(user_id)
    prefs = PersonalizationEngine.get_user_preferences(user_id)
    recs = PersonalizationEngine.generate_personalized_recommendations(user_id, profile['stats'], prefs)
    return jsonify({'success': True, 'data': recs})


@user_bp.route('/feedback', methods=['POST'])
def submit_feedback():
    user_id = get_authenticated_user_id()
    data = request.get_json(silent=True) or {}
    feedback_text = str(data.get('feedback_text', '')).strip()
    rating = data.get('rating')
    feature = data.get('feature')
    if len(feedback_text) < 3:
        return jsonify({'success': False, 'error': 'Please share at least a few words of feedback.'}), 400
    if rating is not None:
        try:
            rating = max(1, min(5, int(rating)))
        except (ValueError, TypeError):
            rating = None
    FeedbackSystem.submit_feedback(user_id, feedback_text, rating, feature)
    return jsonify({'success': True, 'message': 'Thank you — your feedback has been recorded.'})


@user_bp.route('/consent', methods=['GET'])
@login_required
def get_consent():
    user_id = get_authenticated_user_id()
    status = ConsentManager.get_user_consent_status(user_id)
    return jsonify({'success': True, 'data': status})


@user_bp.route('/consent', methods=['POST'])
@login_required
def update_consent():
    user_id = get_authenticated_user_id()
    data = request.get_json(silent=True) or {}
    consents = data.get('consents', {})
    if not isinstance(consents, dict):
        return jsonify({'success': False, 'error': 'consents must be a JSON object'}), 400
    ConsentManager.update_consents(user_id, consents)
    return jsonify({'success': True, 'data': ConsentManager.get_user_consent_status(user_id)})


@user_bp.route('/export-data', methods=['GET'])
@login_required
def export_user_data():
    user_id = get_authenticated_user_id()
    data_json = GDPRCompliance.export_user_data(user_id)
    return Response(
        data_json,
        mimetype='application/json',
        headers={'Content-Disposition': 'attachment; filename="career-assistant-data-export.json"'}
    )


@user_bp.route('/delete-account', methods=['POST'])
@login_required
def delete_account():
    user_id = get_authenticated_user_id()
    data = request.get_json(silent=True) or {}
    if data.get('confirm') != 'DELETE':
        return jsonify({'success': False, 'error': 'Type DELETE to confirm permanent account deletion.'}), 400
    ok = GDPRCompliance.delete_user_data(user_id)
    if ok:
        for key in ('user_id', 'authenticated', 'session_token', 'chat_session_id'):
            session.pop(key, None)
        return jsonify({'success': True, 'message': 'Account and personal data deleted.'})
    return jsonify({'success': False, 'error': 'Could not delete account. Please try again.'}), 500


@user_bp.route('/accessibility-checklist', methods=['GET'])
def get_accessibility_checklist():
    return jsonify({'success': True, 'data': AccessibilityManager.get_accessibility_checklist()})
