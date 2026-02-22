import asyncio
from typing import Union

import tyro

from admin.admin import submit_workflow
from engine.runner import run_engine
from models.cli import Engine, Submit, Worker
from worker.runner import run_worker


async def main(config: Union[Engine, Worker, Submit]):
    if isinstance(config, Engine):
        await run_engine(config)
    if isinstance(config, Submit):
        await submit_workflow(config)
    if isinstance(config, Worker):
        await run_worker(config)


if __name__ == "__main__":
    coro = tyro.cli(main)
    asyncio.run(coro)
