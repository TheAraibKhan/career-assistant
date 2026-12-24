# Career Assistant

A grounded, full-stack Flask career readiness platform for students and early-career professionals. It combines ATS resume verification, target-role skill-gap diagnostics, structured 16-week career roadmaps, portfolio project tracking, a PDF-exporting Resume Builder, and a DB-grounded Career Advisor.

## Core Capabilities

- **Instant ATS & Keyword Checker (`/`)**: Live resume text scoring without sign-up plus an interactive 6-role benchmark explorer.
- **Unified Workspace (`/app`)**: Single persistent sidebar connecting Dashboard, Insights, Career Roadmap, 16-Week Journey, Portfolio Projects, Resume Lab, Resume Builder, Guidance Hub, and Career Intelligence tools.
- **Resume Lab & Resume Builder (`/app/resume-lab`, `/app/resume-builder`)**: Upload PDF/DOCX/TXT or paste resume text for real ATS scoring; build single-column ATS resumes with live HTML preview, SQLite draft persistence, XSS-safe rendering, and genuine PDF (`%PDF-1.4`), HTML, and TXT export.
- **Career Intelligence (`/features/*`)**: Target Role Explorer, Skill Gap Analysis, Resume Health Monitor, Job Match Checker, Confidence Index, Career Timeline Planner, Weekly Check-in, and Decision Support — all persisted in SQLite.
- **Guidance Hub (`/guidance/*`)**: Student onboarding, skill-gap breakdown, persistent Learning Path, Today/Week/Month Action Plan, and Resume Evolution plan.
- **Grounded Career Advisor**: Persistent workspace chat drawer backed by `/api/mentor/ask` using the authenticated user's real profile, ATS score, and skill gaps.
- **Security & Privacy**: Bcrypt password hashing, session fixation prevention, isolated admin console, parameterized SQL, GDPR JSON data export, and full account deletion.

## Quick Start

### 1. Create a virtual environment and install dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment variables (optional)

```bash
cp .env.example .env
```

Set `SECRET_KEY` and `ADMIN_PASSWORD` in `.env` before running in production (`FLASK_ENV=production`).

### 3. Start the application

```bash
./START.sh
# or on Windows:
# START.bat
# or directly:
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser.

## Running Tests

```bash
pytest -v
```

## Project Layout

```
app.py                  # Flask application factory, public routes, error handlers
config.py               # Environment-driven security, upload, and server config
database/
  db.py                 # SQLite connection helper with WAL & foreign keys
  models.py             # Full schema creation, safe migrations, analytics queries
routes/
  auth_routes.py        # Registration, login, logout, profile & settings
  admin_routes.py       # Isolated admin console & analytics
  career_ai_routes.py   # Workspace pages (Dashboard, Roadmap, Journey, Projects, Resume Lab, Insights, Advisor)
  resume_builder_routes.py # Resume Builder drafts, validation & PDF/HTML/TXT exports
  features_routes.py    # Career intelligence modules
  guidance_routes.py    # Student guidance hub, learning path, actions, resume evolution
  user_routes.py        # Preferences, feedback, GDPR export & deletion
  contact_routes.py     # Contact form with SQLite persistence
  saas_routes.py        # Usage limits & subscription tiers
services/               # Domain services (ATS scorer, resume parser, PDF generator, advisor, gap analyzer)
static/
  css/app.css           # Unified light/dark editorial design system
  js/app.js             # Shared client utilities, toasts, theme toggle, advisor drawer
templates/
  base.html             # Shared public/auth layout
  workspace_base.html   # Shared authenticated workspace shell + advisor drawer
  ...                   # Organized templates across auth/, career_ai/, features/, guidance/, errors/
tests/
  test_app.py           # End-to-end route, security, persistence & regression test suite
```
