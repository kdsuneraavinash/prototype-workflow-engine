import abc
from dataclasses import dataclass


@dataclass
class WorkerCommand(abc.ABC):
    worker_id: str


@dataclass
class StartTaskCommand(WorkerCommand):
    task_id: str
    task_data: dict
