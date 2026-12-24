"""Guidance Blueprint - Personalized student guidance, skill gaps, learning paths, actions, and resume evolution."""
import json
from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, jsonify, flash
from services.auth_service import login_required, get_authenticated_user_id, get_user_by_id, get_safe_user_dict
from services.student_profile_service import StudentProfileService, suggest_next_steps
from services.skill_gap_analyzer import SkillGapAnalyzer
from services.learning_path_generator import LearningPathGenerator
from services.action_guidance_service import ActionGuidanceService
from services.guidance_orchestrator import GuidanceOrchestrator
from services.profile_service import get_user_profile

guidance_bp = Blueprint('guidance', __name__, url_prefix='/guidance')


@guidance_bp.route('', methods=['GET'])
@guidance_bp.route('/', methods=['GET'])
@login_required
def guidance_home():
    user_id = get_authenticated_user_id()
    profile = StudentProfileService.get_profile(user_id)
    has_profile = profile is not None

    if not has_profile:
        # Check if workspace profile exists; if not, show clear onboarding CTA
        return render_template('guidance/onboarding.html', needs_setup=True, user_id=user_id)

    summary = GuidanceOrchestrator.get_guidance_summary(user_id)
    next_steps = suggest_next_steps(profile)
    return render_template(
        'guidance/dashboard.html',
        profile=profile,
        summary=summary,
        next_steps=next_steps,
    )


@guidance_bp.route('/onboarding', methods=['GET', 'POST'])
@login_required
def onboarding():
    user_id = get_authenticated_user_id()
    existing = StudentProfileService.get_profile(user_id)

    if request.method == 'POST':
        education_level = request.form.get('education_level', 'bachelors')
        interests = request.form.getlist('interests')
        current_skills_raw = request.form.get('current_skills', '')
        current_skills = [s.strip() for s in current_skills_raw.split(',') if s.strip()]
        career_goals = request.form.get('career_goals', '').strip()
        experience_level = request.form.get('experience_level', 'beginner')
        confusion_areas = request.form.getlist('confusion_areas')
        learning_style = request.form.get('learning_style', 'hands-on')
        try:
            hours = max(1, min(60, int(request.form.get('available_hours_per_week', 10))))
        except (ValueError, TypeError):
            hours = 10
        try:
            timeline = max(1, min(36, int(request.form.get('target_timeline_months', 6))))
        except (ValueError, TypeError):
            timeline = 6

        ok = StudentProfileService.create_profile(
            user_id=user_id,
            education_level=education_level,
            interests=interests or ['tech'],
            current_skills=current_skills or ['Communication'],
            career_goals=career_goals or 'Software Engineer',
            experience_level=experience_level,
            confusion_areas=confusion_areas,
            learning_style=learning_style,
            available_hours_per_week=hours,
            target_timeline_months=timeline,
        )
        if ok:
            # Generate initial guidance artifacts right away
            full_profile = StudentProfileService.get_profile(user_id)
            gaps = SkillGapAnalyzer.analyze_gaps(user_id, full_profile)
            if gaps:
                path = LearningPathGenerator.generate_learning_path(user_id, full_profile, gaps)
                if path:
                    ActionGuidanceService.generate_action_plan(user_id, full_profile, gaps, path)
            flash('Guidance profile saved. Your learning path and action plan are ready.', 'success')
            return redirect(url_for('guidance.guidance_home'))
        else:
            flash('Could not save your profile. Please try again.', 'error')

    return render_template('guidance/onboarding.html', existing=existing, needs_setup=(existing is None), user_id=user_id)


def _fallback_profile(user_id):
    user_row = get_user_by_id(user_id)
    u = get_safe_user_dict(user_row) or {}
    interest = u.get('career_interest') or 'software engineering'
    return {
        'user_id': str(user_id),
        'education_level': 'bachelors',
        'interests': ['tech'],
        'current_skills': [],
        'career_goals': interest,
        'experience_level': u.get('experience_level') or 'beginner',
        'confusion_areas': [],
        'learning_style': 'hands-on',
        'available_hours_per_week': 10,
        'target_timeline_months': 6,
    }


