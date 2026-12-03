import uuid

from celery import Celery
from celery.signals import worker_init

celery_app = Celery(
    "tracepilot",
    broker="redis://localhost:6379/0",
    include=["app.jobs.tasks"]
)

worker_id = None


@worker_init.connect
def generate_worker_id(**kwargs):
    global worker_id
    worker_id = uuid.uuid4()
    print(f"Worker started with ID: {worker_id}")


def get_worker_id():
    return worker_id