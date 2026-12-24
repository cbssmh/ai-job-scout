from app.logging_config import configure_logging

configure_logging()

from app.telemetry import configure_telemetry

configure_telemetry()

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.db.database import Base, engine
from app.llm.client import get_llm_client_config
from app.api.routes_check import router as check_router
from app.api.routes_health import router as health_router
from app.api.routes_jobs import router as jobs_router
from app.api.routes_recommend import router as analysis_router
from app.api.routes_recommendations import router as recommendations_router

Base.metadata.create_all(bind=engine)

if settings.provider_analysis_enabled:
    try:
        get_llm_client_config()
    except ValueError as e:
        logging.getLogger(__name__).error("LLM provider configuration invalid: %s", e)

app = FastAPI(title="AI Job Scout Agent")

app.include_router(health_router)
app.include_router(check_router)
app.include_router(jobs_router)
app.include_router(analysis_router)
app.include_router(recommendations_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def root():
    return {"message": "AI Job Scout Agent is running"}
