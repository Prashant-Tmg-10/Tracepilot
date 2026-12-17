from enum import Enum

class AIOperationStatus(str,Enum):
    PENDING="PENDING"
    SUBMITTED="SUBMITTED"
    SUCCEEDED="SUCCEEDED"
    FAILED="FAILED"
    UNKNOWN="UNKNOWN"


