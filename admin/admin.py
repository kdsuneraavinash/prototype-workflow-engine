from loguru import logger

import asyncio
from collections import defaultdict

from connector.rabbitmq import RabbitMQConnector
from engine.core import CoreEngine
from engine.runner import run_engine
from models.cli import AutoRun, Engine, Submit, Worker
from models.events import WorkflowSubmissionEvent
from models.input import Input
from models.task import TaskDefinition
from models.values import TaskId, WorkerId
from models.worker import WorkerProperties
from worker.runner import run_worker


async def submit_workflow(config: Submit):
    with open(config.workflow_file, "r") as fr:
        content = fr.read()
    logger.info(f"Workflow content: {content}")

    parsed = Input.model_validate_json(content)
    task_definitions = build_task_definitions(parsed)

    event = WorkflowSubmissionEvent(tasks=task_definitions)
    connector = RabbitMQConnector(url=config.rabbitmq_url)
    await connector.initialize()
    await connector.send_to_engine(event.model_dump_json())
    logger.info("Workflow submitted to engine")


def build_task_definitions(parsed: Input, workflow_ids: set[int] | None = None) -> list[TaskDefinition]:
    workflow_map = {workflow.id: workflow for workflow in parsed.workflows}
    tasks = parsed.tasks if workflow_ids is None else [t for t in parsed.tasks if t.workflow_id in workflow_ids]

    parents_by_child: dict[int, list[int]] = defaultdict(list)
    for task in tasks:
        for child_id in task.child_ids:
            parents_by_child[child_id].append(task.id)

    task_definitions: list[TaskDefinition] = []
    for task in tasks:
        dependencies = [TaskId(value=f"{task.workflow_id}_{parent_id}") for parent_id in parents_by_child[task.id]]
        task_definitions.append(
            TaskDefinition(
                id=TaskId(value=f"{task.workflow_id}_{task.id}"),
                command="",  # command is not needed for scheduling, so we can leave it empty
                priority=workflow_map[task.workflow_id].priority,
                dependencies=dependencies,
                estimated_length_mi=task.length,
                req_memory_gb=task.req_memory_gb,
                req_core_count=task.req_core_count,
            )
        )
    return task_definitions


def build_worker_properties(parsed: Input) -> list[tuple[str, WorkerProperties]]:
    host_map = {host.id: host for host in parsed.hosts}
    workers: list[tuple[str, WorkerProperties]] = []
    for vm in parsed.vms:
        host = host_map.get(vm.host_id)
        if host is None:
            raise ValueError(f"No host found for vm {vm.id} with host_id {vm.host_id}")

        power_rate = host.actual_power_peak_watt or host.power_peak_watt
        workers.append(
            (
                str(vm.id),
                WorkerProperties(
                    core_count=vm.core_count,
                    available_memory_gb=vm.memory_gb,
                    estimated_cpu_speed_mips=vm.cpu_speed_mips,
                    estimated_power_consumption_rate=power_rate,
                ),
            )
        )
    return workers


async def auto_run(config: AutoRun) -> None:
    with open(config.input_file, "r") as fr:
        content = fr.read()
    parsed = Input.model_validate_json(content)

    await purge_queues(config, parsed)

    submissions_done = asyncio.Event()

    def stop_when(engine: CoreEngine) -> bool:
        return submissions_done.is_set() and engine.all_tasks_completed()

    engine_task = asyncio.create_task(
        run_engine(
            Engine(
                rabbitmq_url=config.rabbitmq_url,
                algorithm=config.algorithm,
            ),
            stop_when=stop_when,
        )
    )

    worker_specs = build_worker_properties(parsed)
    worker_tasks: list[asyncio.Task[None]] = []
    for worker_id, properties in worker_specs:
        worker = Worker(
            rabbitmq_url=config.rabbitmq_url,
            worker_id=f"{config.worker_id_prefix}-{worker_id}",
            update_interval_seconds=config.update_interval_seconds,
            properties=properties,
        )
        worker_tasks.append(asyncio.create_task(run_worker(worker)))

    async def submitter() -> None:
        await asyncio.sleep(config.startup_delay_seconds)
        connector = RabbitMQConnector(url=config.rabbitmq_url)
        await connector.initialize()

        loop = asyncio.get_event_loop()
        start_time = loop.time()

        workflows_sorted = sorted(parsed.workflows, key=lambda w: (w.arrival_time, w.id))
        submit_tasks: list[asyncio.Task[None]] = []
        for workflow in workflows_sorted:
            delay = workflow.arrival_time * config.arrival_time_scale_seconds

            async def submit_one(wf_id: int, wf_delay: float) -> None:
                await asyncio.sleep(max(0.0, wf_delay - (loop.time() - start_time)))
                task_definitions = build_task_definitions(parsed, workflow_ids={wf_id})
                event = WorkflowSubmissionEvent(tasks=task_definitions)
                await connector.send_to_engine(event.model_dump_json())
                logger.info(f"Workflow {wf_id} submitted to engine")

            submit_tasks.append(asyncio.create_task(submit_one(workflow.id, delay)))

        await asyncio.gather(*submit_tasks)
        submissions_done.set()

    submit_task = asyncio.create_task(submitter())

    await submit_task
    await engine_task
    for task in worker_tasks:
        task.cancel()
    await asyncio.gather(*worker_tasks, return_exceptions=True)


async def purge_queues(config: AutoRun, parsed: Input) -> None:
    """
    Clear engine/worker queues to avoid consuming stale messages from previous runs.
    """
    connector = RabbitMQConnector(url=config.rabbitmq_url)
    await connector.initialize()

    await connector.engine_queue.purge()

    for vm in parsed.vms:
        worker_id = WorkerId(value=f"{config.worker_id_prefix}-{vm.id}")
        await connector.connect(worker_id)
        await connector.worker_queues[worker_id].purge()

    await connector.close()
