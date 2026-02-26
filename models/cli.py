from typing import Literal

from pydantic import BaseModel

from models.worker import WorkerProperties


class CliConfig(BaseModel):
    pass


class Engine(CliConfig):
    rabbitmq_url: str
    """RabbitMQ connection URL"""

    algorithm: Literal["random", "drl", "heft", "rr", "ferpts"] = "random"
    """scheduling algorithm to use"""


class Worker(CliConfig):
    rabbitmq_url: str
    """RabbitMQ connection URL"""

    worker_id: str
    """unique worker id"""

    update_interval_seconds: float = 60.0
    """how often to send worker updates in seconds"""

    properties: WorkerProperties
    """properties of the worker, such as estimated CPU speed and power consumption rate"""


class Submit(CliConfig):
    rabbitmq_url: str
    """RabbitMQ connection URL"""

    workflow_file: str
    """path to the workflow file to submit"""


class AutoRun(CliConfig):
    rabbitmq_url: str
    """RabbitMQ connection URL"""

    algorithm: Literal["random", "drl", "heft", "rr", "ferpts"] = "random"
    """scheduling algorithm to use"""

    input_file: str
    """path to the Input JSON file (see models/input.py)"""

    worker_id_prefix: str = "vm"
    """prefix for auto-generated worker ids"""

    update_interval_seconds: float = 60.0
    """how often to send worker updates in seconds"""

    arrival_time_scale_seconds: float = 1.0
    """scale factor for workflow arrival_time to seconds"""

    startup_delay_seconds: float = 1.0
    """delay before submitting workflows to allow engine/workers to connect"""
