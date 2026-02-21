import abc

from models.commands import WorkerCommand
from models.events import WorkerEvent


class Engine(abc.ABC):
    def consume(self, event: WorkerEvent):
        raise NotImplementedError()

    def emit(self, command: WorkerCommand):
        raise NotImplementedError()
