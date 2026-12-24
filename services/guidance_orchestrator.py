"""Guidance Orchestrator - Composes student profile, skill gaps, learning path, and action plan summaries."""
from services.student_profile_service import StudentProfileService
from services.skill_gap_analyzer import SkillGapAnalyzer
from services.learning_path_generator import LearningPathGenerator
from services.action_guidance_service import ActionGuidanceService


class GuidanceOrchestrator:
    """Orchestrates all guidance modules for a unified dashboard summary."""

    @staticmethod
    def get_guidance_summary(user_id):
        profile = StudentProfileService.get_profile(user_id)
        gaps = SkillGapAnalyzer.get_gap_analysis(user_id)
        if not gaps and profile:
            gaps = SkillGapAnalyzer.analyze_gaps(user_id, profile)

        learning_path = LearningPathGenerator.get_learning_path(user_id) or []
        if not learning_path and profile and gaps:
            learning_path = LearningPathGenerator.generate_learning_path(user_id, profile, gaps) or []

        plan = ActionGuidanceService.get_action_plan(user_id)
        if not plan and profile:
            plan = ActionGuidanceService.generate_action_plan(user_id, profile, gaps or {}, learning_path) or {'today': [], 'this_week': [], 'this_month': []}

        progress = LearningPathGenerator.get_learning_progress(user_id) or {'completed': 0, 'total': 0, 'percentage': 0}
        completeness = StudentProfileService.calculate_profile_completeness(user_id)

        core_gaps = (gaps or {}).get('core_gaps', [])
        supporting_gaps = (gaps or {}).get('supporting_gaps', [])

        return {
            'profile_completeness': completeness,
            'core_gap_count': len(core_gaps),
            'supporting_gap_count': len(supporting_gaps),
            'strengths_count': len((gaps or {}).get('strengths', [])),
            'learning_path_total': len(learning_path),
            'learning_path_completed': progress.get('completed', 0),
            'learning_progress_pct': progress.get('percentage', 0),
            'today_actions': (plan or {}).get('today', []),
            'week_actions': (plan or {}).get('this_week', []),
            'month_actions': (plan or {}).get('this_month', []),
            'gaps_summary': (gaps or {}).get('summary', 'Complete your profile to generate a personalized gap breakdown.'),
        }
