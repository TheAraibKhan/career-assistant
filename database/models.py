"""Database schema initialization and versioned SQLite migrations."""
from database.db import get_db

SCHEMA_VERSION = 2


def _column_exists(db, table_name, column_name):
    rows = db.execute(f'PRAGMA table_info({table_name})').fetchall()
    return any(r['name'] == column_name for r in rows)


def _run_migrations(db):
    """Apply deterministic schema migrations tracked via PRAGMA user_version."""
    version = db.execute('PRAGMA user_version').fetchone()[0]

    if version < 1:
        # Ensure legacy databases upgrading to v1 have all expected columns
        for table, col, ddl in [
            ('users', 'bio', "TEXT DEFAULT ''"),
            ('users', 'career_interest', "TEXT DEFAULT ''"),
            ('users', 'experience_level', "TEXT DEFAULT 'beginner'"),
            ('confidence_index', 'updated_at', 'TEXT'),
            ('skill_gap_analysis', 'target_role', 'TEXT'),
            ('resume_health', 'created_at', 'TEXT'),
            ('resume_health', 'content_completeness', 'INTEGER'),
        ]:
            if not _column_exists(db, table, col):
                db.execute(f'ALTER TABLE {table} ADD COLUMN {col} {ddl}')
        db.execute('PRAGMA user_version = 1')

    if version < 2:
        if not _column_exists(db, 'quick_analyses', 'score_parts_json'):
            db.execute('ALTER TABLE quick_analyses ADD COLUMN score_parts_json TEXT')
        db.execute('PRAGMA user_version = 2')


