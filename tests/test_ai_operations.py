from app.jobs.models import Job
from app.ai_operations.models import AIOperation
from app.ai_operations.enum import AIOperationStatus
from sqlalchemy.exc import IntegrityError
import pytest


def test_create_ai_operation(db_session):
    job = Job(
        input_data={"text": "Extract this document"}
    )

    db_session.add(job)
    db_session.flush()

    operation = AIOperation(
        job_id=job.id,
        operation_type="document_extraction",
        idempotency_key="job-extraction-001"
    )

    db_session.add(operation)
    db_session.commit()
    db_session.refresh(operation)

    assert operation.id is not None
    assert operation.job_id == job.id
    assert operation.status == AIOperationStatus.PENDING
    assert operation.job.id == job.id


def test_job_can_have_multiple_ai_operations(db_session):
    job=Job(
        input_data={"text":"Process this document"}
    )

    db_session.add(job)
    db_session.flush()


    extraction=AIOperation(
        job_id=job.id,
        operation_type="document_extraction",
        idempotency_key="job-extraction-002"

    )

    validation=AIOperation(
        job_id=job.id,
        operation_type="document_validation",
        idempotency_key="job-validate-003"
    )

    summary=AIOperation(
        job_id=job.id,
        operation_type="document_summarize",
        idempotency_key="job-extraction-004"
    )

    db_session.add_all([
        extraction,
        validation,
        summary
    ])
    db_session.commit()

    assert len(job.ai_operations)==3


def test_duplicate_idempotency_key(db_session):
    job=Job(
        input_data={"text":"test_duplicate_key"}
    )

    db_session.add(job)
    db_session.flush()

    first_operation=AIOperation(
        job_id=job.id,
        operation_type="document_extraction",
        idempotency_key="duplicate-key-001"
    )

    db_session.add(first_operation)
    db_session.commit()

    second_operation=AIOperation(
        job_id=job.id,
        operation_type="document_extraction",
        idempotency_key="duplicate-key-001"      
    )

    with pytest.raises(IntegrityError):
        db_session.add(second_operation)
        db_session.commit()


    db_session.rollback()