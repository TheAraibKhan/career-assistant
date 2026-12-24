"""Career AI Workspace Blueprint - Dashboard, Roadmap, Journey, Projects, Resume Lab, Insights, Advisor & APIs."""
import json
import os
import secrets
from datetime import datetime, timedelta
from flask import Blueprint, render_template, request, redirect, url_for, jsonify, session, current_app
from werkzeug.utils import secure_filename

from database.db import get_db
from database.models import insert_submission, get_user_submissions
from services.auth_service import login_required, get_authenticated_user_id, get_user_by_id, get_safe_user_dict
from services.profile_service import get_user_profile, update_user_profile, get_phase_label
from services.roadmap_service import generate_roadmap
from services.insight_service import generate_insights
from services.insight_service import generate_insights
from services.ats_scorer import score_ats, quick_ats_score
from services.resume_parser_saas import parse_resume_text
from services.resume_analysis_enhanced import ResumeAnalyzer as EnhancedResumeAnalyzer, ResumeTextExtractor, parse_resume
from services.analysis_pipeline import run_full_pipeline
from services.skill_gap_analyzer import normalize_priority_gaps
from services.ai_chatbot_service import CareerChatbot
from services.user_experience import UserOnboarding
from services.saas_service import UsageTracker, SubscriptionManager

career_ai_bp = Blueprint('career_ai', __name__)

ALLOWED_RESUME_EXTS = {'pdf', 'docx', 'txt', 'doc'}
MAX_RESUME_BYTES = 8 * 1024 * 1024  # 8 MB


def _safe_json(val, default):
    if not val:
        return default
    try:
        return json.loads(val)
    except Exception:
        return default


def _get_completed_roadmap_steps(db, uid):
    rows = db.execute('SELECT step_key FROM user_roadmap_step_progress WHERE user_id = ? AND completed = 1', (str(uid),)).fetchall()
    return {r['step_key'] for r in rows}


def _get_completed_tasks(db, uid):
    rows = db.execute('SELECT task_key, task_title FROM task_completion WHERE user_id = ?', (str(uid),)).fetchall()
    keys = set()
    for r in rows:
        if r['task_key']:
            keys.add(r['task_key'])
        if r['task_title']:
            keys.add(r['task_title'])
    return keys


def _normalize_roadmap(raw_roadmap, profile_obj):
    """Normalize generate_roadmap() list of phases into a consistent view model."""
    phases_in = raw_roadmap if isinstance(raw_roadmap, list) else (raw_roadmap.get('phases', []) if isinstance(raw_roadmap, dict) else [])
    primary = (profile_obj.get('skills') or ['your core track'])[0]
    phases_out = []
    flat_items = []

    for p_idx, p in enumerate(phases_in):
        p_title = p.get('title') or p.get('phase') or f'Phase {p_idx + 1}'
        p_dur = p.get('duration') or f'Phase {p_idx + 1}'
        raw_steps = p.get('items') or p.get('steps') or []
        items_out = []
        for s_idx, s in enumerate(raw_steps):
            st_title = s.get('title') or f'Step {s_idx + 1}'
            step_key = s.get('id') or f"p{p_idx}_s{s_idx}_{st_title[:32]}"
            item = {
                'id': step_key,
                'step_key': step_key,
                'title': st_title,
                'description': s.get('description', ''),
                'duration': s.get('duration', p_dur),
                'xp': int(s.get('xp', 50)) if str(s.get('xp', '')).isdigit() else 50,
                'skills': s.get('skills') or ([primary] if p_idx == 0 and primary else []),
            }
            items_out.append(item)
            flat_items.append(item)
        phases_out.append({
            'title': p_title,
            'subtitle': p.get('description', ''),
            'duration': p_dur,
            'items': items_out,
        })

    return {
        'title': f"{primary} Career Roadmap" if primary and primary != 'your core track' else 'Your Career Roadmap',
        'description': 'Structured phased plan built from your current skills, stage, and daily time commitment.',
        'timeline': '30–90 day plan',
        'phases': phases_out,
        'items': flat_items,
    }


