from app.jobs.models import Job
from app.ai_operations.models import AIOperation
from app.ai_operations.enum import AIOperationStatus
from sqlalchemy.exc import IntegrityError
import pytest
from app.ai_operations.service import (
    create_operation,
    get_operation_by_idempotency_key,
    get_or_create_operation,
    execute_operation
)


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


def test_get_operation_by_idempotency_key_not_found(db_session):
    operation = get_operation_by_idempotency_key(
        db=db_session,
        idempotency_key="nonexistent-key-001",
    )

    assert operation is None


def test_create_and_get_operation(db_session):
    job = Job(
        input_data={"text": "Summarize this document"}
    )

    db_session.add(job)
    db_session.flush()

    operation = create_operation(
        db=db_session,
        job_id=job.id,
        operation_type="document_summarize",
        idempotency_key="service-summary-001",
    )

    assert operation.id is not None
    assert operation.status == AIOperationStatus.PENDING
    assert operation.job_id == job.id

    existing_operation = get_operation_by_idempotency_key(
        db=db_session,
        idempotency_key="service-summary-001",
    )

    assert existing_operation is not None
    assert existing_operation.id == operation.id


def test_get_or_create_reuses_existing_operation(db_session):
    job = Job(input_data={"text": "Summarize this document"})
    db_session.add(job)
    db_session.flush()

    first = get_or_create_operation(
        db=db_session,
        job_id=job.id,
        operation_type="document_summarize",
        idempotency_key="reuse-summary-001",
    )

    second = get_or_create_operation(
        db=db_session,
        job_id=job.id,
        operation_type="document_summarize",
        idempotency_key="reuse-summary-001",
    )

    assert first.id == second.id

def test_ai_operation_saves_result(db_session):
    job = Job(input_data={"text": "Summarize this document"})
    db_session.add(job)
    db_session.flush()

    operation = AIOperation(
        job_id=job.id,
        operation_type="document_summarize",
        idempotency_key="result-test-001",
        result={"text": "A short summary."},
        status=AIOperationStatus.SUCCEEDED,
    )

    db_session.add(operation)
    db_session.commit()
    db_session.refresh(operation)

    assert operation.result == {"text": "A short summary."}
    assert operation.status == AIOperationStatus.SUCCEEDED


def test_execute_operation_returns_save_result(db_session):
    job=Job(input_data={"Text":"Summarize this document"})
    db_session.add(job)
    db_session.flush()

    key=f"{job.id}:summarize:v1"

    operation=create_operation(
        db=db_session,
        job_id=job.id,
        operation_type="summarize",
        idempotency_key=key
    )

    operation.status=AIOperationStatus.SUCCEEDED
    operation.result={"text":"previously generated summary"}

    db_session.commit()

    result=execute_operation(
        db=db_session,
        job_id=job.id,
        operation_type="summarize",
        idempotency_key=key

    )

    assert result=={"text":"previously generated summary"}



def test_unknown_ai_test_result(db_session):
    job=Job(input_data={"Text":"Summarize all document"})
    db_session.add(job)
    db_session.flush()

    operation=create_operation(
        db=db_session,
        job_id=job.id,
        operation_type="summarize",
        idempotency_key="job-0001"
    )

    operation.status=AIOperationStatus.UNKNOWN
    db_session.commit()

    assert operation.status==AIOperationStatus.UNKNOWN

    with pytest.raises(RuntimeError,match="unknown"):
        execute_operation(
            db=db_session,
            job_id=job.id,
            operation_type="summarize",
            idempotency_key="job-0001"
        )




from types import SimpleNamespace