def create_table():
    """Create all active SQLite tables and run schema migrations safely."""
    db = get_db()

    # User accounts
    db.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            full_name TEXT,
            bio TEXT DEFAULT '',
            career_interest TEXT DEFAULT '',
            experience_level TEXT DEFAULT 'beginner',
            profile_image_path TEXT,
            is_premium INTEGER DEFAULT 0,
            tier TEXT DEFAULT 'free',
            features_enabled TEXT,
            usage_limits TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            last_login TEXT,
            is_active INTEGER DEFAULT 1
        )
    ''')

    # Career guide: Start profile and gap-driven tasks
    db.execute('''
        CREATE TABLE IF NOT EXISTS guide_profiles (
            user_id TEXT PRIMARY KEY,
            role TEXT NOT NULL,
            skills TEXT NOT NULL DEFAULT '[]',
            hours_per_week INTEGER NOT NULL,
            updated_at TEXT NOT NULL
        )
    ''')

    db.execute('''
        CREATE TABLE IF NOT EXISTS guide_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            code TEXT NOT NULL,
            skill TEXT NOT NULL,
            title TEXT NOT NULL,
            done INTEGER NOT NULL DEFAULT 0,
            done_at TEXT,
            UNIQUE (user_id, code)
        )
    ''')

    # Resume checks & cached score breakdown
    db.execute('''
        CREATE TABLE IF NOT EXISTS quick_analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT,
            resume_text TEXT,
            target_role TEXT,
            ats_score INTEGER,
            overall_score INTEGER,
            skills_found TEXT,
            recommendations TEXT,
            score_parts_json TEXT,
            created_at TEXT NOT NULL
        )
    ''')

    # Resume Builder drafts
    db.execute('''
        CREATE TABLE IF NOT EXISTS resume_drafts (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            title TEXT DEFAULT 'Untitled Resume',
            template_id TEXT DEFAULT 'clean',
            data_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    ''')

    # Resume analysis cache (keyed by file hash)
    db.execute('''
        CREATE TABLE IF NOT EXISTS resume_cache (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_hash TEXT UNIQUE NOT NULL,
            parsed_skills TEXT,
            parsed_experience TEXT,
            parsed_education TEXT,
            created_at TEXT NOT NULL
        )
    ''')

    # Resume Health, Skill Gap & Confidence summary records
    db.execute('''
        CREATE TABLE IF NOT EXISTS resume_health (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL UNIQUE,
            ats_score INTEGER,
            keyword_score INTEGER,
            formatting_score INTEGER,
            content_completeness INTEGER,
            overall_health INTEGER,
            last_analyzed_at TEXT,
            suggestions TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    ''')

    db.execute('''
        CREATE TABLE IF NOT EXISTS skill_gap_analysis (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL UNIQUE,
            current_skills TEXT,
            required_skills TEXT,
            gap_count INTEGER,
            priority_gaps TEXT,
            learning_resources TEXT,
            estimated_learning_weeks INTEGER,
            target_role TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    ''')

    db.execute('''
        CREATE TABLE IF NOT EXISTS confidence_index (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL UNIQUE,
            resume_strength INTEGER,
            skill_readiness INTEGER,
            market_alignment INTEGER,
            overall_score INTEGER,
            trend TEXT DEFAULT 'stable',
            updated_at TEXT,
            created_at TEXT NOT NULL
        )
    ''')

    # User profile & onboarding state
    db.execute('''
        CREATE TABLE IF NOT EXISTS user_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT UNIQUE NOT NULL,
            skills TEXT,
            interests TEXT,
            phase TEXT,
            goals TEXT,
            daily_time INTEGER DEFAULT 1,
            primary_skill TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    ''')

    db.execute('''
        CREATE TABLE IF NOT EXISTS student_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL UNIQUE,
            education_level TEXT,
            interests TEXT,
            current_skills TEXT,
            career_goals TEXT,
            experience_level TEXT,
            confusion_areas TEXT,
            learning_style TEXT,
            available_hours_per_week INTEGER,
            target_timeline_months INTEGER,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    ''')

    db.execute('''
        CREATE TABLE IF NOT EXISTS onboarding_progress (
            user_id TEXT PRIMARY KEY,
            profile_complete INTEGER DEFAULT 0,
            resume_uploaded INTEGER DEFAULT 0,
            preferences_set INTEGER DEFAULT 0,
            tutorial_watched INTEGER DEFAULT 0,
            first_recommendation INTEGER DEFAULT 0,
            completion_percentage INTEGER DEFAULT 0,
            started_at TEXT NOT NULL,
            last_updated TEXT NOT NULL
        )
    ''')

    db.execute('''
        CREATE TABLE IF NOT EXISTS user_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT UNIQUE NOT NULL,
            total_xp INTEGER DEFAULT 0,
            current_streak INTEGER DEFAULT 0,
            longest_streak INTEGER DEFAULT 0,
            tasks_completed INTEGER DEFAULT 0,
            career_readiness INTEGER DEFAULT 0,
            skills_tracked INTEGER DEFAULT 1,
            last_activity_date TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    ''')

    db.execute('''
        CREATE TABLE IF NOT EXISTS skill_progress (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            skill_name TEXT NOT NULL,
            proficiency_level INTEGER DEFAULT 0,
            tasks_completed INTEGER DEFAULT 0,
            total_xp INTEGER DEFAULT 0,
            last_updated TEXT,
            UNIQUE(user_id, skill_name)
        )
    ''')

    db.execute('''
        CREATE TABLE IF NOT EXISTS user_goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            goal_title TEXT NOT NULL,
            goal_description TEXT,
            category TEXT,
            target_date TEXT,
            milestone_count INTEGER DEFAULT 0,
            completion_percentage INTEGER DEFAULT 0,
            status TEXT DEFAULT 'active',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    ''')

    db.execute('''
        CREATE TABLE IF NOT EXISTS subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL UNIQUE,
            tier TEXT DEFAULT 'free',
            status TEXT DEFAULT 'active',
            trial_started_at TEXT,
            trial_ends_at TEXT,
            current_period_start TEXT NOT NULL,
            current_period_end TEXT,
            payment_method TEXT,
            last_payment_date TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    ''')

    # Feedback, GDPR consent & accessibility usage
    db.execute('''
        CREATE TABLE IF NOT EXISTS user_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT,
            feedback_text TEXT NOT NULL,
            rating INTEGER,
            feature TEXT,
            submitted_at TEXT NOT NULL
        )
    ''')

    db.execute('''
        CREATE TABLE IF NOT EXISTS gdpr_consent_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            consent_type TEXT NOT NULL,
            version TEXT,
            agreed_at TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, consent_type)
        )
    ''')

    db.execute('''
        CREATE TABLE IF NOT EXISTS accessibility_usage (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            feature_used TEXT NOT NULL,
            assistive_tech TEXT,
            timestamp TEXT NOT NULL
        )
    ''')

    _run_migrations(db)

    # Indexes for frequent lookups
    for idx in (
        'CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)',
        'CREATE INDEX IF NOT EXISTS idx_quick_analyses_user_id ON quick_analyses(user_id, created_at)',
        'CREATE INDEX IF NOT EXISTS idx_resume_drafts_user_id ON resume_drafts(user_id, updated_at)',
        'CREATE INDEX IF NOT EXISTS idx_guide_tasks_user_id ON guide_tasks(user_id, done)',
    ):
        db.execute(idx)

    db.commit()
