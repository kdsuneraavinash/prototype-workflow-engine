import abc
from typing import Callable

from models.events import EngineEvent
from models.commands import StartTaskCommand, EngineCommand


class CoreWorker(abc.ABC):
    """
    Base class for the core logic of a worker. The core is responsible for consuming commands from the engine
    and emitting events back to the engine.
    """

    def __init__(self, emit_callback: Callable[[EngineEvent], None]):
        self.emit_callback = emit_callback

    @abc.abstractmethod
    def consume(self, event: EngineCommand):
        """consumes a command from the engine and performs the necessary actions"""
        if isinstance(event, StartTaskCommand):
            return self.handle_start_task(event)
        raise ValueError(f"Unknown event type: {type(event)}")

    def emit(self, command: EngineEvent):
        """Emit an event back to the engine using the provided callback."""
        self.emit_callback(command)

    @abc.abstractmethod
    def handle_start_task(self, command: StartTaskCommand):
        """Handle the command to start a task, including executing the task and emitting a completion event."""
        raise NotImplementedError()
