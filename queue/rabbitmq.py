import asyncio
from typing import Awaitable, Callable

import aio_pika

from models.values import WorkerId
from queue.core import CoreConnector


class RabbitMQConnector(CoreConnector):
    engine_to_worker_queues: dict[WorkerId, aio_pika.abc.AbstractQueue] = {}
    worker_to_engine_queues: dict[WorkerId, aio_pika.abc.AbstractQueue] = {}

    async def initialize(self) -> None:
        self.connection: aio_pika.abc.AbstractRobustConnection = await aio_pika.connect_robust(
            "amqp://guest:guest@localhost/", loop=asyncio.get_event_loop()
        )

    async def connect(self, worker_id: WorkerId) -> None:
        """Connect to the RabbitMQ instance for the specified worker."""
        async with self.connection:
            channel = await self.connection.channel()
            engine_to_worker_queue = await channel.declare_queue(worker_id.value + "_engine_to_worker")
            worker_to_engine_queue = await channel.declare_queue(worker_id.value + "_worker_to_engine")
            self.engine_to_worker_queues[worker_id] = engine_to_worker_queue
            self.worker_to_engine_queues[worker_id] = worker_to_engine_queue

    async def send(self, worker_id: WorkerId, message: str) -> None:
        """Send a message to the RabbitMQ instance for the specified worker."""
        async with self.connection:
            channel = await self.connection.channel()
            await channel.default_exchange.publish(
                aio_pika.Message(body=message.encode()),
                routing_key=self.engine_to_worker_queues[worker_id].name,
            )

    async def consume(self, worker_id: WorkerId, callback: Callable[[str], Awaitable[None]]) -> None:
        """Start consuming messages from the RabbitMQ instance for the specified worker."""
        async with self.connection:
            queue = self.worker_to_engine_queues[worker_id]
            async with queue.iterator() as queue_iter:
                async for message in queue_iter:
                    async with message.process():
                        await callback(message.body.decode())

    async def close(self) -> None:
        """Close the connection to the RabbitMQ instance."""
        await self.connection.close()