@guidance_bp.route('/gaps', methods=['GET', 'POST'])
@login_required
def skill_gaps():
    user_id = get_authenticated_user_id()
    profile = StudentProfileService.get_profile(user_id) or _fallback_profile(user_id)

    if request.method == 'POST':
        gaps = SkillGapAnalyzer.analyze_gaps(user_id, profile)
        flash('Skill gaps updated from your profile.', 'success')
        return redirect(url_for('guidance.skill_gaps'))
    else:
        gaps = SkillGapAnalyzer.get_gap_analysis(user_id)
        if not gaps and profile.get('current_skills'):
            gaps = SkillGapAnalyzer.analyze_gaps(user_id, profile)
        elif not gaps:
            gaps = SkillGapAnalyzer.analyze_gaps(user_id, profile)

    formatted_core = [SkillGapAnalyzer.format_gap_explanation(g) for g in (gaps or {}).get('core_gaps', [])]
    formatted_supporting = [SkillGapAnalyzer.format_gap_explanation(g) for g in (gaps or {}).get('supporting_gaps', [])]

    return render_template(
        'guidance/skill_gaps.html',
        profile=profile,
        gaps=gaps,
        core_gaps=formatted_core,
        supporting_gaps=formatted_supporting,
    )


@guidance_bp.route('/learning-path', methods=['GET', 'POST'])
@login_required
def learning_path():
    user_id = get_authenticated_user_id()
    profile = StudentProfileService.get_profile(user_id) or _fallback_profile(user_id)

    if request.method == 'POST':
        gaps = SkillGapAnalyzer.get_gap_analysis(user_id) or SkillGapAnalyzer.analyze_gaps(user_id, profile)
        path = LearningPathGenerator.generate_learning_path(user_id, profile, gaps)
        if path:
            ActionGuidanceService.generate_action_plan(user_id, profile, gaps, path)
        flash('Learning path refreshed.', 'success')
        return redirect(url_for('guidance.learning_path'))
    else:
        path = LearningPathGenerator.get_learning_path(user_id)
        if not path:
            gaps = SkillGapAnalyzer.get_gap_analysis(user_id) or SkillGapAnalyzer.analyze_gaps(user_id, profile)
            path = LearningPathGenerator.generate_learning_path(user_id, profile, gaps)

    progress = LearningPathGenerator.get_learning_progress(user_id)
    return render_template(
        'guidance/learning_path.html',
        profile=profile,
        learning_path=path or [],
        progress=progress,
    )


@guidance_bp.route('/actions', methods=['GET', 'POST'])
@login_required
def actions():
    user_id = get_authenticated_user_id()
    profile = StudentProfileService.get_profile(user_id) or _fallback_profile(user_id)

    if request.method == 'POST':
        gaps = SkillGapAnalyzer.get_gap_analysis(user_id) or SkillGapAnalyzer.analyze_gaps(user_id, profile)
        path = LearningPathGenerator.get_learning_path(user_id) or LearningPathGenerator.generate_learning_path(user_id, profile, gaps)
        ActionGuidanceService.generate_action_plan(user_id, profile, gaps, path or [])
        flash('Action plan updated while keeping completed items intact.', 'success')
        return redirect(url_for('guidance.actions'))
    else:
        plan = ActionGuidanceService.get_action_plan(user_id)
        if not plan:
            gaps = SkillGapAnalyzer.get_gap_analysis(user_id) or SkillGapAnalyzer.analyze_gaps(user_id, profile)
            path = LearningPathGenerator.get_learning_path(user_id) or LearningPathGenerator.generate_learning_path(user_id, profile, gaps)
            ActionGuidanceService.generate_action_plan(user_id, profile, gaps, path or [])
            plan = ActionGuidanceService.get_action_plan(user_id)

    return render_template('guidance/actions.html', profile=profile, plan=plan or {'today': [], 'this_week': [], 'this_month': []})


