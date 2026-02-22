import asyncio

from loguru import logger

from models.cli import Worker
from models.commands import EngineCommand
from models.events import EngineEvent, WorkerRegistrationEvent, WorkerUpdateEvent
from connector.rabbitmq import RabbitMQConnector
from models.values import WorkerId
from worker.core import CoreWorker


async def run_worker(config: Worker):
    worker_id = WorkerId(value=config.worker_id)
    connector = RabbitMQConnector(url=config.rabbitmq_url)
    await connector.initialize()

    await connector.connect(worker_id)

    async def send_to_engine(event: EngineEvent) -> None:
        logger.info(f"Emitting event to engine: {event}")
        await connector.send_to_engine(event.model_dump_json())

    worker = CoreWorker(emit_callback=send_to_engine, properties=config.properties)

    async def consume_from_engine(msg: str) -> None:
        command = EngineCommand.parse(msg)
        await worker.consume(command)

    async def send_updates_to_engine():
        while True:
            await asyncio.sleep(config.update_interval_seconds)
            event = WorkerUpdateEvent(worker_id=worker_id, properties=worker.properties)
            await send_to_engine(event)

    consume_task = asyncio.create_task(connector.consume_from_engine(worker_id, consume_from_engine))
    update_task = asyncio.create_task(send_updates_to_engine())

    registration_event = WorkerRegistrationEvent(worker_id=worker_id, properties=config.properties)
    await connector.send_to_engine(registration_event.model_dump_json())

    await consume_task
    await update_task
