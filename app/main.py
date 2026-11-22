from fastapi import FastAPI
from app.jobs.models import Job
from app.attempts.models import JobAttempt
from app.jobs.router import router as jobs_router

app=FastAPI(
    title="Tracepilot",
    description="Reliable AI JOB  & Incident Inestigation Platform",
    version="0.1.0"
)

app.include_router(jobs_router)