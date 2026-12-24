import os
import secrets
from dotenv import load_dotenv
from pathlib import Path
from datetime import timedelta

# Load .env from project root
env_path = Path(__file__).parent / '.env'
load_dotenv(dotenv_path=env_path)

# Environment mode
FLASK_ENV = os.environ.get('FLASK_ENV', 'development').lower()
IS_PRODUCTION = FLASK_ENV == 'production'
FLASK_DEBUG = os.environ.get('FLASK_DEBUG', '0' if IS_PRODUCTION else '1') == '1'
FLASK_HOST = os.environ.get('FLASK_HOST', '0.0.0.0')
FLASK_PORT = int(os.environ.get('FLASK_PORT', '5000'))

# Security — never use a static hardcoded secret in production
_env_secret = os.environ.get('SECRET_KEY', '').strip()
if _env_secret:
    SECRET_KEY = _env_secret
else:
    if IS_PRODUCTION:
        raise RuntimeError("SECRET_KEY environment variable must be set in production.")
    SECRET_KEY = secrets.token_hex(32)

SESSION_COOKIE_SECURE = os.environ.get('SESSION_COOKIE_SECURE', '1' if IS_PRODUCTION else '0') == '1'
COOKIE_SECURE = SESSION_COOKIE_SECURE

# Admin credentials — never hardcode a static password
ADMIN_USERNAME = os.environ.get('ADMIN_USERNAME', 'admin').strip() or 'admin'
ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD', '').strip()

# Database
DATABASE_PATH = os.environ.get('DATABASE_PATH', 'career_data.db')

# Optional AI provider API keys
OPENAI_API_KEY = os.environ.get('OPENAI_API_KEY', '').strip()
OPENAI_MODEL = os.environ.get('OPENAI_MODEL', 'gpt-3.5-turbo').strip()
GROQ_API_KEY = os.environ.get('GROQ_API_KEY', '').strip()
GROQ_MODEL = os.environ.get('GROQ_MODEL', 'mixtral-8x7b-32768').strip()

# Rate limiting & conversation history
CHATBOT_RATE_LIMIT = int(os.environ.get('CHATBOT_RATE_LIMIT', '100'))
CHATBOT_MAX_HISTORY = int(os.environ.get('CHATBOT_MAX_HISTORY', '20'))

# Session configuration
PERMANENT_SESSION_LIFETIME = timedelta(days=7)
SESSION_REFRESH_EACH_REQUEST = True

# File upload configuration
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'uploads')
PROFILE_UPLOAD_FOLDER = os.path.join(UPLOAD_FOLDER, 'profile_images')
ALLOWED_RESUME_EXTENSIONS = {'pdf', 'docx', 'txt'}
MAX_RESUME_FILE_SIZE = 8 * 1024 * 1024  # 8 MB
MAX_CONTENT_LENGTH = 10 * 1024 * 1024   # 10 MB request cap

# Feature flags
FEATURE_FLAGS = {
    'resume_upload': True,
    'profile_image': True,
    'ai_mentor': True,
    'user_accounts': True,
    'skill_roadmap': True,
}

# Ensure required runtime folders exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(PROFILE_UPLOAD_FOLDER, exist_ok=True)
db_dir = os.path.dirname(os.path.abspath(DATABASE_PATH))
if db_dir:
    os.makedirs(db_dir, exist_ok=True)
