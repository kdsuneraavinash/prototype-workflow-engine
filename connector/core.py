import abc
from typing import Awaitable, Callable

from models.values import WorkerId


class CoreConnector(abc.ABC):
    """
    Base class for Queue (RabbitMQ, Redis, etc.) implementations.
    """

    @abc.abstractmethod
    async def connect(self, worker_id: WorkerId) -> None:
        """Connect to the queue for the specified worker, creating it if it does not already exist."""
        raise NotImplementedError()

    @abc.abstractmethod
    async def send_to_worker(self, worker_id: WorkerId, message: str) -> None:
        """Send a message from the engine to the specified worker. Used by the engine to send commands to workers."""
        raise NotImplementedError()

    @abc.abstractmethod
    async def send_to_engine(self, message: str) -> None:
        """Send a message from a worker to the engine. Used by workers to send events to the engine."""
        raise NotImplementedError()

    @abc.abstractmethod
    async def consume_from_workers(self, callback: Callable[[str], Awaitable[None]]) -> None:
        """Start consuming messages sent to the engine from workers."""
        raise NotImplementedError()

    @abc.abstractmethod
    async def consume_from_engine(self, worker_id: WorkerId, callback: Callable[[str], Awaitable[None]]) -> None:
        """Start consuming messages sent to the specified worker from the engine. Used to receive commands."""
        raise NotImplementedError()

    @abc.abstractmethod
    async def close(self) -> None:
        """Close the connection."""
        raise NotImplementedError()
