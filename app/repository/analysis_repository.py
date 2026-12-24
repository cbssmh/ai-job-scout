from datetime import datetime

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.db.models import Job, JobAnalysis
from app.domain.analysis_outcome import FALLBACK_SUMMARY_PREFIX
from app.domain.job_lifecycle import JOB_STATUS_ACTIVE, JOB_STATUS_UPDATED

ANALYSIS_FIELDS = (
    "role",
    "tech_stack",
    "experience_level",
    "language_requirement",
    "visa_sponsorship",
    "summary",
)


class AnalysisRepository:
    def __init__(self, db: Session):
        self.db = db

    def _jobs_eligible_for_analysis_query(self):
        return (
            self.db.query(Job)
            .outerjoin(JobAnalysis, Job.id == JobAnalysis.job_id)
            .filter(
                Job.status.in_([JOB_STATUS_ACTIVE, JOB_STATUS_UPDATED]),
                or_(
                    JobAnalysis.id.is_(None),
                    Job.status == JOB_STATUS_UPDATED,
                    Job.last_analyzed_at.is_(None),
                    JobAnalysis.summary.like(f"{FALLBACK_SUMMARY_PREFIX}%"),
                ),
            )
        )

    def get_jobs_without_analysis(self, limit: int = 20) -> list[Job]:
        return self._jobs_eligible_for_analysis_query().order_by(Job.id).limit(limit).all()

    def count_jobs_eligible_for_analysis(self) -> int:
        return self._jobs_eligible_for_analysis_query().count()

    def save_analysis(self, job: Job, analyzed: dict) -> JobAnalysis:
        existing = (
            self.db.query(JobAnalysis)
            .filter(JobAnalysis.job_id == job.id)
            .first()
        )
        if existing is not None:
            self.db.delete(existing)
            self.db.flush()

        values = {
            field: None if analyzed.get(field) is None else str(analyzed[field])
            for field in ANALYSIS_FIELDS
        }
        row = JobAnalysis(job_id=job.id, **values)

        self.db.add(row)
        job.last_analyzed_at = datetime.utcnow()
        if job.status == JOB_STATUS_UPDATED:
            job.status = JOB_STATUS_ACTIVE

        self.db.commit()
        self.db.refresh(row)
        self.db.refresh(job)
        return row

    def get_all_analysis(self) -> list[JobAnalysis]:
        return self.db.query(JobAnalysis).order_by(JobAnalysis.created_at.desc()).all()