@guidance_bp.route('/resume-evolution', methods=['GET', 'POST'])
@login_required
def resume_evolution():
    user_id = get_authenticated_user_id()
    uid = str(user_id)
    db_profile = StudentProfileService.get_profile(user_id)
    ws_profile = get_user_profile(user_id)
    from database.db import get_db
    db = get_db()

    plan_row = db.execute('SELECT * FROM resume_evolution_plans WHERE user_id = ?', (uid,)).fetchone()
    plan = dict(plan_row) if plan_row else None
    if plan:
        for k in ('phase_1_actions', 'phase_2_actions', 'phase_3_actions', 'proof_and_projects'):
            if plan.get(k):
                try:
                    plan[k] = json.loads(plan[k])
                except Exception:
                    plan[k] = []

    active_profile = db_profile or {
        'education_level': 'bachelors',
        'experience_level': ws_profile['user'].get('experience_level', 'beginner'),
        'current_skills': ws_profile['profile'].get('skills', []),
        'career_goals': (ws_profile['profile'].get('goals') or ['Target Role'])[0],
    }

    return render_template(
        'guidance/resume_evolution.html',
        profile=active_profile,
        ws_profile=ws_profile,
        plan=plan,
    )


# =====================================================================
# GUIDANCE API ENDPOINTS (strictly authenticated & user-scoped)
# =====================================================================

@guidance_bp.route('/api/profile', methods=['GET'])
@login_required
def api_get_profile():
    user_id = get_authenticated_user_id()
    profile = StudentProfileService.get_profile(user_id)
    if not profile:
        return jsonify({'success': False, 'error': 'Profile not found'}), 404
    return jsonify({'success': True, 'profile': profile})


@guidance_bp.route('/api/gaps', methods=['GET'])
@login_required
def api_get_gaps():
    user_id = get_authenticated_user_id()
    gaps = SkillGapAnalyzer.get_gap_analysis(user_id)
    if not gaps:
        profile = StudentProfileService.get_profile(user_id)
        if profile:
            gaps = SkillGapAnalyzer.analyze_gaps(user_id, profile)
    return jsonify({'success': True, 'gaps': gaps or {'core_gaps': [], 'supporting_gaps': [], 'strengths': [], 'summary': ''}})


@guidance_bp.route('/api/learning-path', methods=['GET'])
@login_required
def api_get_learning_path():
    user_id = get_authenticated_user_id()
    path = LearningPathGenerator.get_learning_path(user_id)
    progress = LearningPathGenerator.get_learning_progress(user_id)
    return jsonify({'success': True, 'learning_path': path or [], 'progress': progress})


@guidance_bp.route('/api/learning-path/complete', methods=['POST'])
@login_required
def api_complete_skill():
    user_id = get_authenticated_user_id()
    data = request.get_json(silent=True) or {}
    skill_area = data.get('skill_area')
    if not skill_area:
        return jsonify({'success': False, 'error': 'skill_area is required'}), 400
    ok = LearningPathGenerator.mark_skill_complete(user_id, skill_area)
    progress = LearningPathGenerator.get_learning_progress(user_id)
    return jsonify({'success': ok, 'progress': progress})


@guidance_bp.route('/api/actions', methods=['GET'])
@login_required
def api_get_actions():
    user_id = get_authenticated_user_id()
    plan = ActionGuidanceService.get_action_plan(user_id) or {'today': [], 'this_week': [], 'this_month': []}
    return jsonify({'success': True, 'actions': plan})


@guidance_bp.route('/api/actions/complete', methods=['POST'])
@login_required
def api_complete_action():
    user_id = get_authenticated_user_id()
    data = request.get_json(silent=True) or {}
    action_id = data.get('action_id')
    if not action_id:
        return jsonify({'success': False, 'error': 'action_id is required'}), 400
    try:
        aid = int(action_id)
    except (ValueError, TypeError):
        return jsonify({'success': False, 'error': 'Invalid action_id'}), 400

    from services.data_sync import sync_action_completion
    try:
        sync_action_completion(user_id, aid)
        return jsonify({'success': True, 'actions': ActionGuidanceService.get_action_plan(user_id)})
    except Exception:
        ok = ActionGuidanceService.mark_action_complete(user_id, aid)
        return jsonify({'success': ok, 'actions': ActionGuidanceService.get_action_plan(user_id)})