def test_pending_operation_calls_provider_and_saves_result(
    db_session, monkeypatch
):
    job = Job(input_data={"text": "Summarize this document"})

    db_session.add(job)
    db_session.flush()

    key = f"{job.id}:summarize:v1"

    operation = create_operation(
        db=db_session,
        job_id=job.id,
        operation_type="summarize",
        idempotency_key=key,
    )

    calls = []

    class FakeGeminiProvider:
        def submit_operation(
            self, input_data, operation_type, idempotency_key
        ):
            calls.append({
                "input_data": input_data,
                "operation_type": operation_type,
                "idempotency_key": idempotency_key,
            })

            return SimpleNamespace(
                provider_request_id=None,
                status=AIOperationStatus.SUCCEEDED,
                result={"text": "This is the generated summary."},
            )

    monkeypatch.setattr(
        "app.ai_operations.service.GeminiProvider",
        FakeGeminiProvider,
    )

    result = execute_operation(
        db=db_session,
        job_id=job.id,
        operation_type="summarize",
        idempotency_key=key,
    )

    assert result == {"text": "This is the generated summary."}
    assert operation.status == AIOperationStatus.SUCCEEDED
    assert operation.result == {"text": "This is the generated summary."}

    assert len(calls) == 1
    assert calls[0]["input_data"] == {
        "text": "Summarize this document"
    }


def test_provider_failure_marks_operation_failed(db_session, monkeypatch):
    job = Job(input_data={"text": "Summarize this document"})

    db_session.add(job)
    db_session.flush()

    key = f"{job.id}:summarize:v2"

    operation = create_operation(
        db=db_session,
        job_id=job.id,
        operation_type="summarize",
        idempotency_key=key,
    )

    class FakeGeminiProvider:
        def submit_operation(
            self, input_data, operation_type, idempotency_key
        ):
            return SimpleNamespace(
                provider_request_id="fake-request-001",
                status=AIOperationStatus.FAILED,
                result=None,
            )

    monkeypatch.setattr(
        "app.ai_operations.service.GeminiProvider",
        FakeGeminiProvider,
    )

    with pytest.raises(RuntimeError, match="AI provider operation failed"):
        execute_operation(
            db=db_session,
            job_id=job.id,
            operation_type="summarize",
            idempotency_key=key,
        )

    db_session.refresh(operation)

    assert operation.status == AIOperationStatus.FAILED
    assert operation.provider_request_id == "fake-request-001"
    assert operation.result is None


def test_provider_unknown_marks_operation_unknown(db_session, monkeypatch):
    job = Job(input_data={"text": "Summarize this document"})

    db_session.add(job)
    db_session.flush()

    key = f"{job.id}:summarize:v3"

    operation = create_operation(
        db=db_session,
        job_id=job.id,
        operation_type="summarize",
        idempotency_key=key,
    )

    class FakeGeminiProvider:
        def submit_operation(
            self, input_data, operation_type, idempotency_key
        ):
            return SimpleNamespace(
                provider_request_id="fake-request-unknown-001",
                status=AIOperationStatus.UNKNOWN,
                result=None,
            )

    monkeypatch.setattr(
        "app.ai_operations.service.GeminiProvider",
        FakeGeminiProvider,
    )

    with pytest.raises(RuntimeError, match="unknown"):
        execute_operation(
            db=db_session,
            job_id=job.id,
            operation_type="summarize",
            idempotency_key=key,
        )

    db_session.refresh(operation)

    assert operation.status == AIOperationStatus.UNKNOWN
    assert operation.provider_request_id == "fake-request-unknown-001"
    assert operation.result is None


def test_provider_exception_marks_operation_unknown(db_session, monkeypatch):
    job = Job(input_data={"text": "Summarize this document"})

    db_session.add(job)
    db_session.flush()

    key = f"{job.id}:summarize:v4"

    operation = create_operation(
        db=db_session,
        job_id=job.id,
        operation_type="summarize",
        idempotency_key=key,
    )

    class FakeGeminiProvider:
        def submit_operation(
            self, input_data, operation_type, idempotency_key
        ):
            raise TimeoutError("Provider request timed out")

    monkeypatch.setattr(
        "app.ai_operations.service.GeminiProvider",
        FakeGeminiProvider,
    )

    with pytest.raises(TimeoutError, match="timed out"):
        execute_operation(
            db=db_session,
            job_id=job.id,
            operation_type="summarize",
            idempotency_key=key,
        )

    db_session.refresh(operation)

    assert operation.status == AIOperationStatus.UNKNOWN