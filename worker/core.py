import asyncio
from typing import Awaitable, Callable

from loguru import logger
import pyRAPL  # pyright: ignore[reportMissingTypeStubs]

from constants import SIMULATE
from models.events import EngineEvent, TaskCompletionEvent
from models.commands import StartTaskCommand, EngineCommand
from models.worker import WorkerProperties


class CoreWorker:
    """
    Base class for the core logic of a worker. The core is responsible for consuming commands from the engine
    and emitting events back to the engine.
    """

    properties: WorkerProperties

    def __init__(self, emit_callback: Callable[[EngineEvent], Awaitable[None]], properties: WorkerProperties):
        self.emit_callback = emit_callback
        self.properties = properties

    async def consume(self, event: EngineCommand):
        """consumes a command from the engine and performs the necessary actions"""
        if isinstance(event, StartTaskCommand):
            return await self.handle_start_task(event)
        logger.warning(f"Received unknown command type: {type(event)}")

    async def emit(self, command: EngineEvent):
        """Emit an event back to the engine using the provided callback."""
        await self.emit_callback(command)

    async def handle_start_task(self, command: StartTaskCommand) -> None:
        """Handle the command to start a task, including executing the task and emitting a completion event."""
        logger.info(f"Starting task {command.task_id} with definition {command.task_definition}")
        if SIMULATE:
            mock_exec_time = command.task_definition.estimated_length_mi / self.properties.estimated_cpu_speed_mips
            mock_energy = mock_exec_time * self.properties.estimated_power_consumption_rate
            logger.info(f"Mock executing task {command.task_id} for {mock_exec_time:.2f} seconds")
            await asyncio.sleep(mock_exec_time / 10)
            logger.info(f"Completed task {command.task_id}")
            await self.emit(TaskCompletionEvent(task_id=command.task_id, energy_consumed=mock_energy, result="OK"))
            return

        pyRAPL.setup()
        meter = pyRAPL.Measurement("power_consumption")
        meter.begin()
        process = await asyncio.create_subprocess_shell(
            command.task_definition.command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, _ = await process.communicate()

        meter.end()
        logger.info(f"Completed task {command.task_id}")
        power_consumed = -1
        if meter.result.pkg is not None:
            power_consumed = meter.result.pkg[0]

        await self.emit(
            TaskCompletionEvent(task_id=command.task_id, energy_consumed=power_consumed, result=stdout.decode())
        )
