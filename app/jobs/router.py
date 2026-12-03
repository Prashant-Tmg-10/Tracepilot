from fastapi import APIRouter,Depends,status
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.jobs.schemas import JObCreate,JobResponseSchema
from app.jobs import controller
from app.jobs.tasks import process_job
import uuid


router=APIRouter(
    prefix="/jobs",
    tags=["jobs"]
)

@router.post("/create",response_model=JobResponseSchema,status_code=status.HTTP_201_CREATED)
def create_job_endpoint(job_data:JObCreate,db:Session=Depends(get_db)):
    job=controller.create_job(db,job_data)
    process_job.delay(str(job.id))
    return job

@router.get("/get",response_model=JobResponseSchema)
def get_job_endpoint(job_id:uuid.UUID,db:Session=Depends(get_db)):
    return controller.get_job(db,job_id)