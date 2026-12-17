
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    Integer,
    Enum as SQLAlchemyEnum,
    CheckConstraint,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.ai_operations.models import AIOperation
from app.jobs.enum import Jobstatus
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from app.attempts.models import JobAttempt


class Job(Base):
    __tablename__ = "jobs"

    __table_args__ = (
        CheckConstraint(
            "attempt_count >= 0",
            name="check_attempt_count_non_negative"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    input_data: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False
    )

    status: Mapped[Jobstatus] = mapped_column(
        SQLAlchemyEnum(Jobstatus, name="job_status"),
        nullable=False,
        default=Jobstatus.PENDING
    )

    result: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True
    )

    attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc)
    )
 
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )

    attempts: Mapped[list["JobAttempt"]] = relationship(
        "JobAttempt",
        back_populates="job"
    )

    worker_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True

    )

    
    last_heartbeat_at: Mapped[datetime | None]=mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    lease_expires_at: Mapped[datetime | None]=mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    fencing_token: Mapped[int]=mapped_column(
        Integer,
        nullable=False,
        default=0
    )

    ai_operations:Mapped[list["AIOperation"]]=relationship(
        "AIOperation",
        back_populates="job"
    )
