"""Home, Start (profile setup), and Resume check routes."""
import json
import os
import re
import secrets
from flask import Blueprint, render_template, request, url_for, jsonify, current_app
from werkzeug.utils import secure_filename

from database.db import get_db
from services.auth_service import (
    login_required, get_authenticated_user_id,
    is_login_rate_limited, record_failed_login,
)
from services.profile_service import get_user_profile, update_user_profile
from services.ats_scorer import score_ats
from services.resume_parser_saas import parse_resume_text
from services.resume_analysis_enhanced import ResumeTextExtractor, parse_resume
from services.analysis_pipeline import run_full_pipeline
from services.user_experience import UserOnboarding
from services import plan_service, catalog, guide_rules

career_ai_bp = Blueprint('career_ai', __name__)

ALLOWED_RESUME_EXTS = {'pdf', 'docx', 'txt'}
MAX_RESUME_BYTES = 8 * 1024 * 1024  # 8 MB

_JD_STOPWORDS = {
    'about', 'above', 'across', 'after', 'again', 'against', 'all', 'also', 'and', 'any',
    'are', 'based', 'been', 'being', 'both', 'build', 'building', 'but', 'can', 'candidate',
    'collaborate', 'company', 'create', 'current', 'degree', 'design', 'develop', 'developing',
    'different', 'each', 'engineer', 'engineering', 'entry', 'environment', 'equal', 'every',
    'excellent', 'experience', 'familiarity', 'fast', 'for', 'from', 'full', 'good', 'great',
    'have', 'help', 'high', 'ideal', 'including', 'intern', 'internship', 'into', 'job', 'join',
    'junior', 'knowledge', 'large', 'learn', 'learning', 'level', 'looking', 'make', 'more',
    'must', 'new', 'not', 'opportunity', 'other', 'our', 'part', 'people', 'plus', 'position',
    'preferred', 'problem', 'product', 'projects', 'qualifications', 'quality', 'related',
    'required', 'requirements', 'responsibilities', 'role', 'scale', 'seeking', 'skills',
    'software', 'solutions', 'some', 'strong', 'student', 'support', 'systems', 'team',
    'teams', 'technical', 'technologies', 'technology', 'that', 'the', 'their', 'them', 'they',
    'this', 'through', 'time', 'tools', 'understanding', 'using', 'very', 'want', 'well',
    'what', 'when', 'where', 'which', 'while', 'who', 'will', 'with', 'within', 'without',
    'work', 'working', 'world', 'write', 'writing', 'year', 'years', 'you', 'your',
}


def _safe_json(val, default):
    if not val:
        return default
    try:
        return json.loads(val)
    except Exception:
        return default


def _validate_resume_magic_bytes(ext, raw_bytes):
    """Verify uploaded file content matches declared extension."""
    if not raw_bytes:
        return False
    if ext == 'pdf':
        return raw_bytes.lstrip()[:5] == b'%PDF-'
    if ext == 'docx':
        return raw_bytes[:4] in (b'PK\x03\x04', b'PK\x05\x06', b'PK\x07\x08')
    if ext == 'txt':
        if b'\x00' in raw_bytes[:4096]:
            return False
        try:
            raw_bytes[:8192].decode('utf-8')
        except UnicodeDecodeError:
            try:
                raw_bytes[:8192].decode('latin-1')
            except Exception:
                return False
        return True
    return False


def _match_job_description(resume_text, jd_text):
    """Extract notable terms from a pasted job description and check coverage in the resume."""
    if not jd_text or len(jd_text.strip()) < 30:
        return None
    # Extract technical tokens (including C++, C#, Node.js, CI/CD, REST) and meaningful words
    raw_tokens = re.findall(r'[A-Za-z][A-Za-z0-9+#./-]{1,24}', jd_text)
    freq = {}
    display = {}
    for tok in raw_tokens:
        clean = tok.strip('.-/')
        low = clean.lower()
        if len(low) < 2 or low in _JD_STOPWORDS or low.isdigit():
            continue
        if len(low) < 3 and low not in {'go', 'r', 'c#', 'js', 'ts', 'ui', 'ux', 'qa', 'ml', 'ai', 'ci', 'cd', 'bi'}:
            continue
        freq[low] = freq.get(low, 0) + 1
        display.setdefault(low, clean)

    # Prioritize terms that appear in catalog aliases or repeatedly in JD
    known_aliases = {a.lower() for s in catalog.all_skills() for a in catalog.skill_aliases(s)}
    ranked = sorted(
        freq.keys(),
        key=lambda k: (1 if k in known_aliases else 0, freq[k], len(k)),
        reverse=True,
    )[:14]

    if not ranked:
        return None

    matched, missing = [], []
    for key in ranked:
        pat = r'(?<!\w)' + re.escape(key) + r'(?!\w)'
        if re.search(pat, resume_text, re.IGNORECASE):
            matched.append(display[key])
        else:
            missing.append(display[key])

    return {
        'matched_keywords': matched,
        'missing_keywords': missing,
        'match_percentage': int((len(matched) / max(1, len(ranked))) * 100),
    }


