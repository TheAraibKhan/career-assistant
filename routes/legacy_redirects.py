"""Old addresses that now point to the four-stage guide (Section C).

Every old address returns a permanent redirect (308), so a POST keeps its method.
Addresses that are not listed here (for example /pricing or /contact) return the 404 page.
"""
from flask import Blueprint, redirect, url_for

legacy_bp = Blueprint('legacy', __name__)


def _to(endpoint):
    """Make a view that redirects to one endpoint, keeping the request method."""
    def view():
        return redirect(url_for(endpoint), code=308)
    return view


REDIRECTS = [
    # Profile setup
    (['/app/onboarding', '/guidance/onboarding'], 'career_ai.onboarding'),
    # Plan
    (['/app/roadmap', '/app/journey', '/app/projects', '/guidance/learning-path',
      '/guidance/actions', '/features/career-timeline'], 'guide.plan'),
    # Gaps
    (['/features/skill-gap', '/features/target-role', '/guidance/skill-gaps'], 'guide.gaps'),
    # Resume check
    (['/features/resume-health', '/features/application-readiness',
      '/guidance/resume-evolution'], 'career_ai.resume_lab'),
    # Home
    (['/app/insights', '/features/weekly-checkin', '/features/decision-support',
      '/features/career-confidence', '/guidance', '/guidance/'], 'career_ai.dashboard'),
]

for _paths, _endpoint in REDIRECTS:
    for _index, _path in enumerate(_paths):
        legacy_bp.add_url_rule(
            _path,
            endpoint=f'old_{_endpoint.replace(".", "_")}_{_index}',
            view_func=_to(_endpoint),
            methods=['GET', 'POST'],
        )
