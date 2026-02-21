from pydantic import BaseModel

from models.values import TaskId, WorkerId


class TaskDefinition(BaseModel):
    command: str
    """command to execute the task"""

    priority: int
    """priority of the task, higher means more important"""

    dependencies: list[TaskId]
    """list of task ids that must be completed before this task can be scheduled"""

    estimated_length_mi: int
    """estimated length of the task in million instructions"""

    req_memory_gb: float
    """required memory in GB"""

    req_core_count: float
    """required number of CPU cores"""


class TaskState(BaseModel):
    is_schedulable: bool
    """all parent tasks are completed and not currently scheduled"""

    is_scheduled: bool
    """currently scheduled on a worker"""

    executing_worker_id: WorkerId | None
    """id of the worker currently executing the task, if scheduled"""

    started_at: float | None
    """timestamp of start, if scheduled"""

    completed_at: float | None
    """timestamp of completion, if completed"""

    energy_consumed: float | None
    """energy consumed by the task, if completed"""

    qos_penalty: float | None
    """quality of service penalty incurred by the task, if completed"""


class Task(BaseModel):
    id: TaskId
    """unique identifier of the task"""

    definition: TaskDefinition
    """definition of the task"""

    state: TaskState
    """state of the task"""
