import abc

from models.events import WorkerEvent
from models.commands import WorkerCommand


class Worker(abc.ABC):
    @abc.abstractmethod
    def consume(self, event: WorkerEvent):
        raise NotImplementedError()

    @abc.abstractmethod
    def emit(self, command: WorkerCommand):
        raise NotImplementedError()
