import asyncio
from typing import Union

import tyro

from admin.admin import auto_run, submit_workflow
from engine.runner import run_engine
from models.cli import AutoRun, Engine, Submit, Worker
from worker.runner import run_worker


async def main(config: Union[AutoRun, Engine, Worker, Submit]):
    if isinstance(config, Engine):
        await run_engine(config)
    if isinstance(config, AutoRun):
        await auto_run(config)
    if isinstance(config, Submit):
        await submit_workflow(config)
    if isinstance(config, Worker):
        await run_worker(config)


if __name__ == "__main__":
    coro = tyro.cli(main)
    asyncio.run(coro)
