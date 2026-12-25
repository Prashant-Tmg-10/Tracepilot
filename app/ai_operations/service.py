import uuid

from sqlalchemy.orm import Session
from app.ai_operations.models import AIOperation
from app.ai_operations.enum import AIOperationStatus

def get_operation_by_idempotency_key(
    db: Session,
    idempotency_key: str,
) -> AIOperation | None:
    operation = db.query(AIOperation).filter(
        AIOperation.idempotency_key == idempotency_key
    ).first()

    return operation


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


def get_or_create_operations(db:Session,
                            job_id:uuid.UUID,
                            operation_type:str,
                            idempotency_key:str,
) -> AIOperation:
    operation=get_operation_by_idempotency_key(db,idempotency_key)

    if operation is not None:
        return operation

    return create_operation(
        db=db,
        job_id=job_id,
        operation_type=operation_type,
        idempotency_key=idempotency_key

    )