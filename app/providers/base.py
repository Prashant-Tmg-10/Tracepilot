
from abc import ABC, abstractmethod
from app.providers.schemas import ProviderResponse


class BaseProvider(ABC):

    @abstractmethod
    def submit_operation(
        self,
        input_data: dict,
        operation_type: str,
        idempotency_key: str,
    )-> ProviderResponse:
        pass

    @abstractmethod
    def get_operation_status(
        self,
        provider_request_id: str
    )-> ProviderResponse:
        pass