def _handle_resume_upload_request():
    """Score an uploaded or pasted resume and save the result to the signed-in user."""
    user_id = get_authenticated_user_id()

    # Rate limit resume analysis per user (20 requests / 5 minutes)
    rl_key = f"resume:{user_id}"
    if not current_app.config.get('TESTING', False) and is_login_rate_limited(rl_key, max_attempts=20, window_seconds=300):
        return jsonify({'success': False, 'error': 'Too many resume checks in a short time. Wait a few minutes and try again.'}), 429
    record_failed_login(rl_key, window_seconds=300)

    target_role = str(request.form.get('target_role') or request.form.get('role') or '').strip()
    job_description = str(request.form.get('job_description') or '').strip()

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
            if not _validate_resume_magic_bytes(ext, raw_bytes):
                return jsonify({'success': False, 'error': f'The uploaded file does not appear to be a valid {ext.upper()} document.'}), 400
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

        # Match target role using alias-aware guide_rules.resume_mentions
        role_match = None
        if target_role:
            t_low = target_role.lower().strip()
            matched_role = next(
                (r for r in catalog.ROLES if t_low == r['name'].lower() or t_low == r['id']),
                None
            )
            role_name = matched_role['name'] if matched_role else target_role
            req = list(matched_role['skills']) if matched_role else ['Python', 'SQL', 'Git', 'REST APIs']
            matched = guide_rules.resume_mentions(text, req)
            missing = [s for s in req if s not in matched]
            role_match = {
                'target_role': role_name,
                'matched_skills': matched,
                'missing_skills': missing,
                'match_percentage': int((len(matched) / max(1, len(req))) * 100),
            }

        jd_match = _match_job_description(text, job_description)

        recommendations = list(full_res.get('recommendations', []))
        if role_match and role_match['missing_skills']:
            recommendations.insert(0, f"Add demonstrable experience or project proof for target-role skills: {', '.join(role_match['missing_skills'][:5])}.")
        if jd_match and jd_match['missing_keywords']:
            recommendations.insert(0, f"Consider weaving relevant job-posting terms into your bullets: {', '.join(jd_match['missing_keywords'][:5])}.")

        skills_found = list(dict.fromkeys(
            guide_rules.resume_mentions(text, catalog.all_skills())
            + full_res.get('skills', [])
            + parsed_basic.get('skills', [])
        ))

        response_payload = {
            'filename': filename,
            'ats_score': ats_res.get('ats_score', 0),
            'overall_score': quality_score,
            'breakdown': full_res.get('breakdown', {}),
            'ats_details': ats_res,
            'skills_found': skills_found,
            'experience_years': parsed_basic.get('experience_years', 0),
            'education': parsed_basic.get('education', []),
            'recommendations': recommendations,
            'priority_gaps': full_res.get('priority_gaps', []),
            'role_match': role_match,
            'jd_match': jd_match,
            'word_count': len(text.split()),
        }

        db = get_db()
        update_user_profile(user_id, {
            'resume_data': {
                'resume_text': text[:5000],
                'ats_score': ats_res.get('ats_score', 0),
                'overall_score': quality_score,
                'skills': skills_found,
                'recommendations': recommendations,
                'score_parts': ats_res.get('parts', []),
                'target_role': target_role or (role_match['target_role'] if role_match else ''),
                'formatting_score': full_res.get('breakdown', {}).get('format', 0),
                'keyword_score': full_res.get('breakdown', {}).get('keywords', 0),
                'completeness_score': full_res.get('breakdown', {}).get('completeness', 0),
            }
        })
        run_full_pipeline(db, str(user_id), parsed_basic, ats_res, quality_score, target_role or None)
        UserOnboarding.update_onboarding_step(user_id, 'resume', True)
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
        if not (request.form.get('guide_role') or '').strip():
            return jsonify({'success': False, 'error': 'Choose the job you are aiming for.'}), 400
        try:
            role_id, clean_skills, hours = plan_service.validate_profile(
                request.form.get('guide_role', ''),
                request.form.getlist('guide_skills'),
                request.form.get('hours_per_week', ''),
            )
        except ValueError as e:
            return jsonify({'success': False, 'error': str(e)}), 400
        update_user_profile(user_id, {
            'skills': clean_skills or ['Python'],
            'daily_time': max(1, min(8, round(hours / 7))),
        })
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
        roles=catalog.ROLES,
    )


@career_ai_bp.route('/app/resume-lab/analyze', methods=['POST'])
@login_required
def resume_lab_analyze():
    return _handle_resume_upload_request()


@career_ai_bp.route('/app/resume-lab/analyze-text', methods=['POST'])
@login_required
def resume_lab_analyze_text():
    """Score pasted resume text and save it to the signed-in user's profile."""
    return _handle_resume_upload_request()
