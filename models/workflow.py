from dataclasses import dataclass


@dataclass
class Task:
    id: str
    dependencies: list[str]
    req_memory_gb: float
    req_core_count: float
    estimated_length_mi: int
    command: str


@dataclass
class Workflow:
    id: str
    priority: float
    start_task_id: str
    tasks: list[Task]
