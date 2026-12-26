"""User authentication, rate limiting, password reset tokens, and session management."""
import re
import secrets
import time
import bcrypt
from functools import wraps
from datetime import datetime, timezone
from flask import session, redirect, url_for, request, jsonify, current_app
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from database.db import get_db

# Bounded in-memory rate-limit tracker (key -> list of timestamps)
_LOGIN_ATTEMPTS = {}
_MAX_ATTEMPTS = 10
_WINDOW_SECONDS = 300
_MAX_TRACKED_KEYS = 10000


def _now_iso():
    return datetime.now(timezone.utc).isoformat()


def _prune_rate_limit_store(now):
    """Prevent unbounded memory growth under distributed brute-force attempts."""
    if len(_LOGIN_ATTEMPTS) <= _MAX_TRACKED_KEYS:
        return
    expired = [k for k, vals in _LOGIN_ATTEMPTS.items() if not vals or (now - vals[-1]) >= _WINDOW_SECONDS]
    for k in expired:
        _LOGIN_ATTEMPTS.pop(k, None)
    # If still over cap, evict oldest entries
    if len(_LOGIN_ATTEMPTS) > _MAX_TRACKED_KEYS:
        by_age = sorted(_LOGIN_ATTEMPTS.items(), key=lambda kv: kv[1][-1] if kv[1] else 0)
        for k, _ in by_age[:len(_LOGIN_ATTEMPTS) - _MAX_TRACKED_KEYS // 2]:
            _LOGIN_ATTEMPTS.pop(k, None)


def hash_password(password):
    """Hash password with bcrypt."""
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')


def verify_password(password, pwd_hash):
    """Verify password against hash. Supports both bcrypt and legacy pbkdf2."""
    try:
        if not password or not pwd_hash:
            return False
        if pwd_hash.startswith('$2'):
            return bcrypt.checkpw(password.encode('utf-8'), pwd_hash.encode('utf-8'))

        import hashlib
        import hmac
        salt, hash_val = pwd_hash.split('$', 1)
        pwd_verify = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
        return hmac.compare_digest(pwd_verify.hex(), hash_val)
    except Exception:
        return False


def _validate_email(email):
    """Basic email format validation."""
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, email))


def is_login_rate_limited(key, max_attempts=None, window_seconds=None):
    """Check whether a client key has exceeded allowed attempts."""
    now = time.time()
    limit = _MAX_ATTEMPTS if max_attempts is None else int(max_attempts)
    window = _WINDOW_SECONDS if window_seconds is None else int(window_seconds)
    k = str(key)
    attempts = [t for t in _LOGIN_ATTEMPTS.get(k, []) if now - t < window]
    if attempts:
        _LOGIN_ATTEMPTS[k] = attempts
    else:
        _LOGIN_ATTEMPTS.pop(k, None)
    return len(attempts) >= limit


def record_failed_login(key, window_seconds=None):
    """Record an attempt timestamp for rate limiting."""
    now = time.time()
    window = _WINDOW_SECONDS if window_seconds is None else int(window_seconds)
    k = str(key)
    attempts = [t for t in _LOGIN_ATTEMPTS.get(k, []) if now - t < window]
    attempts.append(now)
    _LOGIN_ATTEMPTS[k] = attempts
    _prune_rate_limit_store(now)


def clear_failed_logins(key):
    """Clear failed attempts after successful login."""
    _LOGIN_ATTEMPTS.pop(str(key), None)


def generate_password_reset_token(user_id, password_hash):
    """Create a signed, time-limited password reset token invalidated once password changes."""
    serializer = URLSafeTimedSerializer(current_app.secret_key)
    # Include a short fingerprint of password_hash so the token is single-use
    pw_fingerprint = (password_hash or '')[-12:]
    return serializer.dumps({'uid': int(user_id), 'fp': pw_fingerprint}, salt='ca-password-reset')


def verify_password_reset_token(token, max_age=3600):
    """Verify token and return active user row if valid and unused, else None."""
    if not token:
        return None
    serializer = URLSafeTimedSerializer(current_app.secret_key)
    try:
        data = serializer.loads(token, salt='ca-password-reset', max_age=max_age)
    except (BadSignature, SignatureExpired):
        return None
    user = get_user_by_id(data.get('uid'))
    if not user:
        return None
    if (user['password_hash'] or '')[-12:] != data.get('fp'):
        return None
    return user


def get_user_by_email(email):
    """Get active user by email address."""
    if not email:
        return None
    db = get_db()
    return db.execute(
        'SELECT * FROM users WHERE email = ? AND is_active = 1',
        (email.strip().lower(),)
    ).fetchone()


