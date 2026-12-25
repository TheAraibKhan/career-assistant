# Career Assistant

A study and job-readiness guide for students. Choose a job, check your resume, see the skills you are missing, and work through a short task plan.

How it works, step by step, is in [EXPLAIN.md](EXPLAIN.md).

## Pages

| Address | What it is |
| --- | --- |
| `/` | Home for guests, with the sign-in and start buttons. |
| `/auth/register`, `/auth/login` | Create an account and sign in. |
| `/app` | Your next step, this week's tasks and your progress. |
| `/app/start` | Choose your job, tick the skills you have, and enter your weekly hours. |
| `/app/gaps` | The three skills to work on first. Opening it creates your tasks. |
| `/app/plan` | Your tasks. Tick each one when it is done. |
| `/app/resume-lab` | Check a resume. Sign-in is needed. |
| `/app/resume-builder` | Build a single-column resume and download it as PDF, HTML or TXT. |
| `/auth/profile` | Your Account page: profile, password, data export, account deletion and feedback. |
| `/privacy`, `/terms` | Privacy policy and terms of service. |

Older addresses, such as `/app/roadmap` and `/features/skill-gap`, redirect to the page that replaced them.

## Run it on your computer

The tests were run on Python 3.11.

```bash
python3 -m venv .venv
source .venv/bin/activate        # on Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000.

`START.sh` (macOS and Linux) and `START.bat` (Windows) install the packages, run the tests, and start the app.

## Settings

Set these in a `.env` file in the project folder. The app reads it when it starts. `.env.example` lists them.

- `SECRET_KEY`: required when `FLASK_ENV=production`. Use a long random value. In development, if it is not set, the app makes a new key each time it starts, so everyone is signed out when the server restarts.
- `FLASK_DEBUG`: off by default. Set it to `1` only on your own computer while you work on the code.
- `DATABASE_PATH`: the SQLite file. The default is `career_data.db`.
- `FLASK_HOST`: the address the server listens on. The default is `0.0.0.0`, which accepts connections from other devices on your network.
- `FLASK_PORT`: the port. The default is `5000`.

## Tests

```bash
pytest -q
```

## Project layout

```
app.py                     # App factory, public pages, security headers, error pages
config.py                  # Settings read from the environment
routes/                    # Pages and JSON routes (auth, Home and Start, guide, resume builder, account, redirects)
services/                  # Rules and work: job catalog, guide rules, plan, resume score, profile, accounts
repositories/              # SQL for the guide tables
database/                  # SQLite connection and table creation
templates/                 # Jinja pages
static/css/app.css         # Design tokens and styles
static/js/app.js           # Shared client code: menu, theme, forms, toasts
tests/                     # Automated tests
```

## Data

Your data stays in the SQLite file `career_data.db`. Resume files are read and deleted straight away. Profile photos are kept in `uploads/profile_images/`. Both `career_data.db` and the `uploads/` folder are listed in `.gitignore`, so keep them out of Git.
