"""Career Intelligence Features Blueprint - Target Role, Skill Gap, Resume Health, Confidence, Timeline, Check-in, Decisions, Readiness."""
import json
from datetime import datetime, timedelta
from flask import Blueprint, render_template, request, redirect, url_for, jsonify, flash
from database.db import get_db
from services.auth_service import login_required, get_authenticated_user_id
from services.profile_service import get_user_profile
from services.skill_gap_analyzer import SkillGapAnalyzer, normalize_priority_gaps

features_bp = Blueprint('features', __name__, url_prefix='/features')

ROLE_CATALOG = {
    'frontend-engineer': {
        'id': 'frontend-engineer',
        'title': 'Frontend Engineer',
        'category': 'Engineering',
        'summary': 'Build fast, accessible web applications using modern JavaScript, React, CSS architecture, and browser performance fundamentals.',
        'salary_range': '₹6–18 LPA (India) / $75k–$135k (Global remote)',
        'demand': 'High',
        'core_skills': ['JavaScript', 'React', 'HTML/CSS', 'Git', 'REST APIs', 'Testing'],
        'bonus_skills': ['TypeScript', 'Web Performance', 'Accessibility', 'Next.js'],
        'milestones': [
            {'day': 30, 'title': 'Core UI & JavaScript fluency', 'detail': 'Master DOM, ES6+, responsive CSS, and ship 2 interactive web tools.'},
            {'day': 60, 'title': 'Production React & API integration', 'detail': 'Build a full-featured app with routing, state, error states, and clean component structure.'},
            {'day': 90, 'title': 'Testing, accessibility & portfolio launch', 'detail': 'Add unit/component tests, hit 95+ Lighthouse accessibility, polish README, and apply.'},
        ],
    },
    'backend-engineer': {
        'id': 'backend-engineer',
        'title': 'Backend Software Engineer',
        'category': 'Engineering',
        'summary': 'Design APIs, data models, authentication, background jobs, and reliable server-side systems.',
        'salary_range': '₹7–22 LPA (India) / $85k–$150k (Global remote)',
        'demand': 'Very High',
        'core_skills': ['Python', 'SQL', 'REST APIs', 'Data Structures', 'Git', 'System Design'],
        'bonus_skills': ['Docker', 'PostgreSQL', 'Redis', 'CI/CD'],
        'milestones': [
            {'day': 30, 'title': 'Language, Git & SQL foundations', 'detail': 'Build CLI and CRUD services with clean queries and relational schema design.'},
            {'day': 60, 'title': 'Production REST API & auth', 'detail': 'Ship a documented API with authentication, validation, pagination, and automated tests.'},
            {'day': 90, 'title': 'Deployment & system design basics', 'detail': 'Containerize with Docker, deploy live, and practice caching and indexing trade-offs.'},
        ],
    },
    'data-analyst': {
        'id': 'data-analyst',
        'title': 'Data Analyst',
        'category': 'Data & Analytics',
        'summary': 'Turn raw business data into clean SQL queries, dashboards, and actionable recommendations stakeholders trust.',
        'salary_range': '₹5–14 LPA (India) / $65k–$115k (Global remote)',
        'demand': 'High',
        'core_skills': ['SQL', 'Excel', 'Python', 'Statistics', 'Data Visualization', 'Communication'],
        'bonus_skills': ['Pandas', 'Tableau', 'Power BI', 'A/B Testing'],
        'milestones': [
            {'day': 30, 'title': 'Advanced SQL & spreadsheet modeling', 'detail': 'Practice joins, window functions, CTEs, and clean cohort analysis.'},
            {'day': 60, 'title': 'Python analysis & dashboarding', 'detail': 'Analyze 2 public datasets end-to-end and present an executive-ready visual summary.'},
            {'day': 90, 'title': 'Business case portfolio & storytelling', 'detail': 'Publish 3 case studies framing problem, query/approach, insight, and decision.'},
        ],
    },
    'ml-data-scientist': {
        'id': 'ml-data-scientist',
        'title': 'Machine Learning / Data Scientist',
        'category': 'Data & Analytics',
        'summary': 'Build, evaluate, and deploy statistical and machine learning models grounded in rigorous validation.',
        'salary_range': '₹8–24 LPA (India) / $95k–$160k (Global remote)',
        'demand': 'High',
        'core_skills': ['Python', 'Statistics', 'Machine Learning', 'SQL', 'Pandas', 'Model Evaluation'],
        'bonus_skills': ['Scikit-Learn', 'PyTorch', 'Docker', 'MLOps'],
        'milestones': [
            {'day': 30, 'title': 'Math, Python data stack & SQL', 'detail': 'Solidify probability, hypothesis testing, pandas, and feature cleaning.'},
            {'day': 60, 'title': 'Supervised ML & disciplined evaluation', 'detail': 'Build 2 end-to-end pipelines comparing baselines with proper cross-validation.'},
            {'day': 90, 'title': 'Deployed model & technical writeup', 'detail': 'Wrap a model behind an API or Streamlit dashboard and document failure modes.'},
        ],
    },
    'product-analyst': {
        'id': 'product-analyst',
        'title': 'Product Manager / Analyst',
        'category': 'Product & Business',
        'summary': 'Define metrics, run user research, prioritize roadmaps, and align engineering and design around measurable outcomes.',
        'salary_range': '₹7–20 LPA (India) / $85k–$145k (Global remote)',
        'demand': 'Moderate–High',
        'core_skills': ['User Research', 'SQL', 'Product Strategy', 'Data Analysis', 'Communication', 'Wireframing'],
        'bonus_skills': ['A/B Testing', 'Figma', 'Analytics Tools', 'Agile'],
        'milestones': [
            {'day': 30, 'title': 'Product metrics & customer interviews', 'detail': 'Learn funnel/retention metrics and conduct 3 structured problem interviews.'},
            {'day': 60, 'title': 'PRDs & data-backed teardowns', 'detail': 'Write 2 crisp product specs with clear user stories, edge cases, and success criteria.'},
            {'day': 90, 'title': 'Portfolio of case studies & execution', 'detail': 'Publish 2 product teardowns with metric trees and prioritized roadmap trade-offs.'},
        ],
    },
    'ui-ux-designer': {
        'id': 'ui-ux-designer',
        'title': 'UI/UX Product Designer',
        'category': 'Design',
        'summary': 'Research user workflows, design accessible interfaces and design systems, and validate prototypes before engineering builds.',
        'salary_range': '₹5–16 LPA (India) / $70k–$125k (Global remote)',
        'demand': 'Moderate–High',
        'core_skills': ['Figma', 'User Research', 'Wireframing', 'Prototyping', 'Design Systems', 'Accessibility'],
        'bonus_skills': ['HTML/CSS', 'Usability Testing', 'Interaction Design'],
        'milestones': [
            {'day': 30, 'title': 'Typography, layout & component systems', 'detail': 'Rebuild 2 real product flows in Figma with clear spacing and accessible contrast.'},
            {'day': 60, 'title': 'Research-backed case studies', 'detail': 'Conduct usability tests, synthesize findings, and iterate on a complex multi-step flow.'},
            {'day': 90, 'title': 'Crafted portfolio & handoff polish', 'detail': 'Publish 2–3 concise case studies emphasizing decisions, constraints, and outcomes.'},
        ],
    },
}


