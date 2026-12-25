import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    ForeignKey,
    String,
    Enum as SQLAlchemyEnum,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.ai_operations.enum import AIOperationStatus

from typing import TYPE_CHECKING
from sqlalchemy.dialects.postgresql import JSONB

if TYPE_CHECKING:
    from app.jobs.models import Job



class AIOperation(Base):
    __tablename__="ai_operations"

    id:Mapped[uuid.UUID]=mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    job_id:Mapped[uuid.UUID]=mapped_column(
        UUID(as_uuid=True),
        ForeignKey("jobs.id",ondelete="RESTRICT"),
        nullable=False
    )

    operation_type:Mapped[str]=mapped_column(
        String(100),
        nullable=False
    )

    idempotency_key:Mapped[str]=mapped_column(
        String(255),
        nullable=False,
        unique=True
    )

    status:Mapped[AIOperationStatus]=mapped_column(
        SQLAlchemyEnum(AIOperationStatus,name="ai_operation_status"),
        nullable=False,
        default=AIOperationStatus.PENDING
    )

    provider_request_id:Mapped[str | None]=mapped_column(
        String(255),
        nullable=True
    )

    result: Mapped[dict | None] = mapped_column(
    JSONB,
    nullable=True,
    )


    created_at:Mapped[datetime]=mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda:datetime.now(timezone.utc)
    )

    completed_at:Mapped[datetime | None]=mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    job:Mapped["Job"]=relationship(
        "Job",
        back_populates="ai_operations"
    )