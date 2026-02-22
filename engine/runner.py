import asyncio
import time

from loguru import logger

from engine.core import CoreEngine
from engine.strategies.random import RandomSchedulingStrategy
from models.cli import Engine
from models.commands import EngineCommand
from models.events import EngineEvent, WorkerRegistrationEvent
from connector.rabbitmq import RabbitMQConnector
import matplotlib.pyplot as plt


async def run_engine(config: Engine):
    scheduler = RandomSchedulingStrategy()
    connector = RabbitMQConnector(url=config.rabbitmq_url)
    await connector.initialize()

    async def send_to_worker(command: EngineCommand) -> None:
        await connector.connect(command.worker_id)
        await connector.send_to_worker(command.worker_id, command.model_dump_json())

    engine = CoreEngine(emit_callback=send_to_worker, scheduler=scheduler)
    asyncio.create_task(run_gantt_updater(engine, output_path="gantt.png", interval=1.0))

    async def consume_from_workers(msg: str) -> None:
        event = EngineEvent.parse(msg)
        if isinstance(event, WorkerRegistrationEvent):
            await connector.connect(event.worker_id)
        await engine.consume(event)

    await connector.consume_from_workers(consume_from_workers)


# Gantt chart
# ----------------------------------


async def run_gantt_updater(engine: CoreEngine, output_path: str = "gantt.png", interval: float = 1.0) -> None:
    """Continuously render a Gantt chart to disk at a fixed interval."""
    while True:
        try:
            render_gantt(engine, output_path=output_path)
        except Exception:
            logger.exception("Failed to render Gantt chart")
        await asyncio.sleep(interval)


def render_gantt(engine: CoreEngine, output_path: str = "gantt.png") -> None:
    """Render a Gantt chart of task execution and save it to disk."""

    fig, ax = plt.subplots(figsize=(10, 6))

    # Start time as a vertical line
    start_time = engine.engine_start_time
    ax.axvline(  # pyright: ignore[reportUnknownMemberType]
        start_time, color="green", linestyle="--", label="Start Time"
    )
    # Current time as a vertical line
    current_time = time.time()
    ax.axvline(  # pyright: ignore[reportUnknownMemberType]
        current_time, color="red", linestyle="--", label="Current Time"
    )

    for task_id, task in engine.tasks.items():
        if task.state.started_at is not None:
            start = task.state.started_at
            end = task.state.completed_at if task.state.completed_at is not None else time.time()
            ax.barh(str(task_id), end - start, left=start, color="blue")  # pyright: ignore[reportUnknownMemberType]

    ax.set_xbound(start_time - 1, current_time + 1)
    ax.set_title("Task Execution Gantt Chart")  # pyright: ignore[reportUnknownMemberType]
    plt.tight_layout()
    plt.savefig(output_path)
    plt.close(fig)
