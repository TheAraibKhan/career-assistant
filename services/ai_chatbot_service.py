"""Grounded career advisor chatbot service using the user's real workspace & guidance data."""
import json
from datetime import datetime
from database.models import insert_chat_message, get_chat_history
from database.db import get_db


class CareerChatbot:
    """Context-aware career advisor that uses stored profile, resume, and skill gap facts."""

    def __init__(self, user_id=None, session_id=None):
        self.user_id = user_id
        self.session_id = session_id or f"sess_{user_id or 'guest'}"

    def load_user_workspace_context(self):
        """Pull real user facts from SQLite so answers reflect actual progress."""
        if not self.user_id:
            return {}
        uid = str(self.user_id)
        ctx = {
            'skills': [],
            'interests': [],
            'goals': [],
            'phase': '',
            'ats_score': None,
            'priority_gaps': [],
            'readiness': 0,
            'tasks_completed': 0,
            'target_role': '',
        }
        try:
            db = get_db()
            up = db.execute(
                'SELECT skills, interests, phase, goals FROM user_profiles WHERE user_id = ?',
                (uid,)
            ).fetchone()
            if up:
                ctx['skills'] = json.loads(up['skills'] or '[]')
                ctx['interests'] = json.loads(up['interests'] or '[]')
                ctx['phase'] = up['phase'] or ''
                ctx['goals'] = json.loads(up['goals'] or '[]')

            qa = db.execute(
                'SELECT ats_score, target_role, skills_found FROM quick_analyses WHERE user_id = ? ORDER BY created_at DESC LIMIT 1',
                (uid,)
            ).fetchone()
            if qa:
                ctx['ats_score'] = qa['ats_score']
                ctx['target_role'] = qa['target_role'] or ''
                if not ctx['skills'] and qa['skills_found']:
                    ctx['skills'] = json.loads(qa['skills_found'] or '[]')

            sg = db.execute(
                'SELECT priority_gaps FROM skill_gap_analysis WHERE user_id = ?',
                (uid,)
            ).fetchone()
            if sg and sg['priority_gaps']:
                from services.skill_gap_analyzer import normalize_priority_gaps
                norm = normalize_priority_gaps(sg['priority_gaps'])
                ctx['priority_gaps'] = [g.get('skill', '') for g in norm.get('core_gaps', [])[:5] if g.get('skill')]

            st = db.execute(
                'SELECT career_readiness, tasks_completed FROM user_stats WHERE user_id = ?',
                (uid,)
            ).fetchone()
            if st:
                ctx['readiness'] = st['career_readiness'] or 0
                ctx['tasks_completed'] = st['tasks_completed'] or 0
        except Exception:
            pass
        return ctx

    def generate_response(self, user_message, user_context=None):
        if not user_message or len(user_message.strip()) < 2:
            return {'response': 'Ask a specific question about your target role, resume score, skill gaps, or interview prep.', 'success': True}
        if not any(c.isalpha() for c in user_message):
            return {'response': 'Please write a question using words — for example, "What skills am I missing for backend engineering?"', 'success': True}

        db_ctx = self.load_user_workspace_context()
        merged = dict(db_ctx)
        if user_context:
            for k, v in user_context.items():
                if v:
                    merged[k] = v
        return self._get_response(user_message, merged)

    def _profile_line(self, ctx):
        bits = []
        if ctx.get('target_role'):
            bits.append(f"Target role: {ctx['target_role']}")
        elif ctx.get('interests'):
            bits.append(f"Focus area: {', '.join(ctx['interests'][:2])}")
        if ctx.get('skills'):
            bits.append(f"Recorded skills: {', '.join(ctx['skills'][:6])}")
        if ctx.get('ats_score') is not None:
            bits.append(f"Latest ATS score: {ctx['ats_score']}/100")
        if ctx.get('priority_gaps'):
            bits.append(f"Priority gaps: {', '.join(ctx['priority_gaps'][:4])}")
        return ' | '.join(bits) if bits else ''

    def _get_response(self, user_message, ctx):
        msg = user_message.lower()
        skills = ctx.get('skills') or []
        gaps = ctx.get('priority_gaps') or []
        ats = ctx.get('ats_score')
        target = ctx.get('target_role') or (ctx.get('interests')[0] if ctx.get('interests') else '')
        profile_line = self._profile_line(ctx)

        if any(w in msg for w in ['resume', 'ats', 'cv', 'bullet', 'formatting']):
            return self._resume_reply(ats, skills, gaps, profile_line)
        if any(w in msg for w in ['gap', 'missing', 'skill', 'learn', 'study', 'roadmap', 'prepare', 'readiness']):
            return self._skills_reply(skills, gaps, target, ctx.get('readiness', 0), profile_line)
        if any(w in msg for w in ['project', 'portfolio', 'build']):
            return self._projects_reply(target, skills, gaps, profile_line)
        if any(w in msg for w in ['interview', 'question', 'hiring', 'round', 'star']):
            return self._interview_reply(target, skills)
        if any(w in msg for w in ['switch', 'change', 'transition', 'pivot', 'career']):
            return self._career_reply(target, skills, gaps, profile_line)
        if any(w in msg for w in ['salary', 'pay', 'compensation', 'negotiate']):
            return self._salary_reply(target)
        return self._general_reply(profile_line, skills, gaps, ats)

    def _resume_reply(self, ats, skills, gaps, profile_line):
        intro = f"From your workspace ({profile_line}):\n\n" if profile_line else ""
        if ats is not None:
            if ats < 65:
                status = f"Your latest ATS score is {ats}/100, which indicates your resume may get filtered out before a recruiter reads it."
            elif ats < 82:
                status = f"Your latest ATS score is {ats}/100 — solid foundation, with clear room to improve keyword match and quantified impact."
            else:
                status = f"Your latest ATS score is {ats}/100 — your structure parses cleanly. Focus next on tailoring bullets to each job description."
        else:
            status = "You haven't run an ATS check in Resume Lab yet. Upload your resume there to get an exact score and section-by-section feedback."

        gap_hint = f"\n- Include verified keywords for your top gaps ({', '.join(gaps[:3])}) once you've practiced them in projects." if gaps else ""
        return {
            'response': (
                f"{intro}{status}\n\n"
                "Concrete steps to strengthen your resume:\n"
                "1. Keep a clean single-column layout with standard headings (Experience, Projects, Education, Skills).\n"
                "2. Rewrite passive bullets into impact statements: [Action verb] + [What you built] + [Measured result].\n"
                f"3. List specific tools you can defend in an interview ({', '.join(skills[:5]) if skills else 'languages, frameworks, databases, Git'})."
                f"{gap_hint}\n\n"
                "Open **Resume Lab** (`/app/resume-lab`) to run a live check or **Resume Builder** (`/app/resume-builder`) to export an ATS-clean PDF."
            ),
            'success': True
        }

    def _skills_reply(self, skills, gaps, target, readiness, profile_line):
        intro = f"Based on your current profile ({profile_line}):\n\n" if profile_line else ""
        if gaps:
            gap_block = "Your highest-priority skill gaps right now are:\n" + "\n".join(
                f"- **{g}**: build one small, deployable exercise demonstrating real usage." for g in gaps[:4]
            )
        else:
            gap_block = "Complete your profile or run a career assessment so we can map your exact skill gaps against your target role."

        current_block = f"\n\nYou already have: {', '.join(skills[:6])}." if skills else ""
        return {
            'response': (
                f"{intro}{gap_block}{current_block}\n\n"
                "Recommended sequence:\n"
                "1. Pick the single highest-leverage gap for your target role and spend 2 weeks building a focused mini-project.\n"
                "2. Record the project on GitHub with a clear README (problem, architecture, setup, results).\n"
                "3. Check off completed steps in your Roadmap (`/app/roadmap`) and Action Plan (`/guidance/actions`) to raise your readiness score."
            ),
            'success': True
        }

    def _projects_reply(self, target, skills, gaps, profile_line):
        techs = ', '.join(skills[:4]) if skills else 'Python or JavaScript, SQL, and Git'
        focus = target or 'full-stack / software engineering'
        gap_proj = f"\n- **Gap-closer project**: incorporate {gaps[0]} directly so you turn a missing skill into resume proof." if gaps else ""
        return {
            'response': (
                f"Employers hiring for {focus} look for 2–3 finished, verifiable projects rather than tutorial clones.\n\n"
                f"Recommended stack from your profile: **{techs}**.\n\n"
                "Three practical projects that stand out:\n"
                "1. **End-to-end CRUD app with authentication & tests** — shows database design, clean API structure, and edge-case handling.\n"
                "2. **Data pipeline or automation tool** — collects, transforms, and visualizes a real public dataset with clear documentation.\n"
                f"3. **Open-source contribution or technical write-up** — proves you can read unfamiliar codebases and communicate trade-offs.{gap_proj}\n\n"
                "Track your milestones under **Projects** (`/app/projects`)."
            ),
            'success': True
        }

    def _interview_reply(self, target, skills):
        focus = target or 'your target role'
        return {
            'response': (
                f"Here is a focused interview preparation plan for {focus}:\n\n"
                "1. **Resume walkthrough (3 min)**: Be ready to explain every bullet on your resume — the constraint, your decision, and the outcome.\n"
                f"2. **Core technical depth**: Review fundamentals in your strongest tools ({', '.join(skills[:4]) if skills else 'data structures, APIs, SQL, debugging'}).\n"
                "3. **Behavioral stories (STAR)**: Prepare 4 concise stories covering a bug you resolved, a trade-off you made, a disagreement you navigated, and something you built from scratch.\n"
                "4. **Questions for the interviewer**: Ask how the team measures success in the first 90 days and what engineering or delivery bottlenecks exist today."
            ),
            'success': True
        }

    def _career_reply(self, target, skills, gaps, profile_line):
        intro = f"Context from your profile: {profile_line}\n\n" if profile_line else ""
        return {
            'response': (
                f"{intro}To make steady progress toward {target or 'your next role'}:\n\n"
                "- **Pick one concrete lane** for the next 90 days instead of splitting attention across five tracks.\n"
                "- **Close the highest-priority gaps first**" + (f" (currently: {', '.join(gaps[:3])})." if gaps else " by comparing real job descriptions against your skills.") + "\n"
                "- **Ship visible proof**: one polished project + an ATS-verified resume + targeted applications.\n\n"
                "Use the **Career Guidance** hub (`/guidance`) to follow a step-by-step learning path and weekly action plan."
            ),
            'success': True
        }

    def _salary_reply(self, target):
        role = target or 'technology roles'
        return {
            'response': (
                f"Compensation for {role} depends heavily on city/country, company stage, verified skills, and years of delivery experience.\n\n"
                "How to benchmark and negotiate effectively:\n"
                "1. Check live levels.fyi, Glassdoor, AmbitionBox (for India), and recent job postings in your target city and company tier.\n"
                "2. Anchor your expectations to **verified proof of skills** — candidates with deployed projects and clear impact metrics consistently negotiate higher bands.\n"
                "3. Ask for the role's budgeted range early in the first recruiter screen so neither side wastes time."
            ),
            'success': True
        }

    def _general_reply(self, profile_line, skills, gaps, ats):
        ctx_summary = f"Here is what I see in your workspace: {profile_line}\n\n" if profile_line else ""
        return {
            'response': (
                f"{ctx_summary}I can give specific, practical advice grounded in your career profile. Ask me about:\n"
                "- **Resume & ATS**: \"How can I improve my ATS score?\"\n"
                "- **Skill gaps**: \"What skills am I missing for my target role?\"\n"
                "- **Projects**: \"What portfolio projects should I build?\"\n"
                "- **Interviews**: \"How should I prepare for technical and behavioral rounds?\"\n"
                "- **Roadmap**: \"What should I focus on this week?\""
            ),
            'success': True
        }

    def save_message(self, user_message, bot_response):
        if self.user_id and self.session_id:
            try:
                insert_chat_message(
                    user_id=str(self.user_id),
                    session_id=str(self.session_id),
                    message=user_message,
                    response=bot_response,
                    context=None
                )
            except Exception:
                pass

    def get_conversation_history(self, limit=15):
        if self.user_id and self.session_id:
            try:
                return get_chat_history(str(self.user_id), str(self.session_id), limit=limit)
            except Exception:
                return []
        return []
