"""Authentication routes - Register, Login, Logout, Password Reset, Profile & Avatar."""
import io
import os
import secrets
from flask import (
    Blueprint, render_template, request, redirect, url_for,
    session, flash, current_app, send_from_directory, abort
)
from werkzeug.utils import secure_filename
import config
from services.auth_service import (
    create_user, authenticate_user, get_user_by_id, get_user_by_email,
    get_safe_user_dict, get_authenticated_user_id, login_required,
    update_user_profile, verify_password, is_login_rate_limited,
    record_failed_login, clear_failed_logins,
    generate_password_reset_token, verify_password_reset_token,
)
from services.profile_service import get_user_profile
from services.accessibility import ConsentManager
from services.user_experience import UserOnboarding

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')

ALLOWED_IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}
MAX_AVATAR_BYTES = 3 * 1024 * 1024  # 3 MB


def _safe_next_url(target):
    if target and isinstance(target, str) and target.startswith('/') and not target.startswith('//'):
        return target
    return None


def _allowed_image(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_IMAGE_EXTENSIONS


def _validate_image_bytes(raw_bytes):
    """Verify image content via magic bytes and Pillow (when installed)."""
    if not raw_bytes or len(raw_bytes) > MAX_AVATAR_BYTES:
        return False
    is_png = raw_bytes.startswith(b'\x89PNG\r\n\x1a\n')
    is_jpg = raw_bytes.startswith(b'\xff\xd8\xff')
    is_webp = raw_bytes[:4] == b'RIFF' and raw_bytes[8:12] == b'WEBP'
    if not (is_png or is_jpg or is_webp):
        return False
    try:
        from PIL import Image
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.verify()
    except ImportError:
        pass
    except Exception:
        return False
    return True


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
                record_failed_login(client_key)
                error = result['error']
            else:
                session.pop('user_id', None)
                session.pop('authenticated', None)
                session['user_id'] = result['id']
                session['authenticated'] = True
                session['session_token'] = secrets.token_hex(16)
                session.permanent = True
                clear_failed_logins(client_key)
                flash('Account created. Choose the job you are aiming for to start your plan.', 'success')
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


@auth_bp.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    """Generate a signed time-limited password reset link."""
    if get_authenticated_user_id() is not None:
        return redirect(url_for('career_ai.dashboard'))

    submitted = False
    dev_reset_url = None
    error = None

    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        client_key = f"reset:{request.remote_addr or 'unknown'}"
        if is_login_rate_limited(client_key, max_attempts=6, window_seconds=300):
            error = 'Too many reset requests. Please wait a few minutes and try again.'
        elif not email:
            error = 'Enter your account email address.'
        else:
            record_failed_login(client_key)
            submitted = True
            user = get_user_by_email(email)
            if user:
                token = generate_password_reset_token(user['id'], user['password_hash'])
                reset_link = url_for('auth.reset_password', token=token, _external=True)
                # In local development without an SMTP server, show the link directly for testing
                if not config.IS_PRODUCTION:
                    dev_reset_url = reset_link

    return render_template(
        'auth/forgot_password.html',
        submitted=submitted,
        dev_reset_url=dev_reset_url,
        error=error,
    )


@auth_bp.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    """Verify reset token and allow setting a new password."""
    user = verify_password_reset_token(token, max_age=config.PASSWORD_RESET_MAX_AGE)
    if not user:
        return render_template('auth/reset_password.html', token_invalid=True, error=None), 400

    error = None
    if request.method == 'POST':
        new_pw = request.form.get('new_password', '')
        confirm_pw = request.form.get('confirm_password', '')
        if len(new_pw) < 8:
            error = 'Password must be at least 8 characters.'
        elif new_pw != confirm_pw:
            error = 'Passwords do not match.'
        else:
            update_user_profile(user['id'], new_password=new_pw)
            flash('Password updated. Sign in with your new password.', 'success')
            return redirect(url_for('auth.login'))

    return render_template('auth/reset_password.html', token_invalid=False, error=error)


@auth_bp.route('/logout', methods=['POST'])
def logout():
    """End user session via CSRF-protected POST only."""
    for key in ('user_id', 'authenticated', 'session_token', 'chat_session_id'):
        session.pop(key, None)
    return redirect(url_for('home', logged_out='1'))


@auth_bp.route('/avatar/<int:user_id>', methods=['GET'])
@login_required
def avatar(user_id):
    """Serve the signed-in user's own uploaded profile photo safely."""
    current_uid = get_authenticated_user_id()
    if current_uid != user_id:
        abort(403)
    user_row = get_user_by_id(current_uid)
    if not user_row or not user_row['profile_image_path']:
        abort(404)
    upload_dir = current_app.config.get('PROFILE_UPLOAD_FOLDER') or os.path.join(
        current_app.root_path, 'uploads', 'profile_images'
    )
    filename = os.path.basename(user_row['profile_image_path'])
    full_path = os.path.join(upload_dir, filename)
    if not os.path.isfile(full_path):
        abort(404)
    return send_from_directory(upload_dir, filename)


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
                raw_bytes = file.read()
                if not _validate_image_bytes(raw_bytes):
                    flash('Invalid or oversized image file (max 3 MB, PNG, JPG, or WEBP).', 'error')
                    return redirect(url_for('auth.profile'))

                upload_dir = current_app.config.get('PROFILE_UPLOAD_FOLDER') or os.path.join(
                    current_app.root_path, 'uploads', 'profile_images'
                )
                os.makedirs(upload_dir, exist_ok=True)
                ext = secure_filename(file.filename).rsplit('.', 1)[-1].lower()
                filename = f"user_{user_id}_{secrets.token_hex(6)}.{ext}"
                with open(os.path.join(upload_dir, filename), 'wb') as out_f:
                    out_f.write(raw_bytes)
                image_path = filename

                # Clean up previous profile photo on disk
                old_photo = user_row['profile_image_path'] if user_row else None
                if old_photo:
                    old_path = os.path.join(upload_dir, os.path.basename(old_photo))
                    if os.path.isfile(old_path):
                        try:
                            os.remove(old_path)
                        except OSError:
                            pass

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

    profile_data = get_user_profile(user_id)
    onboarding = UserOnboarding.get_onboarding_progress(user_id)
    consents = ConsentManager.get_user_consent_status(user_id)

    return render_template(
        'auth/profile.html',
        user=get_safe_user_dict(user_row),
        profile_data=profile_data,
        onboarding=onboarding,
        consents=consents,
    )


@auth_bp.route('/settings', methods=['GET'])
@login_required
def settings():
    return redirect(url_for('auth.profile'))
