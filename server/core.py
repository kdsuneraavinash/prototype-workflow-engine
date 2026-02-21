from fastapi import FastAPI

from models.task import TaskDefinition

app = FastAPI()


@app.post("/schedule")
async def schedule_workflow(workflow: list[TaskDefinition]) -> str:
    # Here you would implement the logic to schedule the workflow based on the provided task definitions.
    # This is a placeholder implementation that simply returns the received workflow.
    return f"Workflow scheduled with {len(workflow)} tasks."
