
import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from app.celery_app import celery_app, get_worker_id
from app.database.connection import SessionLocal
from app.jobs.models import Job
from app.jobs.enum import Jobstatus
from app.attempts.models import JobAttempt
from app.attempts.enum import AttemptStatus
from datetime import datetime, timezone, timedelta


def execute_job(input_data: dict) -> dict:
    """
    Temporary processor to test job execution.
    """

    text = input_data.get("text")

    if not isinstance(text, str):
        raise ValueError("input_data must contain a text field")

    return {
        "processed_text": text.upper()
    }



@celery_app.task
def process_job(job_id: str):
    worker_id=get_worker_id()

    if worker_id is None:
        raise RuntimeError("Worker ID has not been initilaized")
    
    db = SessionLocal()

    try:
        job_uuid = uuid.UUID(job_id)

        job = db.execute(
            select(Job)
            .where(Job.id == job_uuid)
            .with_for_update()
        ).scalar_one_or_none()

        if job is None:
            return "Job not found"

        if job.status != Jobstatus.PENDING:
            return f"Job cannot be processed. Current status: {job.status}"

        attempt_number = job.attempt_count + 1

        job.status = Jobstatus.PROCESSING
        job.attempt_count = attempt_number

        now=datetime.now(timezone.utc)
        job.worker_id=worker_id
        job.fencing_token +=1
        job.last_heartbeat_at=now
        job.lease_expires_at = now + timedelta(seconds=30)

        attempt = JobAttempt(
            job_id=job.id,
            attempt_number=attempt_number,
            status=AttemptStatus.RUNNING,
            worker_id=worker_id,
            fencing_token=job.fencing_token

        )

        db.add(attempt)
        db.commit()

        current_attempt_id = attempt.id
        input_data = job.input_data

        print(f"Job {job_uuid} claimed successfully.")
        print(f"Attempt number: {attempt_number}")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()

    # Phase 2: Execute the actual work outside the transaction.
    try:
        result = execute_job(input_data)

    except Exception as exc:
        # Phase 3: Save failure information.
        db = SessionLocal()

        try:
            attempt = db.get(JobAttempt, current_attempt_id)
            job = db.get(Job, job_uuid)

            if attempt is not None:
                attempt.status = AttemptStatus.FAILED
                attempt.error_message = str(exc)
                attempt.completed_at = datetime.now(timezone.utc)

            if job is not None:
                job.status = Jobstatus.FAILED

            db.commit()

        except Exception:
            db.rollback()
            raise

        finally:
            db.close()

        raise

    # Phase 4: Save successful result.
    db = SessionLocal()

    try:
        attempt = db.get(JobAttempt, current_attempt_id)
        job = db.get(Job, job_uuid)

        if attempt is None or job is None:
            raise RuntimeError("Job or attempt record not found")

        attempt.status = AttemptStatus.SUCCEEDED
        attempt.completed_at = datetime.now(timezone.utc)

        job.status = Jobstatus.COMPLETED
        job.result = result

        db.commit()

        print(f"Job {job_uuid} completed successfully.")

        return result

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()
