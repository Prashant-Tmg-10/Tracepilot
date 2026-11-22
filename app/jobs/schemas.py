from pydantic import BaseModel
from datetime import datetime
from app.jobs.enum import Jobstatus
import uuid
from pydantic import BaseModel, ConfigDict


class JObCreate(BaseModel):
    input_data:dict

class JobResponseSchema(BaseModel):
    id:uuid.UUID
    status:Jobstatus
    created_at:datetime


    model_config = ConfigDict(from_attributes=True)

