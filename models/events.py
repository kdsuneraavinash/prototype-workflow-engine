import abc

from pydantic import BaseModel

from models.task import Task, TaskDefinition
from models.values import TaskId
from models.worker import WorkerState


class EngineEvent(BaseModel, abc.ABC):
    pass


class WorkerRegistrationEvent(EngineEvent):
    state: WorkerState
    """initial state of the worker"""


class TaskCompletionEvent(EngineEvent):
    task_id: TaskId
    """id of the task that completed"""


class WorkerUpdateEvent(EngineEvent):
    state: WorkerState
    """updated state of the worker"""


class WorkflowSubmissionEvent(EngineEvent):
    tasks: list[TaskDefinition]
    """list of tasks to execute as part of the workflow"""
