import abc
from typing import Literal

from pydantic import BaseModel

from models.task import TaskDefinition
from models.values import TaskId, WorkerId


class EngineCommand(BaseModel, abc.ABC):
    type: Literal["start_task", "not_set"] = "not_set"

    worker_id: WorkerId
    """id of the worker to start the task on"""

    @staticmethod
    def parse(raw: str) -> "EngineCommand":
        """Parse a raw JSON string into an EngineCommand instance."""
        data = EngineCommand.model_validate_json(raw)
        if data.type == "start_task":
            return StartTaskCommand.model_validate(data)
        raise ValueError(f"Unknown command type: {data.type}")


class StartTaskCommand(EngineCommand):
    type = "start_task"

    task_id: TaskId
    """id of the task to start"""

    task_definition: TaskDefinition
    """definition of the task to start"""
