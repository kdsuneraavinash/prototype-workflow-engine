from typing import Any

from pydantic import BaseModel


class PreferenceInput(BaseModel):
    makespan: float
    energy_consumption: float
    sla_penalty: float


class WorkflowInput(BaseModel):
    id: int
    arrival_time: int
    priority: int


class TaskInput(BaseModel):
    id: int
    workflow_id: int
    command: str | None
    length: int
    child_ids: list[int]
    req_memory_gb: int
    req_core_count: int
    actual_length: int


class VmInput(BaseModel):
    id: int
    host_id: int
    cpu_speed_mips: int
    memory_gb: int
    core_count: int
    actual_cpu_speed_mips: int


class HostInput(BaseModel):
    id: int
    cores: int
    cpu_speed_mips: int
    power_idle_watt: int
    power_peak_watt: int
    actual_cpu_speed_mips: int
    actual_power_idle_watt: int
    actual_power_peak_watt: int


class Input(BaseModel):
    key: str
    preference: PreferenceInput
    workflows: list[WorkflowInput]
    tasks: list[TaskInput]
    vms: list[VmInput]
    hosts: list[HostInput]
    vm_events: list[dict[str, Any]]