def _compute_role_match(user_skills, role):
    """Compare user's recorded skills against a catalog role."""
    user_lower = [str(s).lower().strip() for s in (user_skills or []) if str(s).strip()]
    matched = []
    missing_core = []
    missing_bonus = []

    def _has(skill_name):
        s_low = skill_name.lower()
        tokens = [t for t in s_low.replace('/', ' ').replace('-', ' ').split() if len(t) > 1]
        return any(
            s_low in u or u in s_low or any(tok in u for tok in tokens)
            for u in user_lower
        )

    for s in role['core_skills']:
        if _has(s):
            matched.append(s)
        else:
            missing_core.append(s)

    for s in role['bonus_skills']:
        if _has(s):
            matched.append(s)
        else:
            missing_bonus.append(s)

    score = int((len(matched) / max(1, len(role['core_skills']) + 2)) * 100)
    score = min(100, score)
    return {
        'score': score,
        'matched': matched,
        'missing_core': missing_core,
        'missing_bonus': missing_bonus,
    }


def _infer_role_id_from_profile(profile):
    text = ' '.join([
        str(profile['user'].get('career_interest') or ''),
        ' '.join(profile['profile'].get('interests') or []),
        ' '.join(profile['profile'].get('goals') or []),
        ' '.join(profile['profile'].get('skills') or []),
    ]).lower()
    if any(k in text for k in ['front', 'react', 'ui', 'web dev']):
        return 'frontend-engineer'
    if any(k in text for k in ['backend', 'api', 'python', 'node', 'flask', 'django', 'software', 'code', 'engineer']):
        return 'backend-engineer'
    if any(k in text for k in ['machine learning', 'ml', 'data scien', 'ai']):
        return 'ml-data-scientist'
    if any(k in text for k in ['data', 'sql', 'analyst']):
        return 'data-analyst'
    if any(k in text for k in ['design', 'ux', 'figma']):
        return 'ui-ux-designer'
    if any(k in text for k in ['product', 'management', 'business']):
        return 'product-analyst'
    return 'backend-engineer'


