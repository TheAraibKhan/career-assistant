# Career Assistant: how it works

This file describes the app as it is built now. It is written for a reader who is new to the code.

## The problem

Students who apply for their first jobs often do not know which skills they are missing for a job. They also do not know what to do first.

Career Assistant asks three things: the job you want, the skills you already have, and how many hours a week you can study. It also reads your resume. From these, it gives you a short list of tasks for the skills you are missing.

## The four stages

The home page shows which stage you are in. It also shows one next step.

1. **Start.** Choose a job, tick the skills you already have, and enter your weekly hours. Then run a resume check.
2. **Gaps.** See the three skills to work on first. Opening this page creates your tasks.
3. **Plan.** Work through this week's tasks. Tick each one when it is done.
4. **Progress.** See how many tasks are done, and your last five resume scores.

## The layers

The code has five layers. Each layer only calls the layer below it.

- **Pages (`templates/`, `static/`).** HTML made with Jinja templates. Plain CSS in `static/css/app.css` and plain JavaScript in `static/js/app.js`. There is no front-end framework.
- **Routes (`routes/`).** Each route receives a request, checks that the user is signed in, calls a service, and returns a page or JSON. The routes are:
  - `auth_routes.py`: register, sign in, sign out, Account page.
  - `career_ai_routes.py`: Home, Start, and the resume check.
  - `guide_routes.py`: Gaps, Plan, and ticking a task.
  - `resume_builder_routes.py`: resume drafts and PDF, HTML and TXT downloads.
  - `user_routes.py`: JSON for feedback, data export, consent, and account deletion.
  - `legacy_redirects.py`: sends each old address to its new page with a 308 redirect.
- **Services (`services/`).** The rules and the work.
  - `catalog.py`: the three jobs, their skills, and one build idea per skill.
  - `guide_rules.py`: pure rules, with no database. It decides which skills you have, the gaps, this week's tasks, and the next step.
  - `plan_service.py`: saves the profile, creates and updates tasks, and builds the data for the Home and Plan pages.
  - `ats_scorer.py`: the resume score and its six parts.
  - `resume_analysis_enhanced.py`: reads text from PDF, DOCX and TXT files.
  - `analysis_pipeline.py`: runs the resume check. It also writes four older tables (see Database tables).
  - `profile_service.py`: reads and writes the user profile and saves each resume check.
  - `auth_service.py`: password hashing, sessions, and the sign-in guard.
  - `accessibility.py`: builds the data export and deletes an account.
- **Repositories (`repositories/guide_repository.py`).** The only file that runs SQL for the guide tables.
- **Database (`database/`).** One SQLite file, `career_data.db`. `models.py` creates the tables.

## One request from start to finish: ticking a task

1. On the Plan page, each task has a small form with a hidden security token. Ticking the box sends `done=1` to `/app/plan/tasks/<task code>/toggle`.
2. Flask-WTF checks the security token before anything else. A missing or wrong token gets a 400 response, and nothing changes.
3. The sign-in guard checks that a user is signed in. If not, the browser goes to the sign-in page.
4. `guide_routes.toggle_task` reads `done` and passes the signed-in user's ID and the task code to `plan_service.set_task_done`.
5. The repository runs one update: `UPDATE guide_tasks SET done=?, done_at=? WHERE user_id=? AND code=?`. The user ID comes from the session, not from the form. So a task code from another user matches no row.
6. If no row changed, the page shows "That task was not found." Either way, the browser is sent back to the Plan page.
7. The Plan page and the Home page are built again from the database. They show the new count, such as "1 of 9 tasks done."

Starting a resume check follows the same pattern. The resume text is read and scored. The result is saved as a row in `quick_analyses`, and four older tables are written too (see Database tables). Then the Home page shows the next step.

## How the next action is chosen

The rules are in `services/guide_rules.py`. They run every time a page is built.

**Skills you have** are the union of three groups:
- skills ticked on Start;
- skills named in your latest resume check. A match must be a whole word and ignore capitals;
- skills whose three tasks are all done.

**Gaps** are the skills of your job that you do not have. They keep the order of the job's skill list, and the first three are shown.

**Tasks for each gap** are always the same three:
- "Learn the basics of {skill}";
- "Build {build idea}", from `BUILD_IDEAS` in `catalog.py`;
- "Add {skill} to your resume with one result".

