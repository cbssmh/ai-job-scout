import logging
from threading import Lock

from sqlalchemy.orm import Session

from app.agents.job_analyst import analyze_job_text
from app.db.schemas import RecommendationRequest
from app.domain.analysis_outcome import ANALYSIS_OUTCOME_DEGRADED_FALLBACK
from app.domain.recommendation_models import RecommendationContext
from app.recommendation.recommendation_builder import RecommendationBuilder
from app.repository.analysis_repository import AnalysisRepository
from app.repository.recommendation_repository import RecommendationRepository
from app.scoring.recommendation_scorer import RecommendationScorer

logger = logging.getLogger(__name__)
_analysis_execution_lock = Lock()

# One bad posting is skipped. This many failures in a row means something shared
# (database, configuration) is broken, so the batch stops.
MAX_CONSECUTIVE_FAILURES = 3


class AnalysisAlreadyRunningError(RuntimeError):
    pass


def analyze_all_jobs(db: Session, limit: int = 20):
    if not _analysis_execution_lock.acquire(blocking=False):
        raise AnalysisAlreadyRunningError(
            "Another analysis request already owns provider execution in this process."
        )

    try:
        return _analyze_all_jobs_locked(db, limit=limit)
    finally:
        _analysis_execution_lock.release()


def _analyze_all_jobs_locked(db: Session, limit: int):
    analysis_repository = AnalysisRepository(db)
    jobs = analysis_repository.get_jobs_without_analysis(limit=limit)

    completed = []
    degraded = []
    failed = []
    consecutive_failures = 0

    logger.info("analysis batch started selected_count=%s limit=%s", len(jobs), limit)

    for job in jobs:
        job_id = job.id
        job_title = job.title
        try:
            analyzed = analyze_job_text(job.description_raw, job.title)

            row = analysis_repository.save_analysis(job, analyzed)
            if row.analysis_outcome == ANALYSIS_OUTCOME_DEGRADED_FALLBACK:
                degraded.append(row)
            else:
                completed.append(row)
            consecutive_failures = 0
            logger.info("analysis succeeded job_id=%s title=%s", job.id, job.title)

        except Exception as e:
            db.rollback()
            failed.append(
                {
                    "job_id": job_id,
                    "title": job_title,
                    "error_type": type(e).__name__,
                    "retryable": True,
                }
            )
            logger.exception("analysis failed job_id=%s title=%s error=%s", job_id, job_title, repr(e))
            consecutive_failures += 1
            if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                logger.error(
                    "analysis batch aborted selected_count=%s success_count=%s failed_count=%s",
                    len(jobs),
                    len(completed) + len(degraded),
                    len(failed),
                )
                break

    if failed and (completed or degraded):
        status = "partial"
    elif failed:
        status = "failed"
    elif degraded:
        status = "degraded"
    else:
        status = "completed"

    remaining_count = analysis_repository.count_jobs_eligible_for_analysis()

    logger.info(
        "analysis batch finished selected_count=%s completed_count=%s degraded_count=%s failed_count=%s remaining_count=%s",
        len(jobs),
        len(completed),
        len(degraded),
        len(failed),
        remaining_count,
    )
    return {
        "status": status,
        "requested_limit": limit,
        "selected_count": len(jobs),
        "completed": completed,
        "degraded": degraded,
        "failed": failed,
        "remaining_count": remaining_count,
    }


def get_all_analysis(db: Session):
    analysis_repository = AnalysisRepository(db)
    return analysis_repository.get_all_analysis()


def get_recommendations(db: Session):
    default_request = RecommendationRequest(
        skills=["Python", "FastAPI", "Docker", "AWS"],
        preferred_countries=[],
        visa_needed=False,
    )
    return get_recommendations_by_profile(db, default_request)


def get_recommendations_by_profile(db: Session, request: RecommendationRequest):
    recommendation_repository = RecommendationRepository(db)
    scorer = RecommendationScorer()
    builder = RecommendationBuilder()

    # The submitted profile is personal, so it is not logged.
    logger.info("recommendation run started")

    rows = recommendation_repository.get_jobs_with_analysis()
    recommendations = []

    for job, analysis in rows:
        job_id, title, company = job.id, job.title, job.company
        try:
            context = RecommendationContext(
                job_id=job_id,
                title=title,
                company=company,
                location=job.location,
                role=analysis.role,
                tech_stack=analysis.tech_stack,
                language_requirement=analysis.language_requirement,
                visa_sponsorship=analysis.visa_sponsorship,
            )
            score = scorer.score(context, request)
            recommendation = builder.build(context, score)
        except Exception as e:
            # Keep the posting visible instead of failing the whole list.
            logger.error(
                "recommendation failed job_id=%s error_type=%s",
                job_id,
                type(e).__name__,
            )
            recommendation = builder.build_unscored(job_id, title, company)
        recommendations.append(recommendation)

    recommendations.sort(key=lambda x: x["match_score"], reverse=True)
    logger.info(
        "recommendation run finished analyzed_jobs=%s result_count=%s",
        len(rows),
        len(recommendations),
    )
    return recommendations