def _get_active_target_role(db, uid, profile):
    row = db.execute('SELECT target_role FROM career_timeline WHERE user_id = ?', (uid,)).fetchone()
    role_id = None
    if row and row['target_role']:
        raw = row['target_role'].lower().strip()
        if raw in ROLE_CATALOG:
            role_id = raw
        else:
            for rid, rdata in ROLE_CATALOG.items():
                if raw in rdata['title'].lower() or rid in raw:
                    role_id = rid
                    break
    if not role_id:
        role_id = _infer_role_id_from_profile(profile)
    return ROLE_CATALOG.get(role_id, ROLE_CATALOG['backend-engineer'])


@features_bp.route('/dashboard')
@login_required
def features_dashboard():
    return redirect(url_for('career_ai.dashboard'))


@features_bp.route('/launch')
@login_required
def launch():
    user_id = get_authenticated_user_id()
    profile = get_user_profile(user_id)
    return render_template('features/launch.html', profile=profile, roles=ROLE_CATALOG)


@features_bp.route('/target-role', methods=['GET', 'POST'])
@login_required
def target_role():
    user_id = get_authenticated_user_id()
    uid = str(user_id)
    profile = get_user_profile(user_id)
    db = get_db()

    if request.method == 'POST':
        selected_id = request.form.get('role_id', '').strip()
        if selected_id in ROLE_CATALOG:
            now = datetime.utcnow().isoformat()
            existing = db.execute('SELECT id FROM career_timeline WHERE user_id = ?', (uid,)).fetchone()
            role_title = ROLE_CATALOG[selected_id]['title']
            if existing:
                db.execute('UPDATE career_timeline SET target_role = ?, updated_at = ? WHERE user_id = ?', (role_title, now, uid))
            else:
                db.execute(
                    '''INSERT INTO career_timeline (user_id, target_role, current_level, timeline_months, created_at, updated_at)
                       VALUES (?, ?, ?, 6, ?, ?)''',
                    (uid, role_title, profile['user'].get('experience_level', 'beginner'), now, now)
                )
            db.commit()
            flash(f"Target role updated to {role_title}. Your gap analysis and timeline are now aligned.", 'success')
            return redirect(url_for('features.target_role', role=selected_id))

    selected_id = request.args.get('role')
    if selected_id and selected_id in ROLE_CATALOG:
        active_role = ROLE_CATALOG[selected_id]
    else:
        active_role = _get_active_target_role(db, uid, profile)

    user_skills = profile['profile'].get('skills', []) + profile['resume_data'].get('skills_found', [])
    matches = {rid: _compute_role_match(user_skills, r) for rid, r in ROLE_CATALOG.items()}
    active_match = matches[active_role['id']]

    return render_template(
        'features/target_role.html',
        profile=profile,
        roles=ROLE_CATALOG,
        active_role=active_role,
        active_match=active_match,
        matches=matches,
    )


