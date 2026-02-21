from pydantic import BaseModel, ConfigDict


class WorkerId(BaseModel):
    value: str
    """id of the worker"""

    model_config = ConfigDict(frozen=True)


class TaskId(BaseModel):
    value: str
    """id of the task"""

    model_config = ConfigDict(frozen=True)


class QueueId(BaseModel):
    value: str
    """id of the queue"""

    model_config = ConfigDict(frozen=True)
