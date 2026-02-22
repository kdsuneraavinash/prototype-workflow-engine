from pydantic import BaseModel

from models.worker import WorkerProperties


class CliConfig(BaseModel):
    pass


class Engine(CliConfig):
    rabbitmq_url: str
    """RabbitMQ connection URL"""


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
