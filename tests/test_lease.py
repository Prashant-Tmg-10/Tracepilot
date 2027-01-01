from datetime import datetime, timezone, timedelta
import uuid

from app.jobs.models import Job
from app.jobs.enum import Jobstatus
from app.jobs.tasks import renew_lease
from app.attempts.models import JobAttempt
from app.attempts.enum import AttemptStatus
from app.jobs.tasks import process_job
import app.jobs.tasks as tasks


def test_worker_can_renew_valid_lease(db_session, configure_test_session):
    now = datetime.now(timezone.utc)
    worker_id = uuid.uuid4()

    job = Job(
        input_data={"text": "Test lease renewal"},
        status=Jobstatus.PROCESSING,
        worker_id=worker_id,
        fencing_token=1,
        last_heartbeat_at=now - timedelta(seconds=10),
        lease_expires_at=now + timedelta(seconds=20)
    )

    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)

    job_id = job.id
    old_lease_expiration = job.lease_expires_at

    result = renew_lease(
        job_id=job_id,
        worker_id=worker_id,
        fencing_token=1
    )

    db_session.refresh(job)

    assert result is True
    assert job.lease_expires_at > old_lease_expiration
    assert job.last_heartbeat_at > now - timedelta(seconds=10)


def test_worker_cannot_renew_expired_lease(db_session, configure_test_session):
    now = datetime.now(timezone.utc)
    worker_id = uuid.uuid4()

    job = Job(
        input_data={"text": "Expired lease test"},
        status=Jobstatus.PROCESSING,
        worker_id=worker_id,
        fencing_token=1,
        last_heartbeat_at=now - timedelta(seconds=40),
        lease_expires_at=now - timedelta(seconds=5)
    )

    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)

    result = renew_lease(
        job_id=job.id,
        worker_id=worker_id,
        fencing_token=1
    )

    assert result is False



def test_old_worker_cannot_renew_with_stale_token(
    db_session,
    configure_test_session
):
    now = datetime.now(timezone.utc)

    old_worker_id = uuid.uuid4()
    new_worker_id = uuid.uuid4()

    job = Job(
        input_data={"text": "Stale token test"},
        status=Jobstatus.PROCESSING,
        worker_id=new_worker_id,
        fencing_token=2,
        last_heartbeat_at=now,
        lease_expires_at=now + timedelta(seconds=20)
    )

    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)

    result = renew_lease(
        job_id=job.id,
        worker_id=old_worker_id,
        fencing_token=1
    )

    assert result is False


def test_expired_job_can_be_recovered(
    db_session,
    configure_test_session,
    monkeypatch
):
    now = datetime.now(timezone.utc)

    old_worker_id = uuid.uuid4()
    new_worker_id = uuid.uuid4()

    job = Job(
        input_data={"text": "Recover me"},
        status=Jobstatus.PROCESSING,
        attempt_count=1,
        worker_id=old_worker_id,
        fencing_token=1,
        last_heartbeat_at=now - timedelta(seconds=40),
        lease_expires_at=now - timedelta(seconds=10)
    )

    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)
    '''print("JOB STATUS:", job.status)
    print("LEASE EXPIRATION:", job.lease_expires_at)
    print("CURRENT TIME:", datetime.now(timezone.utc))
    print(

        "IS EXPIRED:",
        job.lease_expires_at <= datetime.now(timezone.utc)
        if job.lease_expires_at is not None
        else "LEASE IS NONE"
    )'''




    old_attempt = JobAttempt(
        job_id=job.id,
        attempt_number=1,
        status=AttemptStatus.RUNNING,
        worker_id=old_worker_id,
        fencing_token=1
    )

    db_session.add(old_attempt)
    db_session.commit()

    monkeypatch.setattr(
        tasks,
        "get_worker_id",
        lambda: new_worker_id
    )

    result = process_job.run(str(job.id))
    #print("RECOVERY TEST RESULT:", result)

    db_session.expire_all()

    recovered_job = db_session.get(Job, job.id)

    attempts = (
        db_session.query(JobAttempt)
        .filter(JobAttempt.job_id == job.id)
        .order_by(JobAttempt.attempt_number)
        .all()
    )

    assert result == {"processed_text": "RECOVER ME"}, f"Actual result: {result}"

    

    assert recovered_job.status == Jobstatus.COMPLETED
    assert recovered_job.attempt_count == 2
    assert recovered_job.fencing_token == 2

    assert attempts[0].status == AttemptStatus.FAILED
    assert attempts[0].fencing_token == 1

    assert attempts[1].status == AttemptStatus.SUCCEEDED
    assert attempts[1].fencing_token == 2
    assert attempts[1].worker_id == new_worker_id


def test_job_with_valid_lease_cannot_be_recovered(
    db_session,
    configure_test_session,
    monkeypatch
):
    now = datetime.now(timezone.utc)

    worker_id = uuid.uuid4()
    another_worker_id = uuid.uuid4()

    job = Job(
        input_data={"text": "Still processing"},
        status=Jobstatus.PROCESSING,
        attempt_count=1,
        worker_id=worker_id,
        fencing_token=1,
        last_heartbeat_at=now,
        lease_expires_at=now + timedelta(seconds=20)
    )

    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)

    monkeypatch.setattr(
        tasks,
        "get_worker_id",
        lambda: another_worker_id
    )

    result = process_job.run(str(job.id))

    db_session.refresh(job)

    assert result.startswith("Job cannot be processed")
    assert job.status == Jobstatus.PROCESSING
    assert job.attempt_count == 1
    assert job.worker_id == worker_id
    assert job.fencing_token == 1