import abc

from models.workflow import Workflow


class Admin(abc.ABC):
    def submit_workflow(self, workflow: Workflow):
        raise NotImplementedError()
