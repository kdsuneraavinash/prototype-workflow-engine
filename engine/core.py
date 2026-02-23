import abc
import time
from typing import Awaitable, Callable

from models.commands import EngineCommand, StartTaskCommand
from models.events import (
    EngineEvent,
    TaskCompletionEvent,
    WorkerRegistrationEvent,
    WorkerUpdateEvent,
    WorkflowSubmissionEvent,
)
from models.values import TaskId, WorkerId
from models.worker import WorkerState
from models.task import Task, TaskState
from loguru import logger


TIME_BETWEEN_SCHEDULING = 1.0


class CoreEngine:
    """
    Base class for the core engine that processes events from workers and emits commands back to workers. It defines the
    main event loop and the abstract methods that need to be implemented by any concrete engine implementation.
    """

    tasks: dict[TaskId, Task] = {}
    workers: dict[WorkerId, WorkerState] = {}

    def __init__(self, emit_callback: Callable[[EngineCommand], Awaitable[None]], scheduler: "SchedulerStrategy"):
        self.emit_callback = emit_callback
        self.scheduler = scheduler
        self.engine_start_time = time.time()
        self.last_scheduled_at = 0.0

    async def consume(self, event: EngineEvent):
        """Process an incoming event from a worker and dispatch it to the appropriate handler method."""
        if isinstance(event, WorkerRegistrationEvent):
            return await self.handle_worker_registration(event)
        if isinstance(event, WorkerUpdateEvent):
            return await self.handle_worker_update(event)
        if isinstance(event, TaskCompletionEvent):
            return await self.handle_task_completion(event)
        if isinstance(event, WorkflowSubmissionEvent):
            return await self.handle_workflow_submission(event)
        logger.warning(f"Received unknown event type: {event.type}")

    async def emit(self, command: EngineCommand):
        """Emit a command back to the workers using the provided callback."""
        logger.info(f"Emitting command: {command}")
        await self.emit_callback(command)

    async def handle_worker_registration(self, event: WorkerRegistrationEvent):
        """Handle the registration of a new worker."""
        logger.info(f"Registering new worker: {event.worker_id} with properties {event.properties}")
        self.workers[event.worker_id] = WorkerState(
            id=event.worker_id,
            is_ready=True,
            scheduled_task_id=None,
            properties=event.properties,
        )
        await self.trigger_scheduling()

    async def handle_worker_update(self, event: WorkerUpdateEvent):
        """Handle updates from workers, such as status changes or resource availability."""
        if event.worker_id not in self.workers:
            # Assume this is a worker registration
            logger.info(f"Received update for unknown worker {event.worker_id}, treating as registration")
            await self.handle_worker_registration(
                WorkerRegistrationEvent(worker_id=event.worker_id, properties=event.properties)
            )
            return
        logger.info(f"Updating worker: {event.worker_id} with properties {event.properties}")
        self.workers[event.worker_id].properties = event.properties
        await self.trigger_scheduling()

    async def handle_task_completion(self, event: TaskCompletionEvent):
        """Handle the completion of a task, including success or failure."""
        if event.task_id not in self.tasks:
            logger.warning(f"Received completion for unknown task: {event.task_id}")
            return
        logger.info(f"Task completed: {event.task_id} with result {event.result} and energy {event.energy_consumed}")
        current_task = self.tasks[event.task_id]
        assert current_task.state.started_at is not None
        current_task.state.completed_at = time.time()
        current_task.state.energy_consumed = event.energy_consumed
        current_task.state.qos_penalty = (
            current_task.state.started_at - self.engine_start_time
        ) * current_task.definition.priority
        self.mark_schedulable_tasks()
        await self.trigger_scheduling()

    async def handle_workflow_submission(self, event: WorkflowSubmissionEvent):
        """Handle the submission of a new workflow, which may consist of multiple tasks."""
        logger.info(f"Received workflow submission with {len(event.tasks)} tasks")
        for task_def in event.tasks:
            task_id = task_def.id
            self.tasks[task_id] = Task(
                definition=task_def,
                state=TaskState(
                    is_schedulable=False,
                    is_scheduled=False,
                    executed_worker_id=None,
                    started_at=None,
                    completed_at=None,
                    energy_consumed=None,
                    qos_penalty=None,
                ),
            )
        self.mark_schedulable_tasks()
        await self.trigger_scheduling()

    def mark_schedulable_tasks(self):
        """Mark tasks as schedulable if all their dependencies have been completed."""
        for task in self.tasks.values():
            if all(
                dep_id not in self.tasks or self.tasks[dep_id].state.completed_at is not None
                for dep_id in task.definition.dependencies
            ):
                if not task.state.is_scheduled:
                    task.state.is_schedulable = True

    async def trigger_scheduling(self):
        """Trigger the scheduling process to assign tasks to workers based on the current state."""
        if time.time() - self.last_scheduled_at < TIME_BETWEEN_SCHEDULING:
            return
        logger.info("Triggering scheduling process")
        self.last_scheduled_at = time.time()
        scheduling_result = await self.scheduler.schedule(list(self.workers.values()), list(self.tasks.values()))
        if scheduling_result is None:
            return
        logger.info(f"Scheduling result: {scheduling_result}")
        worker_id, task_id = scheduling_result
        task = self.tasks[task_id]
        assert self.workers[worker_id].is_compatible(task), f"incompatible worker {worker_id} to task {task_id}"
        assert not task.state.is_scheduled, f"already scheduled task {task_id}"
        assert self.workers[worker_id].is_ready, f"not ready worker {worker_id}"
        await self.emit(
            StartTaskCommand(
                worker_id=worker_id,
                task_id=task_id,
                task_definition=task.definition,
            )
        )
        task.state.is_scheduled = True
        task.state.is_schedulable = False
        task.state.executed_worker_id = worker_id
        task.state.started_at = time.time()
        self.workers[worker_id].scheduled_task_id = task_id

    def all_tasks_completed(self) -> bool:
        if not self.tasks:
            return False
        return all(task.state.completed_at is not None for task in self.tasks.values())


class SchedulerStrategy(abc.ABC):
    """
    Base class for the scheduling strategy that determines how tasks are assigned to workers. It defines the abstract
    method that needs to be implemented by any concrete scheduling strategy.
    """

    @abc.abstractmethod
    async def schedule(self, workers: list[WorkerState], tasks: list[Task]) -> tuple[WorkerId, TaskId] | None:
        """Determine which worker should execute which task based on the current state."""
        raise NotImplementedError()
