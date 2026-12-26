"""Resume Builder routes - Interactive builder with SQLite draft persistence and styled PDF/HTML/TXT export."""
import json
import secrets
from datetime import datetime, timezone
from flask import Blueprint, render_template, request, jsonify, Response, send_file
from services.resume_builder_service import (
    ResumeBuilder, ResumeFieldValidator, ResumePDFGenerator, RESUME_TEMPLATES
)
from services.auth_service import login_required, get_authenticated_user_id, get_user_by_id, get_safe_user_dict
from repositories import guide_repository
from database.db import get_db

resume_builder_bp = Blueprint('resume_builder', __name__, url_prefix='/app/resume-builder')


def _load_drafts(user_id):
    db = get_db()
    rows = db.execute(
        'SELECT id, title, template_id, data_json, created_at, updated_at FROM resume_drafts WHERE user_id = ? ORDER BY updated_at DESC LIMIT 10',
        (str(user_id),)
    ).fetchall()
    drafts = []
    for r in rows:
        try:
            parsed = json.loads(r['data_json'] or '{}')
        except Exception:
            parsed = {}
        drafts.append({
            'id': r['id'],
            'title': r['title'],
            'template_id': r['template_id'],
            'data': parsed,
            'updated_at': r['updated_at'],
        })
    return drafts


@resume_builder_bp.route('', methods=['GET'])
@resume_builder_bp.route('/', methods=['GET'])
@login_required
def builder():
    user_id = get_authenticated_user_id()
    user_row = get_user_by_id(user_id)
    user_dict = get_safe_user_dict(user_row) or {}
    profile_user = user_dict

    drafts = _load_drafts(user_id)
    requested_id = request.args.get('draft')
    active_draft = None
    if requested_id:
        active_draft = next((d for d in drafts if d['id'] == requested_id), None)
    if active_draft is None and drafts:
        active_draft = drafts[0]
    if active_draft is None:
        active_draft = ResumeBuilder.create_draft(str(user_id), 'clean')
        active_draft['data']['personal']['full_name'] = profile_user.get('full_name', '')
        active_draft['data']['personal']['email'] = profile_user.get('email', '')
        if profile_user.get('career_interest'):
            active_draft['data']['summary'] = f"Aspiring {profile_user['career_interest']} focused on building reliable, measurable work."

    latest_resume = guide_repository.get_latest_resume(str(user_id))

    return render_template(
        'career_ai/resume_builder.html',
        templates=ResumeBuilder.get_templates(),
        resume_templates=RESUME_TEMPLATES,
        draft=active_draft,
        drafts=drafts,
        prefill_user=profile_user,
        has_latest_resume=latest_resume is not None,
    )


@resume_builder_bp.route('/import-latest', methods=['GET'])
@login_required
def import_latest_resume():
    """Return skills and target role from the user's latest Resume Lab check."""
    uid = str(get_authenticated_user_id())
    latest = guide_repository.get_latest_resume(uid)
    if not latest:
        return jsonify({'success': False, 'error': 'No checked resume found yet. Check a resume in Resume Lab first.'}), 404
    return jsonify({
        'success': True,
        'skills': latest.get('skills_found', []),
        'target_role': latest.get('target_role', ''),
    })


@resume_builder_bp.route('/validate', methods=['POST'])
@login_required
def validate_resume():
    body = request.get_json(silent=True) or {}
    resume_data = body.get('resume_data', body)
    validation = ResumeBuilder.validate_resume_data(resume_data)
    preview_html = ResumeBuilder.export_to_html(resume_data, body.get('template_id', 'clean'))
    suggestions = ResumeBuilder.get_resume_suggestions(resume_data, body.get('phase', 'college'))
    return jsonify({
        'success': True,
        'validation': validation,
        'preview_html': preview_html,
        'suggestions': suggestions,
    })


