
import os

from dotenv import load_dotenv
from google import genai

from app.providers.base import BaseProvider
from app.providers.schemas import ProviderResponse
from app.ai_operations.enum import AIOperationStatus

load_dotenv()


class GeminiProvider(BaseProvider):

    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")

        if not api_key:
            raise ValueError("GEMINI_API_KEY is not configured")

        self.client = genai.Client(api_key=api_key)

    def submit_operation(
        self,
        input_data: dict,
        operation_type: str,
        idempotency_key: str,
    ) -> ProviderResponse:

        prompt = input_data.get("text")

        if not prompt:
            raise ValueError("input_data must contain a text field")

        response = self.client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
        )

        if not response.text:
            raise ValueError("Gemini returned an empty response")

        return ProviderResponse(
            provider_request_id=None,
            status=AIOperationStatus.SUCCEEDED,
            result={"text": response.text},
        )

    def get_operation_status(
        self,
        provider_request_id: str,
    ) -> ProviderResponse:
        raise NotImplementedError(
            "Synchronous Gemini provider does not support status polling."
        )
