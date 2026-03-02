import asyncio
from collections import defaultdict
import json
import time

from loguru import logger

from typing import Any, Callable

from engine.core import CoreEngine, SchedulerStrategy
from engine.strategies.drl import DRLScheduler
from engine.strategies.ferpts import FerptsSchedulingStrategy
from engine.strategies.heft import HeftSchedulingStrategy
from engine.strategies.random import RandomSchedulingStrategy
from engine.strategies.round_robin import RoundRobinSchedulingStrategy
from models.cli import Engine
from models.commands import EngineCommand
from models.events import EngineEvent, WorkerRegistrationEvent
from connector.rabbitmq import RabbitMQConnector
import matplotlib.pyplot as plt


async def run_engine(config: Engine, stop_when: Callable[[CoreEngine], bool] | None = None):
    scheduler: SchedulerStrategy = RandomSchedulingStrategy()
    if config.algorithm == "drl":
        scheduler = DRLScheduler()
    if config.algorithm == "heft":
        scheduler = HeftSchedulingStrategy()
    if config.algorithm == "ferpts":
        scheduler = FerptsSchedulingStrategy()
    if config.algorithm == "rr":
        scheduler = RoundRobinSchedulingStrategy()
    logger.info(f"Starting engine with {config.algorithm} scheduling algorithm")

    connector = RabbitMQConnector(url=config.rabbitmq_url)
    await connector.initialize()

    async def send_to_worker(command: EngineCommand) -> None:
        await connector.connect(command.worker_id)
        await connector.send_to_worker(command.worker_id, command.model_dump_json())

    engine = CoreEngine(emit_callback=send_to_worker, scheduler=scheduler)
    gantt_task = asyncio.create_task(run_gantt_updater(engine, output_path="gantt.png", interval=1.0))
    stop_event = asyncio.Event()

    async def consume_from_workers(msg: str) -> None:
        event = EngineEvent.parse(msg)
        if isinstance(event, WorkerRegistrationEvent):
            await connector.connect(event.worker_id)
        await engine.consume(event)
        if stop_when is not None and stop_when(engine):
            stop_event.set()

    consumer_task = asyncio.create_task(connector.consume_from_workers(consume_from_workers))

    async def send_updates_to_engine():
        try:
            while True:
                await asyncio.sleep(1)
                await engine.trigger_scheduling()
        except asyncio.CancelledError:
            return

    update_task = asyncio.create_task(send_updates_to_engine())

    async def stop_watcher() -> None:
        if stop_when is None:
            return
        while not stop_event.is_set():
            await asyncio.sleep(0.5)
            if stop_when(engine):
                stop_event.set()

    stop_task = asyncio.create_task(stop_watcher())

    tasks = [consumer_task, update_task, gantt_task, stop_task]
    try:
        if stop_when is not None:
            await stop_event.wait()
        else:
            await asyncio.gather(consumer_task, update_task, gantt_task)
    finally:
        for task in tasks:
            task.cancel()
        await connector.close()
        await asyncio.gather(*tasks, return_exceptions=True)

    # dump all tasks
    all_tasks: list[dict[str, Any]] = []
    for task in engine.tasks.values():
        all_tasks.append(task.model_dump())
    with open("tasks_dump.json", "w") as f:
        json.dump(all_tasks, f, indent=2)


# Gantt chart
# ----------------------------------


async def run_gantt_updater(engine: CoreEngine, output_path: str = "gantt.png", interval: float = 0.1) -> None:
    """Continuously render a Gantt chart to disk at a fixed interval."""
    try:
        while True:
            try:
                render_gantt(engine, output_path=output_path)
            except Exception:
                logger.exception("Failed to render Gantt chart")
            await asyncio.sleep(interval)
    except asyncio.CancelledError:
        return


def render_gantt(engine: "CoreEngine", output_path: str = "gantt.png") -> None:
    """Render a Gantt chart grouped by Worker (each Worker on the y-axis)."""

    fig, ax = plt.subplots(figsize=(12, 7))

    start_time = engine.engine_start_time
    current_time = time.time()

    by_worker: dict[str, list[tuple[str, float, float]]] = defaultdict(list)

    for task_id, task in engine.tasks.items():
        if task.state.started_at is None:
            continue
        worker_id = task.state.executed_worker_id
        if worker_id is None:
            continue
        ended_at = task.state.completed_at or current_time
        by_worker[worker_id.value].append((str(task_id), float(task.state.started_at), float(ended_at)))

    # If you want stable ordering:
    worker_ids = sorted(by_worker.keys(), key=lambda wid: int(wid.strip("vm-")))

    y_positions = {worker_id: i for i, worker_id in enumerate(worker_ids)}
    bar_height = 0.6

    for worker_id in worker_ids:
        y = y_positions[worker_id]
        for task_id, st, ended_at in by_worker[worker_id]:
            duration = max(0.0, ended_at - st)
            ax.barh(  # pyright: ignore[reportUnknownMemberType]
                y,
                duration,
                left=st - start_time,
                height=bar_height,
                alpha=0.85,
                color=generate_color_from_string(task_id),
            )

    ax.set_yticks(list(y_positions.values()))
    ax.set_yticklabels(worker_ids)

    ax.set_xlim(0, current_time - start_time + 5)
    ax.set_xlabel("Time (unix seconds)")  # pyright: ignore[reportUnknownMemberType]
    ax.set_ylabel("Worker")  # pyright: ignore[reportUnknownMemberType]
    ax.set_title("Task Execution Gantt Chart (by Worker)")  # pyright: ignore[reportUnknownMemberType]

    plt.tight_layout()
    plt.savefig(output_path, dpi=200)
    plt.close(fig)


def generate_color_from_string(s: str) -> str:
    """Generate a hex color code from a string."""
    hash_value = abs(hash(s)) % (256**3)
    return f"#{hash_value:06x}"
