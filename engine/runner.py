from engine.core import CoreEngine
from engine.strategies.random import RandomSchedulingStrategy
from models.cli import Engine
from models.commands import EngineCommand
from models.events import EngineEvent, WorkerRegistrationEvent
from connector.rabbitmq import RabbitMQConnector


async def run_engine(config: Engine):
    scheduler = RandomSchedulingStrategy()
    connector = RabbitMQConnector(url=config.rabbitmq_url)
    await connector.initialize()

    async def send_to_worker(command: EngineCommand) -> None:
        await connector.connect(command.worker_id)
        await connector.send_to_worker(command.worker_id, command.model_dump_json())

    engine = CoreEngine(emit_callback=send_to_worker, scheduler=scheduler)

    async def consume_from_workers(msg: str) -> None:
        event = EngineEvent.parse(msg)
        if isinstance(event, WorkerRegistrationEvent):
            await connector.connect(event.worker_id)
        await engine.consume(event)

    await connector.consume_from_workers(consume_from_workers)
