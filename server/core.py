from contextlib import asynccontextmanager
import asyncio
from typing import Any

from fastapi import FastAPI

from engine.core import CoreEngine
from engine.strategies.random import RandomSchedulingStrategy
from models.commands import EngineCommand
from models.events import (
    EngineEvent,
    WorkerRegistrationEvent,
    WorkflowSubmissionEvent,
)
from models.task import TaskDefinition
from models.values import WorkerId
from queue.rabbitmq import RabbitMQConnector


def _queue_of(app: FastAPI) -> RabbitMQConnector:
    return app.state.queue


def _engine_of(app: FastAPI) -> CoreEngine:
    return app.state.engine


def _consumer_tasks_of(app: FastAPI) -> dict[WorkerId, asyncio.Task[None]]:
    return app.state.consumer_tasks


@asynccontextmanager
async def lifespan(app: FastAPI):
    queue = RabbitMQConnector()
    await queue.initialize()
    scheduler = RandomSchedulingStrategy()

    async def emit_callback(command: EngineCommand) -> None:
        if command.worker_id not in queue.engine_to_worker_queues:
            await queue.connect(command.worker_id)
        await queue.send(command.worker_id, command.model_dump_json())

    app.state.queue = queue
    app.state.engine = CoreEngine(emit_callback=emit_callback, scheduler=scheduler)
    app.state.consumer_tasks = {}
    yield

    for task in _consumer_tasks_of(app).values():
        task.cancel()
    await asyncio.gather(*_consumer_tasks_of(app).values(), return_exceptions=True)


app = FastAPI(lifespan=lifespan)


@app.post("/schedule")
async def schedule_workflow(workflow: list[TaskDefinition]) -> dict[str, Any]:
    await _engine_of(app).consume(WorkflowSubmissionEvent(tasks=workflow))
    return {"status": "scheduled", "task_count": len(workflow)}


@app.post("/workers/register")
async def register_worker(event: WorkerRegistrationEvent) -> dict[str, Any]:
    async def callback(raw: str):
        await _engine_of(app).consume(EngineEvent.parse(raw))

    if event.worker_id not in _consumer_tasks_of(app):
        await _queue_of(app).connect(event.worker_id)
        _consumer_tasks_of(app)[event.worker_id] = asyncio.create_task(
            _queue_of(app).consume(event.worker_id, lambda raw: callback(raw))
        )

    await _engine_of(app).consume(event)
    return {"status": "registered", "worker_id": event.worker_id.value}