def _award_xp(db, uid, xp_amount, activity_type, description, task_id=None):
    now = datetime.utcnow().isoformat()
    today_str = now[:10]
    yesterday_str = (datetime.utcnow().date() - timedelta(days=1)).isoformat()
    uid_str = str(uid)

    db.execute('''
        INSERT OR IGNORE INTO user_stats
        (user_id, total_xp, current_streak, longest_streak, tasks_completed, career_readiness, skills_tracked, last_activity_date, created_at, updated_at)
        VALUES (?, 0, 0, 0, 0, 10, 0, ?, ?, ?)
    ''', (uid_str, today_str, now, now))

    st = db.execute(
        'SELECT current_streak, longest_streak, career_readiness, tasks_completed, last_activity_date FROM user_stats WHERE user_id = ?',
        (uid_str,)
    ).fetchone()

    if st and st['last_activity_date'] == today_str:
        new_streak = max(1, st['current_streak'] or 1)
    elif st and st['last_activity_date'] == yesterday_str:
        new_streak = (st['current_streak'] or 0) + 1
    else:
        new_streak = 1
    new_longest = max(new_streak, (st['longest_streak'] if st else 0) or 0)
    new_readiness = min(98, ((st['career_readiness'] if st else 10) or 10) + max(2, min(6, xp_amount // 20)))

    db.execute('''
        UPDATE user_stats
        SET total_xp = total_xp + ?,
            tasks_completed = tasks_completed + 1,
            current_streak = ?,
            longest_streak = ?,
            career_readiness = ?,
            last_activity_date = ?,
            updated_at = ?
        WHERE user_id = ?
    ''', (xp_amount, new_streak, new_longest, new_readiness, today_str, now, uid_str))

    db.execute('''
        INSERT INTO activity_log (user_id, activity_type, task_id, xp_earned, description, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (uid_str, activity_type, task_id, xp_amount, description, now))


def _build_project_catalog(profile):
    """Build tailored portfolio projects based on user's skills and target interest."""
    skills = [str(s).lower() for s in (profile['profile'].get('skills') or []) + (profile['resume_data'].get('skills_found') or [])]
    interests = [str(i).lower() for i in (profile['profile'].get('interests') or [])]
    combined = ' '.join(skills + interests + [str(profile['user'].get('career_interest') or '').lower()])

    projects = [
        {
            'id': 'capstone-core',
            'title': 'Production-Ready Full-Stack Application',
            'difficulty': 'Intermediate',
            'duration': '2–3 weeks',
            'skills': ['API Design', 'Database', 'Authentication', 'Testing'],
            'summary': 'Ship a complete end-to-end app solving a concrete workflow problem with clean architecture, auth, and deployed demo.',
            'deliverables': [
                'Define 3 core user flows and relational schema',
                'Implement CRUD endpoints with input validation and error states',
                'Add authentication and automated unit/integration tests',
                'Deploy live and write a structured README with screenshots and metrics',
            ],
        },
        {
            'id': 'data-automation',
            'title': 'Real-World Data Pipeline & Insights Dashboard',
            'difficulty': 'Beginner–Intermediate',
            'duration': '10–14 days',
            'skills': ['SQL / Data Processing', 'Automation', 'Visualization'],
            'summary': 'Collect a public dataset, clean and validate anomalies, compute key metrics, and present findings in a clean report or web UI.',
            'deliverables': [
                'Source a public dataset (API or open CSV) and document schema',
                'Write reproducible cleaning and validation scripts',
                'Build summary queries and interactive visual breakdown',
                'Document 3 concrete findings with quantified numbers for your resume',
            ],
        },
        {
            'id': 'open-source-impact',
            'title': 'Open-Source Contribution & Technical Case Study',
            'difficulty': 'Intermediate',
            'duration': '1–2 weeks',
            'skills': ['Git / PRs', 'Code Review', 'Technical Writing'],
            'summary': 'Fix a real bug or add a tested feature to an open-source repository and publish a concise architecture/decision write-up.',
            'deliverables': [
                'Find a well-maintained repo and reproduce an open issue locally',
                'Submit a clean pull request with regression tests',
                'Write a concise breakdown of the problem, trade-offs, and benchmark impact',
            ],
        },
    ]

    if any(k in combined for k in ['design', 'figma', 'ui', 'ux']):
        projects.insert(0, {
            'id': 'ux-redesign-case',
            'title': 'Evidence-Driven Product UX Case Study',
            'difficulty': 'Intermediate',
            'duration': '2 weeks',
            'skills': ['Figma', 'User Research', 'Accessibility', 'Design Systems'],
            'summary': 'Audit a real multi-step workflow, run 3 brief usability observations, redesign with an accessible component system, and ship a case study.',
            'deliverables': [
                'Audit current usability bottlenecks and contrast/accessibility gaps',
                'Build a reusable design token & component library in Figma',
                'Prototype the critical task flow and test with 2–3 peers',
                'Publish a 1-page case study showing before/after rationale',
            ],
        })
    elif any(k in combined for k in ['data', 'ml', 'python', 'ai', 'analytics']):
        projects.insert(0, {
            'id': 'analytics-ml-capstone',
            'title': 'End-to-End Analytics / Predictive Model Case Study',
            'difficulty': 'Intermediate',
            'duration': '2–3 weeks',
            'skills': ['Python', 'SQL', 'Pandas / ML', 'Model Evaluation'],
            'summary': 'Frame a real business question from raw data through SQL analysis, baseline vs improved evaluation, and deployable inference.',
            'deliverables': [
                'Write SQL queries to build clean features and track data quality checks',
                'Establish a simple baseline before training any complex model',
                'Evaluate with honest out-of-sample metrics and error analysis',
                'Deploy a lightweight interactive report or API demo and document limitations',
            ],
        })
    return projects


@career_ai_bp.route('/app', methods=['GET'])
@login_required
def dashboard():
    user_id = get_authenticated_user_id()
    profile = get_user_profile(user_id)
    roadmap = _normalize_roadmap(generate_roadmap(profile['profile'], profile['stats']), profile['profile'])
    resume_data = profile['resume_data']

    db = get_db()
    uid = str(user_id)
    completed_steps = _get_completed_roadmap_steps(db, uid)
    completed_tasks = _get_completed_tasks(db, uid)

    # Enrich roadmap items with persisted completion state
    roadmap_items = [dict(i) for i in roadmap.get('items', [])[:4]]
    for item in roadmap_items:
        step_key = item['step_key']
        item['completed'] = (step_key in completed_steps) or (item.get('title') in completed_tasks)

    recent_activities = [
        dict(r) for r in db.execute(
            'SELECT activity_type, xp_earned, description, created_at FROM activity_log WHERE user_id = ? ORDER BY created_at DESC LIMIT 6',
            (uid,)
        ).fetchall()
    ]
    onboarding = UserOnboarding.get_onboarding_progress(user_id)

    # Fetch active action plan (today's pending actions) for direct engagement
    today_actions = [
        dict(r) for r in db.execute(
            "SELECT id, action_title, action_description, time_commitment, status, xp_reward FROM action_plans WHERE user_id = ? AND status = 'pending' ORDER BY id ASC LIMIT 4",
            (uid,)
        ).fetchall()
    ]
    active_role_row = db.execute('SELECT target_role FROM career_timeline WHERE user_id = ?', (uid,)).fetchone()
    target_role = (active_role_row['target_role'] if active_role_row and active_role_row['target_role'] else '') or resume_data.get('target_role') or (profile['profile'].get('interests')[0] if profile['profile'].get('interests') else 'Not set yet')

    gap_row = db.execute('SELECT priority_gaps FROM skill_gap_analysis WHERE user_id = ?', (uid,)).fetchone()
    top_gaps = []
    if gap_row and gap_row['priority_gaps']:
        norm = normalize_priority_gaps(gap_row['priority_gaps'])
        top_gaps = [g.get('skill', '') for g in norm.get('core_gaps', [])[:4] if g.get('skill')]

    drafts_count = db.execute('SELECT COUNT(*) FROM resume_drafts WHERE user_id = ?', (uid,)).fetchone()[0]
    completed_projects_count = db.execute("SELECT COUNT(*) FROM user_project_progress WHERE user_id = ? AND status = 'completed'", (uid,)).fetchone()[0]

    return render_template(
        'career_ai/dashboard.html',
        profile=profile,
        stats=profile['stats'],
        user_name=profile['user'].get('full_name', 'Member'),
        phase_label=get_phase_label(profile['user'].get('phase', 'college')),
        readiness=profile['stats'].get('career_readiness', 0),
        roadmap_preview=roadmap_items,
        resume_data=resume_data,
        onboarding=onboarding,
        recent_activities=recent_activities,
        today_actions=today_actions,
        target_role=target_role,
        top_gaps=top_gaps,
        drafts_count=drafts_count,
        completed_projects_count=completed_projects_count,
    )


@career_ai_bp.route('/app/onboarding', methods=['GET', 'POST'])
@login_required
def onboarding():
    user_id = get_authenticated_user_id()
    profile = get_user_profile(user_id)
    if request.method == 'POST':
        interests = request.form.getlist('interests')
        skills_raw = request.form.get('skills', '')
        skills = [s.strip() for s in skills_raw.split(',') if s.strip()]
        phase = request.form.get('phase', 'college')
        goals = request.form.getlist('goals')
        try:
            daily_time = max(1, min(8, int(request.form.get('daily_time', 1))))
        except (ValueError, TypeError):
            daily_time = 1
        update_user_profile(user_id, {
            'interests': interests or ['Tech'],
            'skills': skills or ['Python'],
            'phase': phase,
            'goals': goals or ['Land first role'],
            'daily_time': daily_time,
        })
        UserOnboarding.update_onboarding_step(user_id, 'profile', True)
        return jsonify({'success': True, 'redirect': url_for('career_ai.dashboard')})
    return render_template('career_ai/onboarding.html', profile=profile)


@career_ai_bp.route('/app/roadmap', methods=['GET'])
@login_required
def roadmap():
    user_id = get_authenticated_user_id()
    profile = get_user_profile(user_id)
    roadmap_data = _normalize_roadmap(generate_roadmap(profile['profile'], profile['stats']), profile['profile'])

    db = get_db()
    completed_steps = _get_completed_roadmap_steps(db, str(user_id))
    for phase in roadmap_data.get('phases', []):
        for item in phase.get('items', []):
            item['completed'] = item['step_key'] in completed_steps
    for item in roadmap_data.get('items', []):
        item['completed'] = item['step_key'] in completed_steps

    total_steps = len(roadmap_data.get('items', []))
    done_steps = sum(1 for i in roadmap_data.get('items', []) if i.get('completed'))
    progress_pct = int((done_steps / total_steps) * 100) if total_steps else 0

    return render_template(
        'career_ai/roadmap.html',
        profile=profile,
        roadmap=roadmap_data,
        done_steps=done_steps,
        total_steps=total_steps,
        progress_pct=progress_pct,
    )


@career_ai_bp.route('/app/journey', methods=['GET'])
@login_required
def journey():
    user_id = get_authenticated_user_id()
    profile = get_user_profile(user_id)
    db = get_db()
    uid = str(user_id)
    rows = db.execute('SELECT phase, milestone_index, status FROM user_journey_progress WHERE user_id = ?', (uid,)).fetchall()
    done_set = {(r['phase'], r['milestone_index']) for r in rows if r['status'] == 'completed'}

    skills = profile['profile'].get('skills', [])
    primary = skills[0] if skills else 'your core skill'

    phases = [
        {
            'id': 'foundation',
            'name': 'Phase 1 — Foundation & Clarity',
            'timeframe': 'Weeks 1–4',
            'summary': f'Lock in your target role, master fundamentals in {primary}, and clean up baseline resume structure.',
            'milestones': [
                {'title': 'Define one target role & 3 benchmark job descriptions', 'detail': 'Compare real job posts to see exact required skills and responsibilities.', 'xp': 40},
                {'title': 'Audit baseline resume in Resume Lab', 'detail': 'Run an ATS parse check and fix any missing sections or formatting blockers.', 'xp': 50},
                {'title': f'Complete daily fundamentals practice in {primary}', 'detail': 'Solve practical exercises and commit clean, readable code or deliverables.', 'xp': 60},
            ],
        },
        {
            'id': 'building',
            'name': 'Phase 2 — Proof & Portfolio',
            'timeframe': 'Weeks 5–12',
            'summary': 'Close your highest-priority skill gaps and ship 2 verifiable projects with documented results.',
            'milestones': [
                {'title': 'Close top 2 core skill gaps from Gap Analysis', 'detail': 'Work through your Learning Path modules and verify each skill hands-on.', 'xp': 80},
                {'title': 'Ship Portfolio Project #1 with live demo & README', 'detail': 'Include architecture notes, setup steps, and 1 quantified performance or user outcome.', 'xp': 100},
                {'title': 'Export ATS-clean tailored PDF resume in Resume Builder', 'detail': 'Align your project bullets and skills directly to your target role.', 'xp': 70},
            ],
        },
        {
            'id': 'launching',
            'name': 'Phase 3 — Interview Readiness & Outreach',
            'timeframe': 'Weeks 13–16',
            'summary': 'Convert your portfolio and resume into real interviews, iterate on feedback, and close offers.',
            'milestones': [
                {'title': 'Run Application Readiness match on 5 real job posts', 'detail': 'Confirm >75% keyword and skill alignment before sending applications.', 'xp': 60},
                {'title': 'Complete 3 mock technical & behavioral interview drills', 'detail': 'Practice concise STAR stories and walk through your projects clearly.', 'xp': 90},
                {'title': 'Send 10 targeted applications & log responses', 'detail': 'Track response rate weekly and iterate on resume bullets if replies are low.', 'xp': 100},
            ],
        },
    ]

    total_m = 0
    done_m = 0
    for phase in phases:
        for idx, m in enumerate(phase['milestones']):
            total_m += 1
            m['index'] = idx
            m['completed'] = (phase['id'], idx) in done_set
            if m['completed']:
                done_m += 1

    journey_pct = int((done_m / total_m) * 100) if total_m else 0
    return render_template(
        'career_ai/journey.html',
        profile=profile,
        phases=phases,
        done_m=done_m,
        total_m=total_m,
        journey_pct=journey_pct,
    )


@career_ai_bp.route('/app/projects', methods=['GET'])
@login_required
def projects():
    user_id = get_authenticated_user_id()
    profile = get_user_profile(user_id)
    db = get_db()
    uid = str(user_id)
    catalog = _build_project_catalog(profile)
    rows = db.execute('SELECT * FROM user_project_progress WHERE user_id = ?', (uid,)).fetchall()
    prog_map = {r['project_id']: r for r in rows}

    completed_count = 0
    for proj in catalog:
        pr = prog_map.get(proj['id'])
        steps_done = _safe_json(pr['completed_steps'], []) if pr else []
        status = pr['status'] if pr else 'not_started'
        proj['completed_indices'] = steps_done
        proj['completed_count'] = len(steps_done)
        proj['total_deliverables'] = len(proj['deliverables'])
        proj['status'] = status
        proj['progress_pct'] = int((len(steps_done) / max(1, len(proj['deliverables']))) * 100)
        if status == 'completed' or proj['progress_pct'] == 100:
            completed_count += 1

    return render_template(
        'career_ai/projects.html',
        profile=profile,
        projects=catalog,
        completed_projects=completed_count,
    )


@career_ai_bp.route('/app/resume-lab', methods=['GET'])
@login_required
def resume_lab():
    user_id = get_authenticated_user_id()
    uid = str(user_id)
    profile = get_user_profile(user_id)
    db = get_db()
    analyses = [
        dict(r) for r in db.execute(
            'SELECT id, target_role, ats_score, overall_score, skills_found, created_at FROM quick_analyses WHERE user_id = ? ORDER BY created_at DESC LIMIT 6',
            (uid,)
        ).fetchall()
    ]
    for a in analyses:
        a['skills_found'] = _safe_json(a['skills_found'], [])
    return render_template(
        'career_ai/resume_lab.html',
        profile=profile,
        resume_data=profile['resume_data'],
        analyses=analyses,
    )


@career_ai_bp.route('/app/insights', methods=['GET'])
@login_required
def insights():
    user_id = get_authenticated_user_id()
    profile = get_user_profile(user_id)
    data = generate_insights(
        profile['profile'],
        profile['stats'],
        profile['skills'],
        profile['resume_data'],
        user_id=user_id,
    )
    return render_template(
        'career_ai/insights.html',
        profile=profile,
        insights=data,
    )


@career_ai_bp.route('/career')
@career_ai_bp.route('/career/options')
def legacy_career_redirect():
    if get_authenticated_user_id():
        return redirect(url_for('career_ai.dashboard'))
    return redirect(url_for('home') + '#role-explorer')


# =====================================================================
# WORKSPACE JSON APIs (strictly authenticated, safe, persisted)
# =====================================================================

@career_ai_bp.route('/api/profile', methods=['GET', 'POST'])
@login_required
def api_profile():
    user_id = get_authenticated_user_id()
    if request.method == 'POST':
        body = request.get_json(silent=True) or {}
        updated = update_user_profile(user_id, body)
        return jsonify({'success': True, 'profile': updated})
    return jsonify({'success': True, 'profile': get_user_profile(user_id)})


@career_ai_bp.route('/api/roadmap', methods=['GET'])
@login_required
def api_roadmap():
    user_id = get_authenticated_user_id()
    profile = get_user_profile(user_id)
    data = _normalize_roadmap(generate_roadmap(profile['profile'], profile['stats']), profile['profile'])
    return jsonify({'success': True, 'roadmap': data})


@career_ai_bp.route('/api/roadmap-step/toggle', methods=['POST'])
@login_required
def api_toggle_roadmap_step():
    user_id = get_authenticated_user_id()
    uid = str(user_id)
    body = request.get_json(silent=True) or {}
    step_key = str(body.get('step_key', '')).strip()[:140]
    title = str(body.get('title', 'Roadmap step')).strip()[:160]
    if not step_key:
        return jsonify({'success': False, 'error': 'step_key is required'}), 400

    db = get_db()
    existing = db.execute('SELECT completed FROM user_roadmap_step_progress WHERE user_id = ? AND step_key = ?', (uid, step_key)).fetchone()
    now = datetime.utcnow().isoformat()

    if existing and existing['completed']:
        db.execute('DELETE FROM user_roadmap_step_progress WHERE user_id = ? AND step_key = ?', (uid, step_key))
        db.commit()
        completed = False
        xp_earned = 0
    else:
        db.execute(
            'INSERT OR REPLACE INTO user_roadmap_step_progress (user_id, step_key, completed, completed_at) VALUES (?, ?, 1, ?)',
            (uid, step_key, now)
        )
        _award_xp(db, uid, 40, 'roadmap_step', f"Completed roadmap step: {title}", step_key)
        db.commit()
        completed = True
        xp_earned = 40

    profile = get_user_profile(user_id)
    return jsonify({'success': True, 'completed': completed, 'xp_earned': xp_earned, 'stats': profile['stats']})


@career_ai_bp.route('/api/journey/toggle', methods=['POST'])
@login_required
def api_toggle_journey():
    user_id = get_authenticated_user_id()
    uid = str(user_id)
    body = request.get_json(silent=True) or {}
    phase = str(body.get('phase', '')).strip()
    try:
        idx = int(body.get('milestone_index'))
    except (ValueError, TypeError):
        return jsonify({'success': False, 'error': 'Invalid milestone_index'}), 400
    title = str(body.get('title', 'Journey milestone')).strip()[:160]
    xp = int(body.get('xp', 50)) if str(body.get('xp', '')).isdigit() else 50

    db = get_db()
    existing = db.execute(
        'SELECT status FROM user_journey_progress WHERE user_id = ? AND phase = ? AND milestone_index = ?',
        (uid, phase, idx)
    ).fetchone()
    now = datetime.utcnow().isoformat()
    if existing and existing['status'] == 'completed':
        db.execute(
            'DELETE FROM user_journey_progress WHERE user_id = ? AND phase = ? AND milestone_index = ?',
            (uid, phase, idx)
        )
        db.commit()
        completed = False
        xp_earned = 0
    else:
        db.execute(
            'INSERT OR REPLACE INTO user_journey_progress (user_id, phase, milestone_index, status, updated_at) VALUES (?, ?, ?, ?, ?)',
            (uid, phase, idx, 'completed', now)
        )
        _award_xp(db, uid, min(120, max(20, xp)), 'journey_milestone', f"Completed milestone: {title}", f"{phase}_{idx}")
        db.commit()
        completed = True
        xp_earned = min(120, max(20, xp))

    return jsonify({'success': True, 'completed': completed, 'xp_earned': xp_earned})


@career_ai_bp.route('/api/project/toggle', methods=['POST'])
@login_required
def api_toggle_project():
    user_id = get_authenticated_user_id()
    uid = str(user_id)
    body = request.get_json(silent=True) or {}
    project_id = str(body.get('project_id', '')).strip()
    try:
        step_idx = int(body.get('step_index'))
    except (ValueError, TypeError):
        return jsonify({'success': False, 'error': 'Invalid step_index'}), 400
    total_steps = max(1, int(body.get('total_steps', 4))) if str(body.get('total_steps', '')).isdigit() else 4
    project_title = str(body.get('project_title', 'Portfolio project')).strip()[:140]
    if not project_id:
        return jsonify({'success': False, 'error': 'project_id is required'}), 400

    db = get_db()
    row = db.execute('SELECT completed_steps FROM user_project_progress WHERE user_id = ? AND project_id = ?', (uid, project_id)).fetchone()
    steps = _safe_json(row['completed_steps'], []) if row else []
    now = datetime.utcnow().isoformat()

    if step_idx in steps:
        steps.remove(step_idx)
        xp_earned = 0
    else:
        steps.append(step_idx)
        xp_earned = 35
        _award_xp(db, uid, 35, 'project_step', f"Progress on {project_title}", f"{project_id}_{step_idx}")

    status = 'completed' if len(steps) >= total_steps else ('in_progress' if steps else 'not_started')
    db.execute(
        '''INSERT INTO user_project_progress (user_id, project_id, status, completed_steps, updated_at)
           VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(user_id, project_id) DO UPDATE SET
               status = excluded.status, completed_steps = excluded.completed_steps, updated_at = excluded.updated_at''',
        (uid, project_id, status, json.dumps(sorted(steps)), now)
    )
    db.commit()
    return jsonify({'success': True, 'completed_steps': sorted(steps), 'status': status, 'xp_earned': xp_earned})


@career_ai_bp.route('/api/insights', methods=['GET'])
@login_required
def api_insights():
    user_id = get_authenticated_user_id()
    profile = get_user_profile(user_id)
    data = generate_insights(
        profile['profile'],
        profile['stats'],
        profile['skills'],
        profile['resume_data'],
        user_id=user_id,
    )
    return jsonify({'success': True, 'insights': data})


@career_ai_bp.route('/api/task-complete', methods=['POST'])
@login_required
def api_task_complete():
    """Mark a task complete safely (fixes sqlite3.Row.get() bug & prevents duplicate XP)."""
    user_id = get_authenticated_user_id()
    uid = str(user_id)
    body = request.get_json(silent=True) or {}
    task_key = str(body.get('task_key') or body.get('task_id') or '').strip()[:140]
    task_title = str(body.get('task_title') or body.get('title') or 'Career task').strip()[:160]

    db = get_db()
    if task_key:
        existing = db.execute(
            'SELECT id FROM task_completion WHERE user_id = ? AND task_key = ?',
            (uid, task_key)
        ).fetchone()
        if existing:
            profile = get_user_profile(user_id)
            return jsonify({'success': True, 'already_completed': True, 'stats': profile['stats']})

    now = datetime.utcnow().isoformat()
    xp = 30
    db.execute(
        'INSERT INTO task_completion (user_id, task_key, task_title, xp_earned, completed_at) VALUES (?, ?, ?, ?, ?)',
        (uid, task_key or None, task_title, xp, now)
    )
    _award_xp(db, uid, xp, 'task_completed', task_title, task_key or None)
    db.commit()
    profile = get_user_profile(user_id)
    return jsonify({'success': True, 'xp_earned': xp, 'stats': profile['stats']})


@career_ai_bp.route('/api/action-complete/<int:action_id>', methods=['POST'])
@login_required
def api_action_complete(action_id):
    user_id = get_authenticated_user_id()
    from services.data_sync import sync_action_completion
    try:
        profile = sync_action_completion(user_id, action_id)
        return jsonify({'success': True, 'profile': profile})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400


@career_ai_bp.route('/api/mentor/ask', methods=['POST'])
@login_required
def api_mentor_ask():
    """Real grounded career advisor chat backed by SQLite profile, resume & gap context."""
    user_id = get_authenticated_user_id()
    uid = str(user_id)
    body = request.get_json(silent=True) or {}
    question = str(body.get('question', '')).strip()
    if not question:
        return jsonify({'success': False, 'error': 'Please enter a question.'}), 400
    if len(question) > 1200:
        return jsonify({'success': False, 'error': 'Please keep your question under 1,200 characters.'}), 400

    sub = SubscriptionManager.get_subscription(user_id)
    can_use, _ = UsageTracker.can_use_feature(user_id, 'chatbot_message', sub.get('tier', 'free'))
    if not can_use:
        return jsonify({'success': False, 'error': 'Daily advisor limit reached. Try again tomorrow or upgrade your plan.'}), 429

    session_id = session.get('chat_session_id') or f"user_{user_id}"
    session['chat_session_id'] = session_id

    bot = CareerChatbot(user_id=user_id, session_id=session_id)
    result = bot.generate_response(question)
    answer = result.get('response', '')
    bot.save_message(question, answer)
    UsageTracker.increment_usage(user_id, 'chatbot_message')

    return jsonify({
        'success': True,
        'response': answer,
        'context_used': bool(bot.load_user_workspace_context()),
    })


@career_ai_bp.route('/api/mentor/history', methods=['GET'])
@login_required
def api_mentor_history():
    user_id = get_authenticated_user_id()
    session_id = session.get('chat_session_id') or f"user_{user_id}"
    bot = CareerChatbot(user_id=user_id, session_id=session_id)
    rows = bot.get_conversation_history(limit=15)
    history = [{'id': r['id'], 'question': r['message'], 'response': r['response'], 'created_at': r['created_at']} for r in rows]
    return jsonify({'success': True, 'history': history})


def _handle_resume_upload_request():
    """Core shared resume upload analysis (safe for guests & persists when authenticated)."""
    user_id = get_authenticated_user_id()
    target_role = str(request.form.get('target_role') or request.form.get('role') or '').strip()

    uploaded = request.files.get('resume') or request.files.get('resume_file')
    pasted_text = str(request.form.get('resume_text') or '').strip()

    text = ''
    filename = 'pasted_resume.txt'
    temp_path = None

    try:
        if uploaded and uploaded.filename:
            filename = secure_filename(uploaded.filename)
            ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
            if ext not in ALLOWED_RESUME_EXTS:
                return jsonify({'success': False, 'error': 'Unsupported file format. Please upload PDF, DOCX, or TXT.'}), 400
            raw_bytes = uploaded.read()
            if len(raw_bytes) > MAX_RESUME_BYTES:
                return jsonify({'success': False, 'error': 'File is too large (max 8 MB).'}), 400
            upload_dir = current_app.config.get('UPLOAD_FOLDER') or os.path.join(current_app.root_path, 'uploads')
            os.makedirs(upload_dir, exist_ok=True)
            temp_path = os.path.join(upload_dir, f"tmp_{secrets.token_hex(6)}_{filename}")
            with open(temp_path, 'wb') as f:
                f.write(raw_bytes)
            text, warnings = ResumeTextExtractor.extract_from_file(temp_path)
            if not text:
                return jsonify({'success': False, 'error': '; '.join(warnings) or 'Could not extract readable text from this file.'}), 400
        elif pasted_text:
            if len(pasted_text) < 40:
                return jsonify({'success': False, 'error': 'Please paste at least 40 characters of resume text to analyze.'}), 400
            text = pasted_text
        else:
            return jsonify({'success': False, 'error': 'Upload a resume file (PDF, DOCX, TXT) or paste your resume text.'}), 400

        # Parse & score
        parsed_basic = parse_resume_text(text)
        ats_res = score_ats(text)
        full_res = parse_resume(text)
        quality_score = int((ats_res.get('ats_score', 0) * 0.6) + (full_res.get('overall_score', 0) * 0.4))

        # Keyword match against target role if specified
        role_match = None
        if target_role:
            from routes.features_routes import ROLE_CATALOG
            t_low = target_role.lower().strip()
            matched_role = ROLE_CATALOG.get(t_low.replace(' ', '-')) or next(
                (r for r in ROLE_CATALOG.values() if t_low in r['title'].lower()),
                None
            )
            role_info = {
                'role': matched_role['title'] if matched_role else target_role,
                'required_skills': matched_role['core_skills'] if matched_role else ['Python', 'SQL', 'Git', 'REST APIs'],
            }
            req = (role_info or {}).get('required_skills', [])
            all_found = [s.lower() for s in (full_res.get('skills', []) + parsed_basic.get('skills', []))]
            matched = [s for s in req if any(s.lower() in fs or fs in s.lower() for fs in all_found)]
            missing = [s for s in req if s not in matched]
            role_match = {
                'target_role': (role_info or {}).get('role', target_role),
                'matched_skills': matched,
                'missing_skills': missing,
                'match_percentage': int((len(matched) / max(1, len(req))) * 100),
            }

        recommendations = list(full_res.get('recommendations', []))
        if role_match and role_match['missing_skills']:
            recommendations.insert(0, f"Add demonstrable experience or project proof for target-role skills: {', '.join(role_match['missing_skills'][:5])}.")

        response_payload = {
            'filename': filename,
            'ats_score': ats_res.get('ats_score', 0),
            'overall_score': quality_score,
            'breakdown': full_res.get('breakdown', {}),
            'ats_details': ats_res,
            'skills_found': list(dict.fromkeys(full_res.get('skills', []) + parsed_basic.get('skills', []))),
            'experience_years': parsed_basic.get('experience_years', 0),
            'education': parsed_basic.get('education', []),
            'recommendations': recommendations,
            'priority_gaps': full_res.get('priority_gaps', []),
            'role_match': role_match,
            'word_count': len(text.split()),
        }

        if user_id is not None:
            sub = SubscriptionManager.get_subscription(user_id)
            can_use, _ = UsageTracker.can_use_feature(user_id, 'resume_upload', sub.get('tier', 'free'))
            if not can_use:
                return jsonify({'success': False, 'error': 'Daily resume analysis limit reached for your current plan.'}), 429

            db = get_db()
            update_user_profile(user_id, {
                'resume_data': {
                    'resume_text': text[:5000],
                    'ats_score': ats_res.get('ats_score', 0),
                    'overall_score': quality_score,
                    'skills': response_payload['skills_found'],
                    'recommendations': recommendations,
                    'target_role': target_role or (role_match['target_role'] if role_match else ''),
                    'formatting_score': full_res.get('breakdown', {}).get('format', 0),
                    'keyword_score': full_res.get('breakdown', {}).get('keywords', 0),
                    'completeness_score': full_res.get('breakdown', {}).get('completeness', 0),
                }
            })
            run_full_pipeline(db, str(user_id), parsed_basic, ats_res, quality_score, target_role or None)
            UsageTracker.increment_usage(user_id, 'resume_upload')
            UserOnboarding.update_onboarding_step(user_id, 'resume', True)
            response_payload['saved_to_profile'] = True
        else:
            response_payload['saved_to_profile'] = False

        return jsonify({'success': True, 'result': response_payload})
    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass


@career_ai_bp.route('/app/resume-lab/analyze', methods=['POST'])
@login_required
def resume_lab_analyze():
    return _handle_resume_upload_request()


@career_ai_bp.route('/app/resume-lab/analyze-text', methods=['POST'])
def resume_lab_analyze_text():
    """Allow guests on landing page or signed-in users in Resume Lab to score pasted resume text."""
    if not get_authenticated_user_id():
        guest_key = f"guest_ats:{request.remote_addr or 'unknown'}"
        if session.get('guest_ats_count', 0) >= 15:
            return jsonify({'success': False, 'error': 'Guest preview limit reached. Create a free account for unlimited analyses.'}), 429
        session['guest_ats_count'] = session.get('guest_ats_count', 0) + 1
    return _handle_resume_upload_request()
