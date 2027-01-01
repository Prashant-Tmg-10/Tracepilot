from pydantic import BaseModel
from app.ai_operations.enum import AIOperationStatus


class ProviderResponse(BaseModel):
    provider_request_id: str | None = None
    status: AIOperationStatus
    result: dict | None = None