import abc

from pydantic import BaseModel

from models.task import TaskDefinition
from models.values import TaskId, WorkerId


class EngineCommand(BaseModel, abc.ABC):
    pass


class StartTaskCommand(EngineCommand):
    worker_id: WorkerId
    """id of the worker to start the task on"""

    task_id: TaskId
    """id of the task to start"""

    task_definition: TaskDefinition
    """definition of the task to start"""
