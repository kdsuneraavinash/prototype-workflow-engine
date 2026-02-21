from dataclasses import dataclass


@dataclass
class WorkerInfo:
    core_count: float
    available_memory_gb: float
    estimated_power_consumption_rate: float
