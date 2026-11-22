from app.jobs.models import Job
from app.jobs.schemas import JObCreate
from sqlalchemy.orm import Session
import uuid
from fastapi import HTTPException
from sqlalchemy.orm import Session

def create_job(db:Session,job_data:JObCreate):
    job=Job(
        input_data=job_data.input_data
    )

    try:
        db.add(job)
        db.commit()
        db.refresh(job)

        return job

    except Exception:
        db.rollback()
        raise


def get_job(db:Session,job_id:uuid.UUID):
    job=db.get(Job,job_id)
    if job is None:
        raise HTTPException(status_code=404,detail="Job not found")

    return job