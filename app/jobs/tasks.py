
import uuid
from datetime import datetime, timezone, timedelta
from threading import Thread, Event

from sqlalchemy import select, update

from app.celery_app import celery_app, get_worker_id
from app.database.connection import SessionLocal
from app.jobs.models import Job
from app.jobs.enum import Jobstatus
from app.attempts.models import JobAttempt
from app.attempts.enum import AttemptStatus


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


def renew_lease(job_id, worker_id, fencing_token):
    db = SessionLocal()

    try:
        now = datetime.now(timezone.utc)

        statement = (
            update(Job)
            .where(
                Job.id == job_id,
                Job.worker_id == worker_id,
                Job.fencing_token == fencing_token,
                Job.status == Jobstatus.PROCESSING,
                Job.lease_expires_at > now
            )
            .values(
                last_heartbeat_at=now,
                lease_expires_at=now + timedelta(seconds=30)
            )
        )

        result = db.execute(statement)
        db.commit()

        return result.rowcount == 1

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def heartbeat_loop(
    job_id,
    worker_id,
    fencing_token,
    stop_event,
    ownership_lost
):
    while not stop_event.wait(10):
        try:
            renewed = renew_lease(
                job_id=job_id,
                worker_id=worker_id,
                fencing_token=fencing_token
            )

            if not renewed:
                ownership_lost.set()
                print(f"Lost ownership of job {job_id}")
                return

            print(f"Heartbeat renewed for job {job_id}")

        except Exception as exc:
            ownership_lost.set()
            print(f"Heartbeat failed for job {job_id}: {exc}")
            return


@celery_app.task
def process_job(job_id: str):
    print(f"TracePilot Job ID received: {job_id}")

    worker_id = get_worker_id()

    if worker_id is None:
        raise RuntimeError("Worker ID has not been initialized")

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

        now = datetime.now(timezone.utc)

        # Phase 1: Decide whether this job can be claimed or recovered.

        if job.status == Jobstatus.PENDING:
            pass

        elif (
            job.status == Jobstatus.PROCESSING
            and job.lease_expires_at is not None
            and job.lease_expires_at <= now
        ):
            # Recover the previous RUNNING attempt.

            previous_worker_condition = (
                JobAttempt.worker_id.is_(None)
                if job.worker_id is None
                else JobAttempt.worker_id == job.worker_id
            )

            previous_attempt = db.execute(
                update(JobAttempt)
                .where(
                    JobAttempt.job_id == job.id,
                    JobAttempt.attempt_number == job.attempt_count,
                    previous_worker_condition,
                    JobAttempt.fencing_token == job.fencing_token,
                    JobAttempt.status == AttemptStatus.RUNNING
                )
                .values(
                    status=AttemptStatus.FAILED,
                    error_message="Worker lease expired; job recovered.",
                    completed_at=now
                )
            )

            if previous_attempt.rowcount != 1:
                raise RuntimeError(
                    "Previous attempt could not be recovered."
                )

            print(f"Expired job {job_uuid} recovered.")

        else:
            return f"Job cannot be processed. Current status: {job.status}"

        # Phase 2: Claim the job with a new attempt and fencing token.

        attempt_number = job.attempt_count + 1

        job.status = Jobstatus.PROCESSING
        job.attempt_count = attempt_number
        job.worker_id = worker_id
        job.fencing_token += 1
        job.last_heartbeat_at = now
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
        fencing_token = job.fencing_token

        print(f"Job {job_uuid} claimed successfully.")
        print(f"Attempt number: {attempt_number}")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()

    # Phase 3: Start heartbeat after claiming the job.

    stop_event = Event()
    ownership_lost = Event()

    heartbeat_thread = Thread(
        target=heartbeat_loop,
        args=(
            job_uuid,
            worker_id,
            fencing_token,
            stop_event,
            ownership_lost
        ),
        daemon=True
    )

    heartbeat_thread.start()

    # Phase 4: Execute work outside the database transaction.

    try:
        result = execute_job(input_data)

    except Exception as exc:

        stop_event.set()
        heartbeat_thread.join()

        if ownership_lost.is_set():
            print(f"Worker lost ownership of job {job_uuid}")
            raise

        # Phase 5: Save failure information.

        db = SessionLocal()

        try:
            now = datetime.now(timezone.utc)

            statement = (
                update(Job)
                .where(
                    Job.id == job_uuid,
                    Job.worker_id == worker_id,
                    Job.fencing_token == fencing_token,
                    Job.status == Jobstatus.PROCESSING,
                    Job.lease_expires_at > now
                )
                .values(
                    status=Jobstatus.FAILED,
                    worker_id=None,
                    lease_expires_at=None,
                    last_heartbeat_at=None
                )
            )

            update_result = db.execute(statement)

            if update_result.rowcount != 1:
                raise RuntimeError(
                    "Worker lost ownership. Cannot save failure."
                )

            attempt_statement = (
                update(JobAttempt)
                .where(
                    JobAttempt.id == current_attempt_id,
                    JobAttempt.job_id == job_uuid,
                    JobAttempt.worker_id == worker_id,
                    JobAttempt.fencing_token == fencing_token,
                    JobAttempt.status == AttemptStatus.RUNNING
                )
                .values(
                    status=AttemptStatus.FAILED,
                    error_message=str(exc),
                    completed_at=now
                )
            )

            attempt_result = db.execute(attempt_statement)

            if attempt_result.rowcount != 1:
                raise RuntimeError(
                    "Attempt could not be updated. Rolling back."
                )

            db.commit()

        except Exception:
            db.rollback()
            raise

        finally:
            db.close()

        raise

    finally:
        stop_event.set()
        heartbeat_thread.join()

    # Phase 6: Check ownership before saving the result.

    if ownership_lost.is_set():
        print(f"Worker lost ownership of job {job_uuid}")
        return "Job ownership lost"

    # Phase 7: Save successful result.

    db = SessionLocal()

    try:
        now = datetime.now(timezone.utc)

        statement = (
            update(Job)
            .where(
                Job.id == job_uuid,
                Job.worker_id == worker_id,
                Job.fencing_token == fencing_token,
                Job.status == Jobstatus.PROCESSING,
                Job.lease_expires_at > now
            )
            .values(
                status=Jobstatus.COMPLETED,
                result=result,
                worker_id=None,
                lease_expires_at=None,
                last_heartbeat_at=None
            )
        )

        update_result = db.execute(statement)

        if update_result.rowcount != 1:
            raise RuntimeError(
                "Worker lost ownership. Cannot save result."
            )

        attempt_statement = (
            update(JobAttempt)
            .where(
                JobAttempt.id == current_attempt_id,
                JobAttempt.job_id == job_uuid,
                JobAttempt.worker_id == worker_id,
                JobAttempt.fencing_token == fencing_token,
                JobAttempt.status == AttemptStatus.RUNNING
            )
            .values(
                status=AttemptStatus.SUCCEEDED,
                completed_at=now
            )
        )

        attempt_result = db.execute(attempt_statement)

        if attempt_result.rowcount != 1:
            raise RuntimeError(
                "Attempt could not be updated. Rolling back."
            )

        db.commit()

        print(f"Job {job_uuid} completed successfully.")

        return result

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()
