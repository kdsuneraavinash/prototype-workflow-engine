import abc
from typing import Callable

from models.values import WorkerId


class CoreConnector(abc.ABC):
    """
    Base class for Queue (RabbitMQ, Redis, etc.) implementations.
    """

    @abc.abstractmethod
    async def connect(self, worker_id: WorkerId) -> None:
        """Connect to the connection for the specified worker."""
        raise NotImplementedError()

    @abc.abstractmethod
    async def send(self, worker_id: WorkerId, message: str) -> None:
        """Send a message to the connection for the specified worker."""
        raise NotImplementedError()

    @abc.abstractmethod
    async def consume(self, worker_id: WorkerId, callback: Callable[[str], None]) -> None:
        """Start consuming messages from the connection for the specified worker."""
        raise NotImplementedError()