@features_bp.route('/skill-gap', methods=['GET', 'POST'])
@login_required
def skill_gap():
    user_id = get_authenticated_user_id()
    uid = str(user_id)
    profile = get_user_profile(user_id)
    db = get_db()
    active_role = _get_active_target_role(db, uid, profile)

    if request.method == 'POST' and request.form.get('action') == 'recalculate':
        merged_skills = list(dict.fromkeys(profile['profile'].get('skills', []) + profile['resume_data'].get('skills_found', [])))
        SkillGapAnalyzer.analyze_gaps(
            uid,
            profile={
                'career_goals': active_role['title'],
                'interests': profile['profile'].get('interests', []),
                'current_skills': merged_skills,
            }
        )
        flash('Skill gap analysis recalculated against your active target role.', 'success')
        return redirect(url_for('features.skill_gap'))

    gap_data = SkillGapAnalyzer.get_gap_analysis(uid)
    role_match = _compute_role_match(
        profile['profile'].get('skills', []) + profile['resume_data'].get('skills_found', []),
        active_role
    )
    if not gap_data:
        # Build on-the-fly recommendation preview without crashing
        role_title = active_role['title']
        gap_data = {
            'core_gaps': [{'skill': s, 'importance': 'critical', 'why': f'Core requirement for {role_title}'} for s in role_match['missing_core']],
            'supporting_gaps': [{'skill': s, 'importance': 'high', 'why': f'Differentiator for {role_title}'} for s in role_match['missing_bonus']],
            'strengths': role_match['matched'],
            'summary': f"Based on your recorded skills, you match {len(role_match['matched'])} of {len(active_role['core_skills']) + 2} core benchmarks for {role_title}."
        }

    formatted_core = [SkillGapAnalyzer.format_gap_explanation(g) for g in gap_data.get('core_gaps', [])]
    formatted_supporting = [SkillGapAnalyzer.format_gap_explanation(g) for g in gap_data.get('supporting_gaps', [])]

    return render_template(
        'features/skill_gap.html',
        profile=profile,
        active_role=active_role,
        gap_data=gap_data,
        core_gaps=formatted_core,
        supporting_gaps=formatted_supporting,
        role_match=role_match,
    )


@features_bp.route('/resume-health')
@login_required
def resume_health():
    user_id = get_authenticated_user_id()
    uid = str(user_id)
    profile = get_user_profile(user_id)
    db = get_db()

    health_row = db.execute('SELECT * FROM resume_health WHERE user_id = ?', (uid,)).fetchone()
    sections = db.execute('SELECT * FROM resume_sections WHERE user_id = ? ORDER BY priority DESC', (uid,)).fetchall()

    health = dict(health_row) if health_row else None
    if health and health.get('suggestions'):
        try:
            health['suggestions'] = json.loads(health['suggestions'])
        except Exception:
            health['suggestions'] = []

    return render_template(
        'features/resume_health.html',
        profile=profile,
        health=health,
        sections=[dict(s) for s in sections],
    )


@features_bp.route('/career-confidence')
@login_required
def career_confidence():
    user_id = get_authenticated_user_id()
    uid = str(user_id)
    profile = get_user_profile(user_id)
    db = get_db()

    stats = profile['stats']
    resume_data = profile['resume_data']
    resume_strength = int(resume_data.get('ats_score') or 0)
    skills_count = len(profile['profile'].get('skills', []))
    skill_readiness = min(100, skills_count * 14 + min(30, stats.get('tasks_completed', 0) * 6))
    momentum = min(100, stats.get('current_streak', 0) * 12 + stats.get('tasks_completed', 0) * 8)
    overall = int(round((resume_strength * 0.4) + (skill_readiness * 0.4) + (momentum * 0.2)))

    trend = 'steady'
    if overall >= 75:
        trend = 'strong'
    elif overall < 35:
        trend = 'needs-focus'

    now = datetime.utcnow().isoformat()
    db.execute(
        '''INSERT INTO confidence_index (user_id, resume_strength, skill_readiness, market_alignment, overall_score, trend, updated_at, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(user_id) DO UPDATE SET
               resume_strength = excluded.resume_strength,
               skill_readiness = excluded.skill_readiness,
               market_alignment = excluded.market_alignment,
               overall_score = excluded.overall_score,
               trend = excluded.trend,
               updated_at = excluded.updated_at''',
        (uid, resume_strength, skill_readiness, momentum, overall, trend, now, now)
    )
    db.commit()

    breakdown = {
        'resume_strength': resume_strength,
        'skill_readiness': skill_readiness,
        'action_momentum': momentum,
        'overall': overall,
        'trend': trend,
    }
    return render_template('features/career_confidence.html', profile=profile, breakdown=breakdown)


