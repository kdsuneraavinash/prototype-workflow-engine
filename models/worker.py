from pydantic import BaseModel

from models.task import Task
from models.values import TaskId, WorkerId


class WorkerProperties(BaseModel):
    core_count: float
    """number of CPU cores"""

    available_memory_gb: float
    """available memory in GB"""

    estimated_power_consumption_rate: float
    """estimated power consumption rate in watts per second of the host server"""

    estimated_cpu_speed_mips: float
    """estimated CPU speed in million instructions per second (MIPS)"""


class WorkerState(BaseModel):
    id: WorkerId
    """unique identifier of the worker"""

    is_ready: bool
    """whether the worker is ready to accept tasks"""

    scheduled_task_id: TaskId | None
    """id of the currently scheduled task, if any"""

    properties: WorkerProperties
    """static properties of the worker that may not change over time"""

    def is_compatible(self, task: Task) -> bool:
        """returns whether the worker can run the given task based on its resource requirements"""
        return (
            self.properties.core_count >= task.definition.req_core_count
            and self.properties.available_memory_gb >= task.definition.req_memory_gb
        )

    def est_execution_time(self, task: Task) -> float | None:
        """
        returns the estimated execution time in seconds for the given task based on the worker's
        estimated CPU speed, or None if the worker is not compatible with the task
        """
        assert self.is_compatible(task)
        return task.definition.estimated_length_mi / self.properties.estimated_cpu_speed_mips

    def est_energy_consumption(self, task: Task) -> float | None:
        """
        returns the estimated energy consumption in watt-seconds for the given task based on the worker's
        estimated power consumption rate and execution time, or None if the worker is not compatible with the task
        """
        assert self.is_compatible(task)
        return (
            task.definition.estimated_length_mi / self.properties.estimated_cpu_speed_mips
        ) * self.properties.estimated_power_consumption_rate
