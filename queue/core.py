import abc
from typing import Callable

from models.values import QueueId


class CoreQueue(abc.ABC):
    """
    Base class for Queue (RabbitMQ, Redis, etc.) implementations.
    """

    @abc.abstractmethod
    async def publish(self, queue_id: QueueId, message: str) -> None:
        """Publish a message to the queue."""
        raise NotImplementedError()

    @abc.abstractmethod
    async def consume(self, queue_id: QueueId, callback: Callable[[str], None]) -> None:
        """Consume messages from the queue and process them using the provided callback."""
        raise NotImplementedError()

    @abc.abstractmethod
    async def close(self) -> None:
        """Close the connection to the queue."""
        raise NotImplementedError()
