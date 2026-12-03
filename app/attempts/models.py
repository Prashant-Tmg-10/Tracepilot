
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    Integer,
    Text,
    Enum as SQLAlchemyEnum,
    ForeignKey,
    UniqueConstraint,
    CheckConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.attempts.enum import AttemptStatus
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.jobs.models import Job

class JobAttempt(Base):
    __tablename__ = "job_attempts"

    __table_args__ = (
        UniqueConstraint(
            "job_id",
            "attempt_number",
            name="uq_job_attempt_number"
        ),
        CheckConstraint(
            "attempt_number > 0",
            name="check_attempt_number_positive"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("jobs.id", ondelete="RESTRICT"),
        nullable=False
    )

    attempt_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    status: Mapped[AttemptStatus] = mapped_column(
        SQLAlchemyEnum(AttemptStatus, name="attempt_status"),
        nullable=False,
        default=AttemptStatus.RUNNING
    )

    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    job: Mapped["Job"] = relationship(
        "Job",
        back_populates="attempts"
    )

    worker_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True
    )

    fencing_token:Mapped[int] = mapped_column(
        Integer,
        nullable=False,

    )
