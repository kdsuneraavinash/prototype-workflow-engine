import asyncio
from typing import Union

import tyro

from engine.runner import run_engine
from models.cli import Engine, Worker


async def main(config: Union[Engine, Worker]):
    if isinstance(config, Engine):
        await run_engine(config)
    else:
        raise NotImplementedError("Worker mode is not implemented yet.")


if __name__ == "__main__":
    coro = tyro.cli(main)
    asyncio.run(coro)
