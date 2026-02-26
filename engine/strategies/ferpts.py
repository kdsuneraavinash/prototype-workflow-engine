from __future__ import annotations

import time
from collections import defaultdict

from loguru import logger

from engine.core import SchedulerStrategy
from models.task import Task
from models.values import TaskId, WorkerId
from models.worker import WorkerState


class FerptsSchedulingStrategy(SchedulerStrategy):
    """
    FERPTS (Energy-aware HEFT variant): like HEFT, but task ranking also includes
    estimated energy consumption cost.
    """

    async def schedule(self, workers: list[WorkerState], tasks: list[Task]) -> tuple[WorkerId, TaskId] | None:
        logger.info(f"Scheduling with FERPTS with {len(workers)} workers and {len(tasks)} tasks")

        if not workers or not tasks:
            return None

        task_by_id = {task.definition.id: task for task in tasks}
        successors_by_task: dict[TaskId, list[TaskId]] = defaultdict(list)
        for task in tasks:
            for dep in task.definition.dependencies:
                successors_by_task[dep].append(task.definition.id)

        def avg_exec_time(task: Task) -> float:
            compatible = [w.est_execution_time(task) for w in workers if w.is_compatible(task)]
            if not compatible:
                return float("inf")
            return sum(compatible) / len(compatible)

        def avg_energy_cost(task: Task) -> float:
            compatible = [w.est_energy_consumption(task) for w in workers if w.is_compatible(task)]
            if not compatible:
                return float("inf")
            return sum(compatible) / len(compatible)

        rank_memo: dict[TaskId, float] = {}

        def upward_rank(task_id: TaskId) -> float:
            if task_id in rank_memo:
                return rank_memo[task_id]
            task = task_by_id[task_id]
            base = avg_exec_time(task) + avg_energy_cost(task)
            if task_id not in successors_by_task or not successors_by_task[task_id]:
                rank = base
            else:
                succ_ranks = [upward_rank(succ_id) for succ_id in successors_by_task[task_id]]
                rank = base + max(succ_ranks, default=0.0)
            rank_memo[task_id] = rank
            return rank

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

        def task_sort_key(task: Task) -> tuple[float, int, str]:
            return (
                upward_rank(task.definition.id),
                task.definition.priority,
                task.definition.id.value,
            )

        candidate_tasks.sort(key=task_sort_key, reverse=True)
        chosen_task = candidate_tasks[0]

        now = time.time()
        dep_ready_time = 0.0
        for dep_id in chosen_task.definition.dependencies:
            dep_task = task_by_id.get(dep_id)
            if dep_task is None:
                continue
            if dep_task.state.completed_at is not None:
                dep_ready_time = max(dep_ready_time, dep_task.state.completed_at)
            else:
                dep_ready_time = max(dep_ready_time, now)

        best_worker: WorkerState | None = None
        best_finish = float("inf")

        for worker in ready_workers:
            if not worker.is_compatible(chosen_task):
                continue
            exec_time = worker.est_execution_time(chosen_task)
            earliest_start = max(now, dep_ready_time)
            finish_time = earliest_start + exec_time
            if finish_time < best_finish:
                best_finish = finish_time
                best_worker = worker

        if best_worker is None:
            return None

        return best_worker.id, chosen_task.definition.id
