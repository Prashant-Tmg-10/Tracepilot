from enum import Enum

class AIOperationStatus(str,Enum):
    PENDING="PENDING"
    PROCESSING="PROCESSING"
    SUBMITTED="SUBMITTED"
    SUCCEEDED="SUCCEEDED"
    FAILED="FAILED"
    UNKNOWN="UNKNOWN"



