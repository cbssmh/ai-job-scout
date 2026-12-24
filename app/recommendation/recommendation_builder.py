from app.domain.recommendation_models import RecommendationContext, ScoreBreakdown


class RecommendationBuilder:
    def build(
        self,
        context: RecommendationContext,
        score: ScoreBreakdown,
    ) -> dict:
        return {
            "job_id": context.job_id,
            "title": context.title,
            "company": context.company,
            "role": context.role,
            "tech_stack": context.tech_stack,
            "skill_score": score.skill_score,
            "similarity_score": None,
            "language_bonus": score.language_bonus,
            "visa_bonus": score.visa_bonus,
            "location_bonus": score.location_bonus,
            "match_score": score.match_score,
            "visa_sponsorship": context.visa_sponsorship,
            "reason": "; ".join(score.reason_parts),
        }

    def build_unscored(self, job_id: int, title: str, company: str) -> dict:
        return {
            "job_id": job_id,
            "title": title,
            "company": company,
            "role": None,
            "tech_stack": None,
            "skill_score": 0,
            "similarity_score": None,
            "language_bonus": 0,
            "visa_bonus": 0,
            "location_bonus": 0,
            "match_score": 0,
            "visa_sponsorship": None,
            "reason": "판정 실패: 확인 필요",
        }