@features_bp.route('/career-timeline', methods=['GET', 'POST'])
@login_required
def career_timeline():
    user_id = get_authenticated_user_id()
    uid = str(user_id)
    profile = get_user_profile(user_id)
    db = get_db()

    if request.method == 'POST':
        target_role = request.form.get('target_role', '').strip()[:100]
        current_level = request.form.get('current_level', 'beginner').strip()[:50]
        try:
            months = max(1, min(24, int(request.form.get('timeline_months', 6))))
        except (ValueError, TypeError):
            months = 6
        now = datetime.utcnow().isoformat()
        existing = db.execute('SELECT id FROM career_timeline WHERE user_id = ?', (uid,)).fetchone()
        if existing:
            db.execute(
                'UPDATE career_timeline SET target_role = ?, current_level = ?, timeline_months = ?, updated_at = ? WHERE user_id = ?',
                (target_role, current_level, months, now, uid)
            )
        else:
            db.execute(
                '''INSERT INTO career_timeline (user_id, current_role, current_level, target_role, timeline_months, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)''',
                (uid, profile['user'].get('career_interest', ''), current_level, target_role, months, now, now)
            )
        db.commit()
        flash('Career timeline saved.', 'success')
        return redirect(url_for('features.career_timeline'))

    row = db.execute('SELECT * FROM career_timeline WHERE user_id = ?', (uid,)).fetchone()
    active_role = _get_active_target_role(db, uid, profile)
    timeline = dict(row) if row else {
        'target_role': active_role['title'],
        'current_level': profile['user'].get('experience_level', 'beginner'),
        'timeline_months': 6,
    }
    months = int(timeline.get('timeline_months') or 6)
    now_dt = datetime.utcnow()
    milestones = []
    for idx, m in enumerate(active_role['milestones']):
        target_date = (now_dt + timedelta(days=int((m['day'] / 90.0) * months * 30))).strftime('%b %Y')
        milestones.append({**m, 'target_date': target_date, 'step': idx + 1})

    return render_template(
        'features/career_timeline.html',
        profile=profile,
        timeline=timeline,
        active_role=active_role,
        milestones=milestones,
        roles=ROLE_CATALOG,
    )


