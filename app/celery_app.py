
from celery import Celery

celery_app = Celery(
    "tracepilot",
    broker="redis://localhost:6379/0",
    include=["app.jobs.tasks"]
)
