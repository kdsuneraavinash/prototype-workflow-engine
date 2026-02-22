import uuid

from pydantic import BaseModel, Field


class CliConfig(BaseModel):
    pass


class Engine(CliConfig):
    rabbitmq_url: str
    """RabbitMQ connection URL"""


class Worker(CliConfig):
    rabbitmq_url: str
    """RabbitMQ connection URL"""

    worker_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    """unique worker id"""

    update_interval_seconds: float
    """how often to send worker updates in seconds"""

    estimated_power_consumption_rate: float
    """estimated power consumption rate in watts"""

    estimated_cpu_speed_mips: float
    """estimated CPU speed in MIPS"""

    core_count: float
    """number of CPU cores"""

    available_memory_gb: float
    """available memory in GB"""


class Submit(CliConfig):
    rabbitmq_url: str
    """RabbitMQ connection URL"""

    workflow_file: str
    """path to the workflow file to submit"""