def create_user(email, password, full_name):
    """Create a new user account with default free tier."""
    email = email.strip().lower()
    full_name = full_name.strip()

    if not _validate_email(email):
        return {'error': 'Please enter a valid email address.'}

    if len(password) < 8:
        return {'error': 'Password must be at least 8 characters.'}

    if len(full_name) < 2 or len(full_name) > 100:
        return {'error': 'Name must be between 2 and 100 characters.'}

    db = get_db()
    now = _now_iso()

    existing = db.execute('SELECT id FROM users WHERE email = ?', (email,)).fetchone()
    if existing:
        return {'error': 'An account with this email already exists.'}

    pwd_hash = hash_password(password)

    try:
        cursor = db.execute(
            '''INSERT INTO users (email, password_hash, full_name, tier, is_premium, created_at, updated_at)
               VALUES (?, ?, ?, 'free', 0, ?, ?)''',
            (email, pwd_hash, full_name, now, now)
        )
        user_id = cursor.lastrowid
        uid_str = str(user_id)
        db.execute(
            '''INSERT OR IGNORE INTO user_stats
               (user_id, total_xp, current_streak, longest_streak, tasks_completed,
                career_readiness, skills_tracked, created_at, updated_at)
               VALUES (?, 0, 0, 0, 0, 10, 0, ?, ?)''',
            (uid_str, now, now)
        )
        db.execute(
            '''INSERT OR IGNORE INTO onboarding_progress
               (user_id, profile_complete, resume_uploaded, preferences_set,
                tutorial_watched, first_recommendation, completion_percentage, started_at, last_updated)
               VALUES (?, 0, 0, 0, 0, 0, 0, ?, ?)''',
            (uid_str, now, now)
        )
        db.execute(
            '''INSERT OR IGNORE INTO subscriptions
               (user_id, tier, status, current_period_start, created_at, updated_at)
               VALUES (?, 'free', 'active', ?, ?, ?)''',
            (uid_str, now, now, now)
        )
        db.commit()
        return {'id': user_id, 'email': email, 'full_name': full_name, 'tier': 'free'}
    except Exception:
        db.rollback()
        return {'error': 'Account creation failed. Please try again.'}


def authenticate_user(email, password):
    """Authenticate user by email and password."""
    if not email or not password:
        return None

    db = get_db()
    user = db.execute(
        'SELECT * FROM users WHERE email = ? AND is_active = 1',
        (email.strip().lower(),)
    ).fetchone()

    if not user:
        verify_password('dummy', hash_password('dummy'))
        return None

    if verify_password(password, user['password_hash']):
        now = _now_iso()
        db.execute('UPDATE users SET last_login = ? WHERE id = ?', (now, user['id']))
        if not user['password_hash'].startswith('$2'):
            db.execute('UPDATE users SET password_hash = ? WHERE id = ?', (hash_password(password), user['id']))
        db.commit()
        return user

    return None


def get_user_by_id(user_id):
    """Get active user by ID."""
    if user_id is None:
        return None
    db = get_db()
    try:
        uid = int(user_id)
    except (ValueError, TypeError):
        return None
    return db.execute('SELECT * FROM users WHERE id = ? AND is_active = 1', (uid,)).fetchone()


def get_safe_user_dict(user_row):
    """Convert a user Row into a safe dictionary without sensitive fields."""
    if not user_row:
        return None
    d = dict(user_row)
    d.pop('password_hash', None)
    return d


def get_authenticated_user_id():
    """Return authenticated active user_id from session, or None."""
    if not session.get('authenticated') or not session.get('user_id'):
        return None
    uid = session.get('user_id')
    user = get_user_by_id(uid)
    if not user:
        session.pop('user_id', None)
        session.pop('authenticated', None)
        return None
    return user['id']


def login_required(f):
    """Strict authentication guard for HTML pages and API routes."""
    @wraps(f)
    def decorated(*args, **kwargs):
        uid = get_authenticated_user_id()
        if uid is None:
            if request.path.startswith('/api/'):
                return jsonify({'success': False, 'error': 'Authentication required'}), 401
            return redirect(url_for('auth.login', next=request.path))
        return f(*args, **kwargs)
    return decorated


def update_user_profile(user_id, full_name=None, profile_image_path=None,
                        bio=None, career_interest=None, experience_level=None,
                        new_password=None):
    """Update user profile fields and optional password."""
    db = get_db()
    now = _now_iso()

    fields = []
    values = []

    if full_name is not None and full_name.strip():
        fields.append('full_name = ?')
        values.append(full_name.strip()[:100])

    if profile_image_path is not None:
        fields.append('profile_image_path = ?')
        values.append(profile_image_path)

    if bio is not None:
        fields.append('bio = ?')
        values.append(bio.strip()[:500])

    if career_interest is not None:
        fields.append('career_interest = ?')
        values.append(career_interest.strip()[:100])

    if experience_level is not None:
        fields.append('experience_level = ?')
        values.append(experience_level.strip()[:50])

    if new_password is not None:
        fields.append('password_hash = ?')
        values.append(hash_password(new_password))

    if fields:
        fields.append('updated_at = ?')
        values.append(now)
        values.append(int(user_id))
        db.execute(f"UPDATE users SET {', '.join(fields)} WHERE id = ?", tuple(values))
        db.commit()
    return True


def lock_account_password_hash():
    """Return an unmatchable random hash for GDPR account deletion."""
    return 'deleted$' + secrets.token_hex(32)
