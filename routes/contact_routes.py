"""Contact form routes with real SQLite persistence."""
import re
from datetime import datetime
from flask import Blueprint, request, jsonify, render_template
from database.db import get_db
from services.auth_service import get_authenticated_user_id

contact_bp = Blueprint('contact', __name__, url_prefix='/contact')

_EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]{2,}$')


@contact_bp.route('', methods=['GET'])
def contact_page():
    return render_template('contact.html')


@contact_bp.route('/submit', methods=['POST'])
def submit_contact():
    is_json = request.is_json or request.accept_mimetypes.best == 'application/json'
    data = request.get_json(silent=True) if request.is_json else request.form
    data = data or {}

    name = str(data.get('name', '')).strip()
    email = str(data.get('email', '')).strip()
    subject = str(data.get('subject', '')).strip()
    message = str(data.get('message', '')).strip()

    if len(name) < 2:
        err = 'Please enter your name.'
    elif not _EMAIL_RE.match(email):
        err = 'Please enter a valid email address.'
    elif len(subject) < 3:
        err = 'Please enter a subject.'
    elif len(message) < 10:
        err = 'Please include at least 10 characters in your message.'
    else:
        err = None

    if err:
        if is_json:
            return jsonify({'success': False, 'error': err}), 400
        return jsonify({'success': False, 'error': err}), 400

    user_id = get_authenticated_user_id()
    db = get_db()
    db.execute(
        '''INSERT INTO contact_messages (user_id, name, email, subject, message, status, created_at)
           VALUES (?, ?, ?, ?, ?, 'new', ?)''',
        (str(user_id) if user_id else None, name[:120], email[:200], subject[:200], message[:3000], datetime.utcnow().isoformat())
    )
    db.commit()

    return jsonify({
        'success': True,
        'message': 'Message received. We will reply to your email within 1–2 business days.'
    })
