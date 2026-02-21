import abc
from typing import Callable

from models.commands import EngineCommand
from models.events import (
    EngineEvent,
    TaskCompletionEvent,
    WorkerRegistrationEvent,
    WorkerUpdateEvent,
    WorkflowSubmissionEvent,
)
from models.values import TaskId, WorkerId
from models.worker import WorkerState
from models.task import Task


class CoreEngine(abc.ABC):
    """
    Base class for the core engine that processes events from workers and emits commands back to workers. It defines the
    main event loop and the abstract methods that need to be implemented by any concrete engine implementation.
    """

    def __init__(self, emit_callback: Callable[[EngineCommand], None], scheduler: "SchedulerStrategy"):
        self.emit_callback = emit_callback
        self.scheduler = scheduler

    def consume(self, event: EngineEvent):
        """Process an incoming event from a worker and dispatch it to the appropriate handler method."""
        if isinstance(event, WorkerRegistrationEvent):
            return self.handle_worker_registration(event)
        if isinstance(event, WorkerUpdateEvent):
            return self.handle_worker_update(event)
        if isinstance(event, TaskCompletionEvent):
            return self.handle_task_completion(event)
        if isinstance(event, WorkflowSubmissionEvent):
            return self.handle_workflow_submission(event)
        raise ValueError(f"Unknown event type: {type(event)}")

    def emit(self, command: EngineCommand):
        """Emit a command back to the workers using the provided callback."""
        self.emit_callback(command)

    @abc.abstractmethod
    def handle_worker_registration(self, event: WorkerRegistrationEvent):
        """Handle the registration of a new worker."""
        raise NotImplementedError()

    @abc.abstractmethod
    def handle_worker_update(self, event: WorkerUpdateEvent):
        """Handle updates from workers, such as status changes or resource availability."""
        raise NotImplementedError()

    @abc.abstractmethod
    def handle_task_completion(self, event: TaskCompletionEvent):
        """Handle the completion of a task, including success or failure."""
        raise NotImplementedError()

    @abc.abstractmethod
    def handle_workflow_submission(self, event: WorkflowSubmissionEvent):
        """Handle the submission of a new workflow, which may consist of multiple tasks."""
        raise NotImplementedError()


class SchedulerStrategy(abc.ABC):
    """
    Base class for the scheduling strategy that determines how tasks are assigned to workers. It defines the abstract
    method that needs to be implemented by any concrete scheduling strategy.
    """

    @abc.abstractmethod
    def schedule(self, workers: list[WorkerState], tasks: list[Task]) -> tuple[WorkerId, TaskId]:
        """Determine which worker should execute which task based on the current state."""
        raise NotImplementedError()
