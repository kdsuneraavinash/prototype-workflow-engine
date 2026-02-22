import asyncio
from typing import Awaitable, Callable

import aio_pika

from models.values import WorkerId
from connector.core import CoreConnector
from loguru import logger


class RabbitMQConnector(CoreConnector):
    connection: aio_pika.abc.AbstractRobustConnection | None = None
    worker_queues: dict[WorkerId, aio_pika.abc.AbstractQueue] = {}
    engine_queue: aio_pika.abc.AbstractQueue

    def __init__(self, url: str):
        self.url = url

    async def initialize(self) -> None:
        self.connection = await aio_pika.connect_robust(self.url, loop=asyncio.get_event_loop())
        async with self.connection:
            channel = await self.connection.channel()
            self.engine_queue = await channel.declare_queue("engine")
        logger.info("RabbitMQ connection initialized and engine queue declared.")

    async def connect(self, worker_id: WorkerId) -> None:
        assert self.connection is not None, "Connection must be initialized before connecting to a worker."
        async with self.connection:
            channel = await self.connection.channel()
            self.worker_queues[worker_id] = await channel.declare_queue("worker:" + worker_id.value)
        logger.info(f"Worker queue declared for worker {worker_id}")

    async def send_to_worker(self, worker_id: WorkerId, message: str) -> None:
        assert self.connection is not None, "Connection must be initialized before sending messages."
        async with self.connection:
            channel = await self.connection.channel()
            await channel.default_exchange.publish(
                aio_pika.Message(body=message.encode()),
                routing_key=self.worker_queues[worker_id].name,
            )
        logger.info(f"Sent message to worker {worker_id}")

    async def send_to_engine(self, message: str) -> None:
        assert self.connection is not None, "Connection must be initialized before sending messages."
        async with self.connection:
            channel = await self.connection.channel()
            await channel.default_exchange.publish(
                aio_pika.Message(body=message.encode()),
                routing_key=self.engine_queue.name,
            )
        logger.info("Sent message to engine")

    async def consume_from_workers(self, callback: Callable[[str], Awaitable[None]]) -> None:
        assert self.connection is not None, "Connection must be initialized before consuming messages."
        logger.info("Starting to consume messages from workers")
        async with self.connection:
            async with self.engine_queue.iterator() as queue_iter:
                async for message in queue_iter:
                    async with message.process():
                        logger.info("Received message from worker and processing it")
                        await callback(message.body.decode())

    async def consume_from_engine(self, worker_id: WorkerId, callback: Callable[[str], Awaitable[None]]) -> None:
        assert self.connection is not None, "Connection must be initialized before consuming messages."
        logger.info(f"Starting to consume messages from engine for worker {worker_id}")
        async with self.connection:
            queue = self.worker_queues[worker_id]
            async with queue.iterator() as queue_iter:
                async for message in queue_iter:
                    async with message.process():
                        logger.info(f"Received message from engine for worker {worker_id} and processing it")
                        await callback(message.body.decode())

    async def close(self) -> None:
        if self.connection is not None:
            await self.connection.close()
            self.connection = None
            self.worker_queues.clear()
