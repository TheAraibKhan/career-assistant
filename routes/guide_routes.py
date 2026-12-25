"""Career guide pages: Gaps and Plan (Section C addresses /app/gaps and /app/plan)."""
from flask import Blueprint, render_template, request, redirect, url_for, flash

from services.auth_service import login_required, get_authenticated_user_id
from services import plan_service

guide_bp = Blueprint('guide', __name__)


@guide_bp.route('/app/gaps', methods=['GET'])
@login_required
def gaps():
    uid = str(get_authenticated_user_id())
    # Visiting this page creates the tasks for the current gaps.
    plan_service.sync_tasks(uid, create=True)
    snap = plan_service.snapshot(uid)
    return render_template('guide/gaps.html', snap=snap)


@guide_bp.route('/app/plan', methods=['GET'])
@login_required
def plan():
    uid = str(get_authenticated_user_id())
    snap = plan_service.snapshot(uid)
    return render_template('guide/plan.html', snap=snap)


@guide_bp.route('/app/plan/tasks/<task_code>/toggle', methods=['POST'])
@login_required
def toggle_task(task_code):
    uid = str(get_authenticated_user_id())
    done = request.form.get('done') == '1'
    if not plan_service.set_task_done(uid, task_code, done):
        flash('That task was not found.')
    return redirect(url_for('guide.plan'))
