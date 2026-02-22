import uuid

from pydantic import BaseModel, Field

from models.worker import WorkerProperties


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

    update_interval_seconds: float = 5.0
    """how often to send worker updates in seconds"""

    properties: WorkerProperties
    """properties of the worker, such as estimated CPU speed and power consumption rate"""


class Submit(CliConfig):
    rabbitmq_url: str
    """RabbitMQ connection URL"""

    workflow_file: str
    """path to the workflow file to submit"""