@resume_builder_bp.route('/validate-field', methods=['POST'])
@login_required
def validate_field():
    body = request.get_json(silent=True) or {}
    field_type = body.get('field_type', '')
    data = body.get('data', {})

    if field_type == 'education':
        result = ResumeFieldValidator.validate_education(data)
    elif field_type == 'experience':
        result = ResumeFieldValidator.validate_experience(data)
    elif field_type == 'project':
        result = ResumeFieldValidator.validate_project(data)
    elif field_type == 'skills':
        skills = data if isinstance(data, list) else data.get('skills', [])
        result = ResumeFieldValidator.validate_skills(skills)
    else:
        return jsonify({'success': False, 'error': f'Unknown field_type: {field_type}'}), 400

    return jsonify({'success': True, 'validation': result})


@resume_builder_bp.route('/save', methods=['POST'])
@login_required
def save_draft():
    user_id = str(get_authenticated_user_id())
    body = request.get_json(silent=True) or {}
    resume_data = body.get('data') or body.get('resume_data') or {}
    title = str(body.get('title') or 'Untitled Resume').strip()[:120]
    template_id = body.get('template_id', 'clean')
    if template_id not in RESUME_TEMPLATES:
        template_id = 'clean'
    draft_id = str(body.get('id') or '').strip()

    db = get_db()
    now = datetime.now(timezone.utc).isoformat()
    if not draft_id or draft_id.startswith('resume_'):
        draft_id = f"draft_{secrets.token_hex(6)}"

    existing = db.execute('SELECT id FROM resume_drafts WHERE id = ? AND user_id = ?', (draft_id, user_id)).fetchone()
    if existing:
        db.execute(
            'UPDATE resume_drafts SET title = ?, template_id = ?, data_json = ?, updated_at = ? WHERE id = ? AND user_id = ?',
            (title, template_id, json.dumps(resume_data), now, draft_id, user_id)
        )
    else:
        db.execute(
            'INSERT INTO resume_drafts (id, user_id, title, template_id, data_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
            (draft_id, user_id, title, template_id, json.dumps(resume_data), now, now)
        )
    db.commit()
    return jsonify({'success': True, 'id': draft_id, 'title': title, 'updated_at': now})


@resume_builder_bp.route('/delete/<draft_id>', methods=['POST'])
@login_required
def delete_draft(draft_id):
    user_id = str(get_authenticated_user_id())
    db = get_db()
    db.execute('DELETE FROM resume_drafts WHERE id = ? AND user_id = ?', (draft_id, user_id))
    db.commit()
    return jsonify({'success': True})


@resume_builder_bp.route('/export', methods=['POST'])
@login_required
def export_resume():
    body = request.get_json(silent=True) or {}
    resume_data = body.get('data') or body.get('resume_data') or {}
    fmt = str(body.get('format', 'txt')).lower()
    template_id = body.get('template_id', 'clean')
    full_name = (resume_data.get('personal') or {}).get('full_name', 'Resume')

    if fmt == 'html':
        html_doc = ResumeBuilder.export_to_html(resume_data, template_id)
        return Response(
            html_doc,
            mimetype='text/html',
            headers={'Content-Disposition': 'attachment; filename="resume.html"'}
        )
    elif fmt == 'pdf':
        pdf_buf = ResumePDFGenerator.generate_pdf(resume_data, template_id)
        return send_file(
            pdf_buf,
            mimetype='application/pdf',
            as_attachment=True,
            download_name=ResumeBuilder.export_to_pdf_filename(full_name),
        )
    else:
        txt = ResumeBuilder.export_to_text(resume_data)
        return Response(
            txt,
            mimetype='text/plain; charset=utf-8',
            headers={'Content-Disposition': 'attachment; filename="resume.txt"'}
        )


@resume_builder_bp.route('/export/pdf', methods=['POST'])
@login_required
def export_pdf():
    body = request.get_json(silent=True) or {}
    resume_data = body.get('data') or body.get('resume_data') or {}
    template_id = body.get('template_id', 'clean')
    full_name = (resume_data.get('personal') or {}).get('full_name', 'Resume')
    pdf_buf = ResumePDFGenerator.generate_pdf(resume_data, template_id)
    return send_file(
        pdf_buf,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=ResumeBuilder.export_to_pdf_filename(full_name),
    )
