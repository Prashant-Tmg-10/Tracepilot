import uuid

from sqlalchemy.orm import Session

from app.ai_operations.models import AIOperation
from app.ai_operations.enum import AIOperationStatus
from app.jobs.models import Job
from app.providers.gemini_provider import GeminiProvider


def get_operation_by_idempotency_key(
    db: Session,
    idempotency_key: str,
) -> AIOperation | None:

    return db.query(AIOperation).filter(
        AIOperation.idempotency_key == idempotency_key
    ).first()


def create_operation(
    db: Session,
    job_id: uuid.UUID,
    operation_type: str,
    idempotency_key: str,
) -> AIOperation:

    operation = AIOperation(
        job_id=job_id,
        operation_type=operation_type,
        idempotency_key=idempotency_key,
    )

    db.add(operation)
    db.commit()
    db.refresh(operation)

    return operation


def get_or_create_operation(
    db: Session,
    job_id: uuid.UUID,
    operation_type: str,
    idempotency_key: str,
) -> AIOperation:

    operation = get_operation_by_idempotency_key(
        db=db,
        idempotency_key=idempotency_key,
    )

    if operation is not None:
        return operation

    return create_operation(
        db=db,
        job_id=job_id,
        operation_type=operation_type,
        idempotency_key=idempotency_key,
    )


def execute_operation(
    db: Session,
    job_id: uuid.UUID,
    operation_type: str,
    idempotency_key: str,
) -> dict | None:

    operation = get_or_create_operation(
        db=db,
        job_id=job_id,
        operation_type=operation_type,
        idempotency_key=idempotency_key,
    )

    # 1. Already completed: return saved result.
    if operation.status == AIOperationStatus.SUCCEEDED:
        return operation.result

    # 2. Unknown outcome: don't blindly repeat the provider call.
    if operation.status == AIOperationStatus.UNKNOWN:
        raise RuntimeError(
            "Operation outcome is unknown. Manual reconciliation required."
        )

    # 3. Already submitted: don't submit again.
    if operation.status == AIOperationStatus.SUBMITTED:
        raise RuntimeError(
            "Operation is already submitted. Check provider status."
        )

    # 4. Previously failed: don't automatically retry.
    if operation.status == AIOperationStatus.FAILED:
        raise RuntimeError(
            "Operation previously failed."
        )

    # 5. Only PENDING operations can reach initial submission.
    if operation.status == AIOperationStatus.PENDING:

        # Retrieve the original client input from the parent Job.
        job = db.query(Job).filter(
            Job.id == operation.job_id
        ).first()

        if job is None:
            raise ValueError("Parent job does not exist.")

        if not job.input_data:
            raise ValueError("Job input data is missing.")

        provider = GeminiProvider()

        try:
            response = provider.submit_operation(
                input_data=job.input_data,
                operation_type=operation.operation_type,
                idempotency_key=operation.idempotency_key,
            )

        except Exception:
            # Conservatively assume the provider outcome may be ambiguous.
            operation.status = AIOperationStatus.UNKNOWN
            db.commit()
            raise

        # Save the provider request ID if available.
        operation.provider_request_id = response.provider_request_id

        # Handle the provider's response.
        if response.status == AIOperationStatus.SUCCEEDED:

            operation.result = response.result
            operation.status = AIOperationStatus.SUCCEEDED

            db.commit()
            db.refresh(operation)

            return operation.result

        if response.status == AIOperationStatus.FAILED:

            operation.status = AIOperationStatus.FAILED
            db.commit()

            raise RuntimeError("AI provider operation failed.")

        if response.status == AIOperationStatus.SUBMITTED:

            operation.status = AIOperationStatus.SUBMITTED
            db.commit()

            return None

        if response.status == AIOperationStatus.UNKNOWN:

            operation.status = AIOperationStatus.UNKNOWN
            db.commit()

            raise RuntimeError(
                "Provider returned an unknown operation outcome."
            )

        raise RuntimeError(
            "Unexpected provider response status."
        )

    raise RuntimeError("Unsupported AI operation status.")