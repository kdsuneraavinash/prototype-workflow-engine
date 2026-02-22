import abc
from typing import Literal

from loguru import logger
from pydantic import BaseModel, ValidationError

from models.task import TaskDefinition
from models.values import TaskId, WorkerId
from models.worker import WorkerProperties

EngineCommandTypes = Literal[
    "worker_registration", "worker_update", "task_completion", "workflow_submission", "not_set"
]


class EngineEvent(BaseModel, abc.ABC):
    type: EngineCommandTypes = "not_set"
    """type of the event"""

    @staticmethod
    def parse(raw: str) -> "EngineEvent":
        """Parse a raw JSON string into an EngineEvent instance."""
        logger.info(f"Parsing event from raw data: {raw}")
        try:
            data = EngineEvent.model_validate_json(raw)
            if data.type == "worker_registration":
                return WorkerRegistrationEvent.model_validate_json(raw)
            elif data.type == "worker_update":
                return WorkerUpdateEvent.model_validate_json(raw)
            elif data.type == "task_completion":
                return TaskCompletionEvent.model_validate_json(raw)
            elif data.type == "workflow_submission":
                return WorkflowSubmissionEvent.model_validate_json(raw)
        except ValidationError as e:
            logger.error(f"Failed to parse event: {e}")
        return NoOpEvent()


class WorkerRegistrationEvent(EngineEvent):
    type: EngineCommandTypes = "worker_registration"

    worker_id: WorkerId
    """id of the worker registering"""

    properties: WorkerProperties
    """initial properties of the worker"""


class TaskCompletionEvent(EngineEvent):
    type: EngineCommandTypes = "task_completion"

    task_id: TaskId
    """id of the task that completed"""

    energy_consumed: float
    """energy consumed by the task in watt-seconds"""

    result: str
    """result of the task execution, e.g. output data or error message"""


class WorkerUpdateEvent(EngineEvent):
    type: EngineCommandTypes = "worker_update"

    worker_id: WorkerId
    """id of the worker updating"""

    properties: WorkerProperties
    """updated properties of the worker"""


class WorkflowSubmissionEvent(EngineEvent):
    type: EngineCommandTypes = "workflow_submission"

    tasks: list[TaskDefinition]
    """list of tasks to execute as part of the workflow"""


class NoOpEvent(EngineEvent):
    type: EngineCommandTypes = "not_set"
