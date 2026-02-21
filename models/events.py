import abc
from dataclasses import dataclass

from models.worker import WorkerInfo


@dataclass
class WorkerEvent(abc.ABC):
    worker_id: str


@dataclass
class WorkerRegistrationEvent(WorkerEvent):
    info: WorkerInfo


@dataclass
class TaskCompletionEvent(WorkerEvent):
    task_id: str
    result: str


@dataclass
class WorkerUpdateEvent(WorkerEvent):
    info: WorkerInfo