Each task has a code made from the skill name and its step number, such as `python-1`. Because the code is fixed, saving the profile again does not create the same task twice. When the profile changes, unfinished tasks that no longer apply are deleted. Finished tasks are never deleted.

**This week** shows the first unfinished tasks. The number depends on your weekly hours: 2 tasks under 5 hours, 3 tasks from 5 to 10 hours, and 5 tasks over 10 hours.

**The stage** is the first rule that matches, checked in this order:
1. No profile: Start.
2. No resume check: Start.
3. No finished task and at least one gap: Gaps.
4. At least one unfinished task: Plan.
5. Otherwise: Progress.

**The resume score** comes from `score_ats`. It has six parts, and the Progress page shows the points for each one:
- resume sections, out of 30;
- action verbs, out of 20;
- results with numbers, out of 15;
- bullet points, out of 10;
- structure, out of 10;
- length, out of 15.

## Database tables

| Table | What it holds | Written by |
| --- | --- | --- |
| `users` | Name, email, password hash, and account times. | Register, Account, and the password change. |
| `user_profiles` | Skills from Start, daily study time, and a few older profile fields. | The Start save. |
| `guide_profiles` | One row per user: job, ticked skills, and weekly hours. | The Start save. |
| `guide_tasks` | One row per task: code, skill, title, done flag, and done time. Each user can have a code only once. | The Gaps page and the tick on the Plan page. |
| `quick_analyses` | Each resume check: resume text (first 5,000 characters), scores, and skills found. | The resume check. |
| `resume_drafts` | Drafts from the Resume Builder. | The Resume Builder. |
| `resume_health`, `skill_gap_analysis`, `confidence_index`, `user_goals` | Older tables from earlier versions. | The resume check still writes them. The guide does not read them. |
| `user_feedback` | Feedback from the Account page. | The feedback form. |

The database has 50 tables. The seven in the table above are the ones the guide uses. The other 43 come from earlier versions. They were kept on purpose, and no stored data was dropped. The current pages do not read them. Four of them are still written on each resume check, as shown above.

Deleting an account removes the user's rows from the guide tables, resume checks, drafts, feedback, and 38 other tables from earlier versions. The full list is in `services/accessibility.py`. The `users` row is kept, but its email and name are replaced and the account is switched off, so the sign-in no longer works. The data export includes the guide profile and the tasks.

## Tests

Run `pytest -q` from the project folder. Each test uses a new temporary database, so the real `career_data.db` is never touched.

- `tests/test_app.py`: public pages, sign-in, registration, sign-out, password change, old-address redirects, 404 pages for removed addresses, the data export, account deletion, the sign-in rule for resume checks, user isolation, CSRF, and resume file rejection.
- `tests/test_phase1_fixes.py`: the security header, the database closes after each request, CSRF on forms and JSON, and a check that every CSS class used in the templates has a rule.
- `tests/test_phase2_layout.py`: the one layout for signed-in pages, the menu, and the area tabs.
- `tests/test_phase3_guide.py`: the job catalog, one test for each rule in `guide_rules.py`, the plan service, and the Section D wording.
- `tests/test_phase5_flow.py`: the whole flow from registration to a finished task, user isolation, CSRF, bad and large files, the removed preferences, the wording rules, links to removed pages, and the motion and colour rules.

The automated tests check text, rules and routes. Dark mode, keyboard-only use and the 390-pixel layout were checked with a headless browser script. The script is not in the repository, and its screenshots are in `.preview/`, which Git ignores. Those checks are not part of `pytest -q`.

## Limits

- The ATS score is a rule-based estimate of the text. It is not the score a company's system gives.
- The saved resume check keeps only the first 5,000 characters of the text. The score breakdown is worked out from that saved text. For a very long resume, the parts can add up to a different total from the saved score.
- Resume files must be PDF, DOCX or TXT. A file can be 8 MB at most, and a request can be 10 MB at most. A scanned PDF with no text layer gives no text, because the app has no OCR.
- A skill named in a resume is a mention, not proof that the student can use it.
- Sign-in attempts are limited in memory. The limit resets when the server restarts, and it does not work across several servers.
- The app uses SQLite on one server. It is not built for many people using it at the same time.
- The app has no email, no reminders and no AI. It has three jobs and their skills.
- The Account page still has older profile fields, such as career focus, experience level and a short bio. They are saved and shown there. The guide does not use them.