@features_bp.route('/weekly-checkin', methods=['GET', 'POST'])
@login_required
def weekly_checkin():
    user_id = get_authenticated_user_id()
    uid = str(user_id)
    profile = get_user_profile(user_id)
    db = get_db()

    week_start = (datetime.utcnow().date() - timedelta(days=datetime.utcnow().weekday())).isoformat()
    prompts = [
        'What concrete work did you complete or ship this week?',
        'What is the single biggest obstacle slowing your job readiness?',
        'What are the 2 specific deliverables you will finish next week?',
    ]
    current_prompt = f"Weekly review for week of {week_start}"

    if request.method == 'POST':
        response_text = request.form.get('response', '').strip()
        progress_text = request.form.get('areas_of_progress', '').strip()
        challenges_text = request.form.get('challenges', '').strip()
        actions_text = request.form.get('actions_planned', '').strip()
        try:
            rating = max(1, min(5, int(request.form.get('confidence_rating', 3))))
        except (ValueError, TypeError):
            rating = 3

        if not response_text and progress_text:
            response_text = progress_text

        now = datetime.utcnow().isoformat()
        db.execute(
            '''INSERT INTO weekly_checkins
               (user_id, week_start_date, prompt, response, areas_of_progress, challenges, actions_planned, confidence_rating, completed_at, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(user_id, week_start_date) DO UPDATE SET
                   response = excluded.response,
                   areas_of_progress = excluded.areas_of_progress,
                   challenges = excluded.challenges,
                   actions_planned = excluded.actions_planned,
                   confidence_rating = excluded.confidence_rating,
                   completed_at = excluded.completed_at''',
            (uid, week_start, current_prompt, response_text, progress_text, challenges_text, actions_text, rating, now, now)
        )
        db.commit()
        flash('Weekly check-in logged. Consistent reflection keeps your plan realistic.', 'success')
        return redirect(url_for('features.weekly_checkin'))

    this_week = db.execute('SELECT * FROM weekly_checkins WHERE user_id = ? AND week_start_date = ?', (uid, week_start)).fetchone()
    history = [
        dict(r) for r in db.execute(
            'SELECT * FROM weekly_checkins WHERE user_id = ? ORDER BY week_start_date DESC LIMIT 8',
            (uid,)
        ).fetchall()
    ]
    return render_template(
        'features/weekly_checkin.html',
        profile=profile,
        week_start=week_start,
        prompts=prompts,
        this_week=dict(this_week) if this_week else None,
        history=history,
    )


@features_bp.route('/decision-support', methods=['GET', 'POST'])
@login_required
def decision_support():
    user_id = get_authenticated_user_id()
    uid = str(user_id)
    profile = get_user_profile(user_id)
    db = get_db()
    latest_analysis = None

    if request.method == 'POST':
        context = request.form.get('decision_context', 'Career Strategy').strip()[:100]
        question = request.form.get('question', '').strip()
        option_a = request.form.get('option_a', '').strip()[:120]
        option_b = request.form.get('option_b', '').strip()[:120]
        if len(question) >= 5:
            active_role = _get_active_target_role(db, uid, profile)
            skills = profile['profile'].get('skills', [])
            skills_str = ', '.join(skills[:5]) if skills else 'your current skills'
            if option_a and option_b:
                pick = ('Option A (' + option_a + ')') if len(skills) >= 3 else 'the lower-risk path that lets you ship visible work'
                role_title = active_role['title']
                rec = (
                    f"Evaluate both options against your immediate goal ({role_title}). "
                    f"With your current background in {skills_str}, prioritize **{pick}** "
                    "if it produces a verifiable portfolio artifact within 30 days; otherwise choose the path that closes your core skill gap fastest."
                )
            else:
                role_title = active_role['title']
                rec = (
                    f"For your question under {context}, anchor your decision to evidence: "
                    f"1) Does this strengthen your match for {role_title}? "
                    f"2) Can you test a smaller version in 2 weeks before committing months? "
                    f"Given your current skills ({skills_str}), pick the reversible step that builds concrete proof fastest."
                )
            now = datetime.utcnow().isoformat()
            db.execute(
                '''INSERT INTO decision_support (user_id, decision_context, question, analysis_data, recommendation, confidence_level, created_at)
                   VALUES (?, ?, ?, ?, ?, 'high', ?)''',
                (uid, context, question, json.dumps({'option_a': option_a, 'option_b': option_b}), rec, now)
            )
            db.commit()
            latest_analysis = {'context': context, 'question': question, 'recommendation': rec, 'option_a': option_a, 'option_b': option_b}

    past_decisions = [
        dict(r) for r in db.execute(
            'SELECT * FROM decision_support WHERE user_id = ? ORDER BY created_at DESC LIMIT 6',
            (uid,)
        ).fetchall()
    ]
    return render_template(
        'features/decision_support.html',
        profile=profile,
        latest_analysis=latest_analysis,
        past_decisions=past_decisions,
    )


