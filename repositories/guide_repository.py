"""SQL for guide_profiles and guide_tasks, plus the resume checks they read."""
import json

from database.db import get_db


def get_profile(uid):
    """The guide profile for a user, or None if Start was never saved."""
    row = get_db().execute(
        'SELECT role, skills, hours_per_week, updated_at FROM guide_profiles WHERE user_id = ?',
        (str(uid),)
    ).fetchone()
    if row is None:
        return None
    return {
        'role': row['role'],
        'skills': json.loads(row['skills'] or '[]'),
        'hours_per_week': row['hours_per_week'],
        'updated_at': row['updated_at'],
    }


def save_profile(uid, role, skills, hours_per_week, now):
    """Insert or update the guide profile for a user."""
    db = get_db()
    db.execute(
        '''INSERT INTO guide_profiles (user_id, role, skills, hours_per_week, updated_at)
           VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(user_id) DO UPDATE SET
               role = excluded.role,
               skills = excluded.skills,
               hours_per_week = excluded.hours_per_week,
               updated_at = excluded.updated_at''',
        (str(uid), role, json.dumps(list(skills)), int(hours_per_week), now)
    )
    db.commit()


def get_tasks(uid):
    """All tasks for a user, in the order they were created."""
    rows = get_db().execute(
        'SELECT code, skill, title, done, done_at FROM guide_tasks WHERE user_id = ? ORDER BY id ASC',
        (str(uid),)
    ).fetchall()
    return [
        {'code': r['code'], 'skill': r['skill'], 'title': r['title'],
         'done': bool(r['done']), 'done_at': r['done_at']}
        for r in rows
    ]


def insert_task_if_missing(uid, task, now):
    """Add a task. Does nothing if a task with the same code already exists."""
    db = get_db()
    db.execute(
        '''INSERT OR IGNORE INTO guide_tasks (user_id, code, skill, title, done)
           VALUES (?, ?, ?, ?, 0)''',
        (str(uid), task['code'], task['skill'], task['title'])
    )
    db.commit()


def delete_unfinished_except(uid, keep_codes):
    """Delete unfinished tasks whose code is not in keep_codes. Finished tasks are never deleted."""
    db = get_db()
    keep_codes = list(keep_codes)
    if keep_codes:
        placeholders = ','.join('?' for _ in keep_codes)
        db.execute(
            f'DELETE FROM guide_tasks WHERE user_id = ? AND done = 0 AND code NOT IN ({placeholders})',
            [str(uid), *keep_codes]
        )
    else:
        db.execute('DELETE FROM guide_tasks WHERE user_id = ? AND done = 0', (str(uid),))
    db.commit()


def set_task_done(uid, code, done, now):
    """Mark one task done or not done. Returns True if a task was found."""
    db = get_db()
    cur = db.execute(
        'UPDATE guide_tasks SET done = ?, done_at = ? WHERE user_id = ? AND code = ?',
        (1 if done else 0, now if done else None, str(uid), code)
    )
    db.commit()
    return cur.rowcount > 0


def get_latest_resume(uid):
    """The newest resume check for a user (text, score, cached parts), or None."""
    row = get_db().execute(
        '''SELECT resume_text, ats_score, score_parts_json, skills_found, target_role, created_at
           FROM quick_analyses
           WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT 1''',
        (str(uid),)
    ).fetchone()
    if row is None:
        return None
    parts = None
    if row['score_parts_json']:
        try:
            parts = json.loads(row['score_parts_json'])
        except Exception:
            parts = None
    skills = []
    if row['skills_found']:
        try:
            skills = json.loads(row['skills_found'])
        except Exception:
            skills = []
    return {
        'resume_text': row['resume_text'] or '',
        'ats_score': row['ats_score'] or 0,
        'score_parts': parts,
        'skills_found': skills,
        'target_role': row['target_role'] or '',
        'created_at': row['created_at'],
    }


def get_recent_scores(uid, limit=5):
    """The newest resume scores, newest first."""
    rows = get_db().execute(
        '''SELECT ats_score FROM quick_analyses
           WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT ?''',
        (str(uid), int(limit))
    ).fetchall()
    return [int(r['ats_score'] or 0) for r in rows]
