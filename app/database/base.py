
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


from app.jobs.models import Job
from app.attempts.models import JobAttempt

