from loguru import logger
from pydantic import BaseModel

from connector.rabbitmq import RabbitMQConnector
from models.cli import Submit
from models.events import WorkflowSubmissionEvent
from models.task import TaskDefinition


class Workflow(BaseModel):
    tasks: list[TaskDefinition]


async def submit_workflow(config: Submit):
    with open(config.workflow_file, "r") as fr:
        content = fr.read()
    logger.info(f"Workflow content: {content}")

    workflow = Workflow.model_validate_json(content)
    event = WorkflowSubmissionEvent(tasks=workflow.tasks)

    connector = RabbitMQConnector(url=config.rabbitmq_url)
    await connector.initialize()
    await connector.send_to_engine(event.model_dump_json())
    logger.info("Workflow submitted to engine")
