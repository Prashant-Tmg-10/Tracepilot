from enum import Enum

class AttemptStatus(str,Enum):
    RUNNING="RUNNING"
    SUCCEEDED="SUCCEEDED"
    FAILED="FAILED"

    