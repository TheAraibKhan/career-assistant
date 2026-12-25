"""Home, Start (profile setup), and Resume check routes."""
import json
import os
import secrets
from flask import Blueprint, render_template, request, url_for, jsonify, current_app
from werkzeug.utils import secure_filename

from database.db import get_db
from services.auth_service import login_required, get_authenticated_user_id
from services.profile_service import get_user_profile, update_user_profile
from services.ats_scorer import score_ats
from services.resume_parser_saas import parse_resume_text
from services.resume_analysis_enhanced import ResumeTextExtractor, parse_resume
from services.analysis_pipeline import run_full_pipeline
from services.user_experience import UserOnboarding
from services import plan_service, catalog

career_ai_bp = Blueprint('career_ai', __name__)

ALLOWED_RESUME_EXTS = {'pdf', 'docx', 'txt', 'doc'}
MAX_RESUME_BYTES = 8 * 1024 * 1024  # 8 MB


def _safe_json(val, default):
    if not val:
        return default
    try:
        return json.loads(val)
    except Exception:
        return default


def _handle_resume_upload_request():
    """Core shared resume upload analysis (safe for guests & persists when authenticated)."""
    user_id = get_authenticated_user_id()
    target_role = str(request.form.get('target_role') or request.form.get('role') or '').strip()

    uploaded = request.files.get('resume') or request.files.get('resume_file')
    pasted_text = str(request.form.get('resume_text') or '').strip()

    text = ''
    filename = 'pasted_resume.txt'
    temp_path = None

    try:
        if uploaded and uploaded.filename:
            filename = secure_filename(uploaded.filename)
            ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
            if ext not in ALLOWED_RESUME_EXTS:
                return jsonify({'success': False, 'error': 'Unsupported file format. Please upload PDF, DOCX, or TXT.'}), 400
            raw_bytes = uploaded.read()
            if len(raw_bytes) > MAX_RESUME_BYTES:
                return jsonify({'success': False, 'error': 'File is too large (max 8 MB).'}), 400
            upload_dir = current_app.config.get('UPLOAD_FOLDER') or os.path.join(current_app.root_path, 'uploads')
            os.makedirs(upload_dir, exist_ok=True)
            temp_path = os.path.join(upload_dir, f"tmp_{secrets.token_hex(6)}_{filename}")
            with open(temp_path, 'wb') as f:
                f.write(raw_bytes)
            text, warnings = ResumeTextExtractor.extract_from_file(temp_path)
            if not text:
                return jsonify({'success': False, 'error': '; '.join(warnings) or 'Could not extract readable text from this file.'}), 400
        elif pasted_text:
            if len(pasted_text) < 40:
                return jsonify({'success': False, 'error': 'Please paste at least 40 characters of resume text to analyze.'}), 400
            text = pasted_text
        else:
            return jsonify({'success': False, 'error': 'Upload a resume file (PDF, DOCX, TXT) or paste your resume text.'}), 400

        # Parse & score
        parsed_basic = parse_resume_text(text)
        ats_res = score_ats(text)
        full_res = parse_resume(text)
        quality_score = int((ats_res.get('ats_score', 0) * 0.6) + (full_res.get('overall_score', 0) * 0.4))

        # Keyword match against target role if specified
        role_match = None
        if target_role:
            t_low = target_role.lower().strip()
            matched_role = next(
                (r for r in catalog.ROLES if t_low == r['name'].lower() or t_low == r['id']),
                None
            )
            role_info = {
                'role': matched_role['name'] if matched_role else target_role,
                'required_skills': list(matched_role['skills']) if matched_role else ['Python', 'SQL', 'Git', 'REST APIs'],
            }
            req = (role_info or {}).get('required_skills', [])
            all_found = [s.lower() for s in (full_res.get('skills', []) + parsed_basic.get('skills', []))]
            matched = [s for s in req if any(s.lower() in fs or fs in s.lower() for fs in all_found)]
            missing = [s for s in req if s not in matched]
            role_match = {
                'target_role': (role_info or {}).get('role', target_role),
                'matched_skills': matched,
                'missing_skills': missing,
                'match_percentage': int((len(matched) / max(1, len(req))) * 100),
            }

        recommendations = list(full_res.get('recommendations', []))
        if role_match and role_match['missing_skills']:
            recommendations.insert(0, f"Add demonstrable experience or project proof for target-role skills: {', '.join(role_match['missing_skills'][:5])}.")

        response_payload = {
            'filename': filename,
            'ats_score': ats_res.get('ats_score', 0),
            'overall_score': quality_score,
            'breakdown': full_res.get('breakdown', {}),
            'ats_details': ats_res,
            'skills_found': list(dict.fromkeys(full_res.get('skills', []) + parsed_basic.get('skills', []))),
            'experience_years': parsed_basic.get('experience_years', 0),
            'education': parsed_basic.get('education', []),
            'recommendations': recommendations,
            'priority_gaps': full_res.get('priority_gaps', []),
            'role_match': role_match,
            'word_count': len(text.split()),
        }

        if user_id is not None:
            db = get_db()
            update_user_profile(user_id, {
                'resume_data': {
                    'resume_text': text[:5000],
                    'ats_score': ats_res.get('ats_score', 0),
                    'overall_score': quality_score,
                    'skills': response_payload['skills_found'],
                    'recommendations': recommendations,
                    'target_role': target_role or (role_match['target_role'] if role_match else ''),
                    'formatting_score': full_res.get('breakdown', {}).get('format', 0),
                    'keyword_score': full_res.get('breakdown', {}).get('keywords', 0),
                    'completeness_score': full_res.get('breakdown', {}).get('completeness', 0),
                }
            })
            run_full_pipeline(db, str(user_id), parsed_basic, ats_res, quality_score, target_role or None)
            UserOnboarding.update_onboarding_step(user_id, 'resume', True)
            response_payload['saved_to_profile'] = True
        else:
            response_payload['saved_to_profile'] = False

        return jsonify({'success': True, 'result': response_payload})
    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass


