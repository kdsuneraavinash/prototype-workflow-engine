import random

from engine.core import SchedulerStrategy
from models.task import Task
from models.values import TaskId, WorkerId
from models.worker import WorkerState


class RandomSchedulingStrategy(SchedulerStrategy):
    """A simple scheduler strategy that randomly assigns tasks to compatible workers."""

    async def schedule(self, workers: list[WorkerState], tasks: list[Task]) -> tuple[WorkerId, TaskId] | None:
        # Filter out unscheduled tasks and compatible workers
        unscheduled_tasks = [task for task in tasks if not task.state.is_scheduled]
        if not unscheduled_tasks:
            return None

        compatible_workers = [
            worker for worker in workers if any(worker.is_compatible(task) for task in unscheduled_tasks)
        ]
        if not compatible_workers:
            return None

        # Randomly select a task and a compatible worker
        task = random.choice(unscheduled_tasks)
        compatible_workers_for_task = [worker for worker in compatible_workers if worker.is_compatible(task)]
        if not compatible_workers_for_task:
            return None

        worker = random.choice(compatible_workers_for_task)

        return worker.id, task.id
