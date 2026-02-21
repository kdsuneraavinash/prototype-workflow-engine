import abc

from pydantic import BaseModel

from models.task import TaskDefinition
from models.values import TaskId, WorkerId
from models.worker import WorkerProperties


class EngineEvent(BaseModel, abc.ABC):
    pass


class WorkerRegistrationEvent(EngineEvent):
    worker_id: WorkerId
    """id of the worker registering"""

    properties: WorkerProperties
    """initial properties of the worker"""


class TaskCompletionEvent(EngineEvent):
    task_id: TaskId
    """id of the task that completed"""

    energy_consumed: float
    """energy consumed by the task in watt-seconds"""


class WorkerUpdateEvent(EngineEvent):
    worker_id: WorkerId
    """id of the worker registering"""

    properties: WorkerProperties
    """initial properties of the worker"""


class WorkflowSubmissionEvent(EngineEvent):
    tasks: list[TaskDefinition]
    """list of tasks to execute as part of the workflow"""
