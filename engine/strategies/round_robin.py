from loguru import logger

from engine.core import SchedulerStrategy
from models.task import Task
from models.values import TaskId, WorkerId
from models.worker import WorkerState


class RoundRobinSchedulingStrategy(SchedulerStrategy):
    last_assigned_worker_index: int = -1

    async def schedule(self, workers: list[WorkerState], tasks: list[Task]) -> tuple[WorkerId, TaskId] | None:
        logger.info(f"Scheduling with Round Robin with {len(workers)} workers and {len(tasks)} tasks")

        if not workers or not tasks:
            return None

        ready_workers = [w for w in workers if w.is_ready]
        if not ready_workers:
            return None

        candidate_tasks: list[Task] = []
        for task in tasks:
            if not task.state.is_schedulable or task.state.is_scheduled:
                continue
            if any(w.is_compatible(task) for w in ready_workers):
                candidate_tasks.append(task)

        if not candidate_tasks:
            return None

        # Sort workers by their IDs to ensure a consistent order
        ready_workers.sort(key=lambda w: w.id.value)
        self.last_assigned_worker_index = (self.last_assigned_worker_index + 1) % len(ready_workers)
        for _ in range(len(ready_workers)):
            worker = ready_workers[self.last_assigned_worker_index]
            for task in candidate_tasks:
                if worker.is_compatible(task):
                    return worker.id, task.definition.id
            self.last_assigned_worker_index = (self.last_assigned_worker_index + 1) % len(ready_workers)
        return None