@features_bp.route('/application-readiness', methods=['GET', 'POST'])
@login_required
def application_readiness():
    user_id = get_authenticated_user_id()
    uid = str(user_id)
    profile = get_user_profile(user_id)
    db = get_db()
    active_role = _get_active_target_role(db, uid, profile)

    if request.method == 'POST':
        target_role = request.form.get('target_role', active_role['title']).strip()[:120]
        jd_text = request.form.get('job_description', '').strip()
        user_skills = profile['profile'].get('skills', []) + profile['resume_data'].get('skills_found', [])
        resume_skills = [str(s).lower() for s in user_skills]

        jd_lower = jd_text.lower()
        catalog_role = next(
            (r for r in ROLE_CATALOG.values() if target_role.lower() in r['title'].lower() or r['id'] in target_role.lower()),
            active_role
        )
        keywords = catalog_role['core_skills'] + catalog_role['bonus_skills']
        if jd_text:
            # Also pull common technical/domain tokens mentioned in the pasted JD
            extra_candidates = ['python', 'java', 'javascript', 'typescript', 'react', 'sql', 'aws', 'docker', 'git', 'api', 'figma', 'excel', 'tableau', 'node', 'html', 'css', 'testing', 'agile', 'communication', 'leadership']
            jd_hits = [c for c in extra_candidates if c in jd_lower]
            if jd_hits:
                keywords = list(dict.fromkeys([h.title() for h in jd_hits] + catalog_role['core_skills'][:4]))

        matched = []
        missing = []
        for kw in keywords:
            kl = kw.lower()
            tokens = [t for t in kl.replace('/', ' ').split() if len(t) > 1]
            if any(kl in rs or rs in kl or any(t in rs for t in tokens) for rs in resume_skills):
                matched.append(kw)
            else:
                missing.append(kw)

        ats_bonus = int((profile['resume_data'].get('ats_score') or 0) * 0.25)
        kw_score = int((len(matched) / max(1, len(keywords))) * 75)
        match_score = min(100, max(12, kw_score + ats_bonus))
        est_rate = min(92, max(15, int(match_score * 0.78)))

        if match_score >= 78:
            recommendation = 'Ready to apply — tailor your top 3 bullets to match this role and submit.'
        elif match_score >= 55:
            recommendation = 'Competitive with minor gaps — add 1 quick proof project and align missing keywords before applying to top picks.'
        else:
            recommendation = 'Build readiness first — close the top 2–3 missing requirements listed below before cold applying.'

        now = datetime.utcnow().isoformat()
        strengths = matched[:6]
        improvements = missing[:6]
        db.execute(
            '''INSERT INTO application_readiness
               (user_id, target_role, match_score, recommendation, strengths, improvement_areas, estimated_success_rate, analyzed_at, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            (uid, target_role, match_score, recommendation, json.dumps(strengths), json.dumps(improvements), est_rate, now, now)
        )
        db.commit()
        result = {
            'target_role': target_role,
            'match_score': match_score,
            'estimated_success_rate': est_rate,
            'recommendation': recommendation,
            'strengths': strengths,
            'improvement_areas': improvements,
        }
    else:
        row = db.execute(
            'SELECT * FROM application_readiness WHERE user_id = ? ORDER BY created_at DESC LIMIT 1',
            (uid,)
        ).fetchone()
        if row:
            result = dict(row)
            result['strengths'] = json.loads(row['strengths'] or '[]')
            result['improvement_areas'] = json.loads(row['improvement_areas'] or '[]')
        else:
            result = None

    return render_template(
        'features/application_readiness.html',
        profile=profile,
        active_role=active_role,
        roles=ROLE_CATALOG,
        result=result,
    )


@features_bp.route('')
@features_bp.route('/<feature>')
@login_required
def feature_redirect(feature=None):
    mapping = {
        'target-role': 'features.target_role',
        'skill-gap': 'features.skill_gap',
        'resume-health': 'features.resume_health',
        'career-confidence': 'features.career_confidence',
        'career-timeline': 'features.career_timeline',
        'weekly-checkin': 'features.weekly_checkin',
        'decision-support': 'features.decision_support',
        'application-readiness': 'features.application_readiness',
    }
    if feature in mapping:
        return redirect(url_for(mapping[feature]))
    return redirect(url_for('features.launch'))
