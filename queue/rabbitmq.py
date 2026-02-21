import asyncio
from typing import Callable
import aio_pika


from models.values import QueueId
from queue.core import CoreQueue


class RabbitMQQueue(CoreQueue):
    async def connect(self, url: str) -> None:
        self.url = url
        self.connection = await aio_pika.connect_robust(url, loop=asyncio.get_event_loop())

    async def publish(self, queue_id: QueueId, message: str) -> None:
        async with self.connection:
            channel = await self.connection.channel()
            await channel.default_exchange.publish(aio_pika.Message(body=message.encode()), routing_key=queue_id.value)

    async def consume(self, queue_id: QueueId, callback: Callable[[str], None]) -> None:
        async with self.connection:
            channel = await self.connection.channel()
            queue = await channel.declare_queue(queue_id.value, durable=True)

            async with queue.iterator() as queue_iter:
                async for message in queue_iter:
                    async with message.process():
                        callback(message.body.decode())

    async def close(self) -> None:
        await self.connection.close()