@career_ai_bp.route('/app', methods=['GET'])
@login_required
def dashboard():
    uid = str(get_authenticated_user_id())
    snap = plan_service.snapshot(uid)
    return render_template('career_ai/dashboard.html', snap=snap)


@career_ai_bp.route('/app/start', methods=['GET', 'POST'])
@login_required
def onboarding():
    user_id = get_authenticated_user_id()
    profile = get_user_profile(user_id)
    if request.method == 'POST':
        interests = request.form.getlist('interests')
        phase = request.form.get('phase', 'college')
        goals = request.form.getlist('goals')
        guide_role = (request.form.get('guide_role') or '').strip()
        if guide_role:
            # Start form of the career guide: job, ticked skills and hours per week
            try:
                role_id, clean_skills, hours = plan_service.validate_profile(
                    guide_role,
                    request.form.getlist('guide_skills'),
                    request.form.get('hours_per_week', ''),
                )
            except ValueError as e:
                return jsonify({'success': False, 'error': str(e)}), 400
            skills = clean_skills
            daily_time = max(1, min(8, round(hours / 7)))
        else:
            # Older form with free-text skills (kept so existing saves still work)
            skills = [s.strip() for s in request.form.get('skills', '').split(',') if s.strip()]
            try:
                daily_time = max(1, min(8, int(request.form.get('daily_time', 1))))
            except (ValueError, TypeError):
                daily_time = 1
        update_user_profile(user_id, {
            'interests': interests or ['Tech'],
            'skills': skills or ['Python'],
            'phase': phase,
            'goals': goals or ['Land first role'],
            'daily_time': daily_time,
        })
        if guide_role:
            plan_service.save_profile(str(user_id), role_id, clean_skills, hours)
        UserOnboarding.update_onboarding_step(user_id, 'profile', True)
        return jsonify({'success': True, 'redirect': url_for('career_ai.dashboard')})
    snap = plan_service.snapshot(str(user_id))
    return render_template(
        'career_ai/onboarding.html', profile=profile, snap=snap,
        roles=catalog.ROLES, all_skills=catalog.all_skills(),
    )


@career_ai_bp.route('/app/resume-lab', methods=['GET'])
@login_required
def resume_lab():
    user_id = get_authenticated_user_id()
    uid = str(user_id)
    profile = get_user_profile(user_id)
    db = get_db()
    analyses = [
        dict(r) for r in db.execute(
            'SELECT id, target_role, ats_score, overall_score, skills_found, created_at FROM quick_analyses WHERE user_id = ? ORDER BY created_at DESC LIMIT 6',
            (uid,)
        ).fetchall()
    ]
    for a in analyses:
        a['skills_found'] = _safe_json(a['skills_found'], [])
    return render_template(
        'career_ai/resume_lab.html',
        profile=profile,
        resume_data=profile['resume_data'],
        analyses=analyses,
    )


@career_ai_bp.route('/app/resume-lab/analyze', methods=['POST'])
@login_required
def resume_lab_analyze():
    return _handle_resume_upload_request()


@career_ai_bp.route('/app/resume-lab/analyze-text', methods=['POST'])
def resume_lab_analyze_text():
    """Score pasted resume text. Guests can use it; signed-in results are saved to the profile."""
    return _handle_resume_upload_request()
