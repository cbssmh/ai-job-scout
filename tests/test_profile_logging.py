import logging

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.database import Base
from app.db.schemas import RecommendationRequest
from app.services.recommend_service import get_recommendations_by_profile


def test_submitted_profile_is_not_logged(caplog):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    request = RecommendationRequest(
        skills=["SecretSkill"],
        preferred_countries=["SecretCountry"],
        visa_needed=True,
    )

    with sessionmaker(bind=engine)() as db, caplog.at_level(logging.DEBUG):
        get_recommendations_by_profile(db, request)

    assert "recommendation run started" in caplog.text
    assert "Secret" not in caplog.text
    assert "visa_needed" not in caplog.text
