"""Authentication routes - Register, Login, Logout, Profile & Privacy Settings."""
import os
import secrets
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.utils import secure_filename
from services.auth_service import (
    create_user, authenticate_user, get_user_by_id, get_safe_user_dict,
    get_authenticated_user_id, login_required, update_user_profile,
    verify_password, is_login_rate_limited, record_failed_login, clear_failed_logins
)
from services.profile_service import get_user_profile
from services.accessibility import GDPRCompliance, ConsentManager
from services.user_experience import UserOnboarding, PersonalizationEngine

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')

ALLOWED_IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}


def _safe_next_url(target):
    if target and isinstance(target, str) and target.startswith('/') and not target.startswith('//'):
        return target
    return None


def _allowed_image(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_IMAGE_EXTENSIONS


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if get_authenticated_user_id() is not None:
        return redirect(url_for('career_ai.dashboard'))

    error = None
    form_data = {'full_name': '', 'email': ''}

    if request.method == 'POST':
        full_name = request.form.get('full_name', '')
        email = request.form.get('email', '')
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        form_data = {'full_name': full_name.strip(), 'email': email.strip()}

        client_key = f"reg:{request.remote_addr or 'unknown'}"
        if is_login_rate_limited(client_key):
            error = 'Too many attempts from this connection. Please wait a few minutes and try again.'
        elif password != confirm_password:
            error = 'Passwords do not match.'
        else:
            result = create_user(email, password, full_name)
            if 'error' in result:
                error = result['error']
            else:
                # Prevent session fixation: clear prior auth state before setting new session
                session.pop('user_id', None)
                session.pop('authenticated', None)
                session['user_id'] = result['id']
                session['authenticated'] = True
                session['session_token'] = secrets.token_hex(16)
                session.permanent = True
                clear_failed_logins(client_key)
                flash('Account created. Set up your career profile to build your roadmap.', 'success')
                return redirect(url_for('career_ai.dashboard'))

    return render_template('auth/register.html', error=error, form_data=form_data)


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if get_authenticated_user_id() is not None:
        return redirect(url_for('career_ai.dashboard'))

    error = None
    email = ''
    next_url = _safe_next_url(request.args.get('next') or request.form.get('next'))

    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        client_key = f"login:{request.remote_addr or 'unknown'}:{email.lower()}"

        if is_login_rate_limited(client_key):
            error = 'Too many failed sign-in attempts. Please wait 5 minutes before trying again.'
        else:
            user = authenticate_user(email, password)
            if user:
                session.pop('user_id', None)
                session.pop('authenticated', None)
                session['user_id'] = user['id']
                session['authenticated'] = True
                session['session_token'] = secrets.token_hex(16)
                session.permanent = True
                clear_failed_logins(client_key)
                return redirect(next_url or url_for('career_ai.dashboard'))
            else:
                record_failed_login(client_key)
                error = 'Invalid email or password.'

    return render_template('auth/login.html', error=error, email=email, next_url=next_url)


@auth_bp.route('/logout')
@auth_bp.route('/logout', methods=['POST'])
def logout():
    """End user session cleanly without disrupting admin session."""
    for key in ('user_id', 'authenticated', 'session_token', 'chat_session_id'):
        session.pop(key, None)
    return redirect(url_for('home', logged_out='1'))


@auth_bp.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    user_id = get_authenticated_user_id()
    user_row = get_user_by_id(user_id)

    if request.method == 'POST':
        action = request.form.get('action', 'update_profile')
        if action == 'update_profile':
            full_name = request.form.get('full_name', '').strip()
            bio = request.form.get('bio', '').strip()
            career_interest = request.form.get('career_interest', '').strip()
            experience_level = request.form.get('experience_level', 'beginner').strip()

            if len(full_name) < 2:
                flash('Name must be at least 2 characters.', 'error')
                return redirect(url_for('auth.profile'))

            image_path = None
            file = request.files.get('profile_image')
            if file and file.filename:
                if not _allowed_image(file.filename):
                    flash('Profile photo must be PNG, JPG, or WEBP.', 'error')
                    return redirect(url_for('auth.profile'))
                from flask import current_app
                upload_dir = current_app.config.get('PROFILE_UPLOAD_FOLDER') or os.path.join(current_app.root_path, 'uploads', 'profile_images')
                os.makedirs(upload_dir, exist_ok=True)
                ext = secure_filename(file.filename).rsplit('.', 1)[-1].lower()
                filename = f"user_{user_id}_{secrets.token_hex(6)}.{ext}"
                file.save(os.path.join(upload_dir, filename))
                image_path = filename

            update_user_profile(
                user_id,
                full_name=full_name,
                profile_image_path=image_path,
                bio=bio,
                career_interest=career_interest,
                experience_level=experience_level,
            )
            flash('Profile updated successfully.', 'success')
            return redirect(url_for('auth.profile'))

        elif action == 'change_password':
            current_pw = request.form.get('current_password', '')
            new_pw = request.form.get('new_password', '')
            confirm_pw = request.form.get('confirm_password', '')

            if not verify_password(current_pw, user_row['password_hash']):
                flash('Current password is incorrect.', 'error')
            elif len(new_pw) < 8:
                flash('New password must be at least 8 characters.', 'error')
            elif new_pw != confirm_pw:
                flash('New passwords do not match.', 'error')
            else:
                update_user_profile(user_id, new_password=new_pw)
                flash('Password updated successfully.', 'success')
            return redirect(url_for('auth.profile'))

        elif action == 'update_preferences':
            prefs = {
                'learning_pace': request.form.get('learning_pace', 'balanced'),
                'notification_frequency': request.form.get('notification_frequency', 'daily'),
                'show_tips': request.form.get('show_tips') == '1',
                'email_updates': request.form.get('email_updates') == '1',
            }
            PersonalizationEngine.update_user_preferences(user_id, prefs)
            flash('Workspace preferences saved.', 'success')
            return redirect(url_for('auth.profile'))

    profile_data = get_user_profile(user_id)
    onboarding = UserOnboarding.get_onboarding_progress(user_id)
    preferences = PersonalizationEngine.get_user_preferences(user_id)
    consents = ConsentManager.get_user_consent_status(user_id)

    return render_template(
        'auth/profile.html',
        user=get_safe_user_dict(user_row),
        profile_data=profile_data,
        onboarding=onboarding,
        preferences=preferences,
        consents=consents,
    )


@auth_bp.route('/settings', methods=['GET'])
@login_required
def settings():
    return redirect(url_for('auth.profile') + '#preferences')
