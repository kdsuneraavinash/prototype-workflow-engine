from dataclasses import dataclass
from loguru import logger
import numpy as np
import torch
import torch.nn as nn
from torch_geometric.nn.models import GAT  # pyright: ignore[reportMissingTypeStubs]

from engine.core import SchedulerStrategy
from models.task import Task
from models.values import TaskId, WorkerId
from models.worker import WorkerState

# --- Constants (must match training) ---

N_TASK = 1000
N_VM = 50
F_TASK = 6
F_VM = 4
OBS_SIZE = (N_TASK * F_TASK) + (N_TASK * N_VM * F_VM) + N_TASK + (N_TASK * N_VM) + (N_TASK * N_TASK)

MODEL_PATH = "/home/kdsuneraavinash/Projects/Personal/hierarchical-gnn-cloud-scheduler/logs/1743047332_gnn_real_world_[1][1][1]/model.pt"
_cached_agent_global: "GnnAgent | None" = None


@dataclass
class EnvObs:
    task_features: np.ndarray
    vm_features: np.ndarray
    task_mask: np.ndarray
    vm_mask: np.ndarray
    task_dependencies: np.ndarray


@dataclass
class EnvObsTensor:
    task_features: torch.Tensor
    vm_features: torch.Tensor
    task_mask: torch.Tensor
    vm_mask: torch.Tensor
    task_dependencies: torch.Tensor


def _decode_env_obs_batched(tensor: torch.Tensor) -> EnvObsTensor:
    bsz = tensor.shape[0]
    assert tensor.shape == (bsz, OBS_SIZE), tensor.shape

    task_features_list: list[torch.Tensor] = []
    vm_features_list: list[torch.Tensor] = []
    task_mask_list: list[torch.Tensor] = []
    vm_mask_list: list[torch.Tensor] = []
    task_dependencies_list: list[torch.Tensor] = []
    for tensor_i in tensor:
        task_features_list.append(tensor_i[: N_TASK * F_TASK].reshape(N_TASK, F_TASK))
        offset = N_TASK * F_TASK
        vm_features_list.append(tensor_i[offset : offset + N_TASK * N_VM * F_VM].reshape(N_TASK, N_VM, F_VM))
        offset += N_TASK * N_VM * F_VM
        task_mask_list.append(tensor_i[offset : offset + N_TASK].long())
        offset += N_TASK
        vm_mask_list.append(tensor_i[offset : offset + N_TASK * N_VM].reshape(N_TASK, N_VM).long())
        offset += N_TASK * N_VM
        task_dependencies_list.append(tensor_i[offset : offset + N_TASK * N_TASK].reshape(N_TASK, N_TASK).long())

    return EnvObsTensor(
        task_features=torch.stack(task_features_list),
        vm_features=torch.stack(vm_features_list),
        task_mask=torch.stack(task_mask_list),
        vm_mask=torch.stack(vm_mask_list),
        task_dependencies=torch.stack(task_dependencies_list),
    )


def _encode_env_obs(obs: EnvObs) -> np.ndarray:
    arr = np.concatenate(
        [
            np.asarray(obs.task_features, dtype=np.float32).flatten(),
            np.asarray(obs.vm_features, dtype=np.float32).flatten(),
            np.asarray(obs.task_mask, dtype=np.int32),
            np.asarray(obs.vm_mask, dtype=np.int32).flatten(),
            np.asarray(obs.task_dependencies, dtype=np.int32).flatten(),
        ]
    )
    assert arr.shape == (OBS_SIZE,), arr.shape
    return arr


def _task_completion_time_est(tasks: list[Task], workers: list[WorkerState]) -> list[float]:
    completion_times: list[float] = []
    worker_by_id = {worker.id.value: worker for worker in workers}
    task_index_by_id = {task.definition.id.value: idx for idx, task in enumerate(tasks)}

    for task in tasks:
        state = task.state
        if state.completed_at is not None:
            completion_times.append(state.completed_at)
            continue
        if state.started_at is not None and state.executed_worker_id is not None:
            worker = worker_by_id.get(state.executed_worker_id.value)
            if worker is None or not worker.is_compatible(task):
                completion_times.append(state.started_at)
            else:
                completion_times.append(state.started_at + worker.est_execution_time(task))
            continue

        dep_times: list[float] = []
        for dep in task.definition.dependencies:
            dep_idx = task_index_by_id.get(dep.value)
            if dep_idx is None or dep_idx >= len(completion_times):
                dep_times.append(0)
            else:
                dep_times.append(completion_times[dep_idx])
        earliest_start = max(dep_times, default=0)
        compatible_times = [
            max(0, earliest_start) + worker.est_execution_time(task)
            for worker in workers
            if worker.is_ready and worker.is_compatible(task)
        ]
        completion_times.append(min(compatible_times, default=earliest_start))
    return completion_times


def _task_energy_consumption_est(tasks: list[Task], workers: list[WorkerState]) -> list[float]:
    worker_by_id = {worker.id.value: worker for worker in workers}
    energies: list[float] = []
    for task in tasks:
        state = task.state
        if state.executed_worker_id is not None:
            worker = worker_by_id.get(state.executed_worker_id.value)
            if worker is not None and worker.is_compatible(task):
                energies.append(worker.est_energy_consumption(task))
                continue
        compatible = [worker.est_energy_consumption(task) for worker in workers if worker.is_compatible(task)]
        energies.append(min(compatible, default=0))
    return energies


def _task_sla_penalty_est(tasks: list[Task], completion_times: list[float]) -> list[float]:
    penalties: list[float] = []
    for task, completion_time in zip(tasks, completion_times):
        state = task.state
        if state.started_at is not None:
            penalties.append(state.started_at * task.definition.priority)
        else:
            penalties.append(completion_time * task.definition.priority)
    return penalties


def _build_obs(workers: list[WorkerState], tasks: list[Task]) -> EnvObs:
    if len(tasks) > N_TASK:
        raise ValueError(f"Too many tasks for buffer: {len(tasks)} > {N_TASK}")
    if len(workers) > N_VM:
        raise ValueError(f"Too many workers for buffer: {len(workers)} > {N_VM}")

    completion_times = _task_completion_time_est(tasks, workers)
    energy_consumption = _task_energy_consumption_est(tasks, workers)
    sla_penalty = _task_sla_penalty_est(tasks, completion_times)

    def feat_task_is_schedulable(t_id: int) -> int:
        if t_id < len(tasks):
            task = tasks[t_id]
            if not task.state.is_schedulable or task.state.is_scheduled:
                return 0
            return int(any(worker.is_ready and worker.is_compatible(task) for worker in workers))
        return 0

    def feat_task_is_scheduled(t_id: int) -> int:
        if t_id < len(tasks):
            return int(tasks[t_id].state.is_scheduled)
        return 0

    def feat_task_completion_time(t_id: int) -> float:
        if t_id < len(tasks):
            return completion_times[t_id]
        return 0

    def feat_task_energy_consumption(t_id: int) -> float:
        if t_id < len(tasks):
            return energy_consumption[t_id]
        return 0

    def feat_task_sla_penalty(t_id: int) -> float:
        if t_id < len(tasks):
            return sla_penalty[t_id]
        return 0

    def feat_task_priority(t_id: int) -> float:
        if t_id < len(tasks):
            return tasks[t_id].definition.priority
        return 0

    def feat_vm_completion_time(_: int) -> float:
        return 0.0

    def feat_task_vm_is_schedulable(t_id: int, v_id: int) -> int:
        if t_id < len(tasks) and v_id < len(workers):
            return int(workers[v_id].is_ready and workers[v_id].is_compatible(tasks[t_id]))
        return 0

    def feat_task_vm_execution_time(t_id: int, v_id: int) -> float:
        if t_id < len(tasks) and v_id < len(workers) and workers[v_id].is_compatible(tasks[t_id]):
            return workers[v_id].est_execution_time(tasks[t_id])
        return 0

    def feat_task_vm_active_power_consumption(t_id: int, v_id: int) -> float:
        if t_id < len(tasks) and v_id < len(workers) and workers[v_id].is_compatible(tasks[t_id]):
            return workers[v_id].est_energy_consumption(tasks[t_id])
        return 0

    def feat_task_task_dependent(p_id: int, c_id: int) -> int:
        if p_id < len(tasks) and c_id < len(tasks):
            parent_id = tasks[p_id].definition.id
            return int(parent_id in tasks[c_id].definition.dependencies)
        return 0

    task_features = np.array(
        [
            (
                feat_task_is_schedulable(t_id),
                feat_task_is_scheduled(t_id),
                feat_task_completion_time(t_id),
                feat_task_energy_consumption(t_id),
                feat_task_sla_penalty(t_id),
                feat_task_priority(t_id),
            )
            for t_id in range(N_TASK)
        ],
        dtype=np.float32,
    )
    vm_features = np.array(
        [
            [
                (
                    feat_vm_completion_time(v_id),
                    feat_task_vm_is_schedulable(t_id, v_id),
                    feat_task_vm_execution_time(t_id, v_id),
                    feat_task_vm_active_power_consumption(t_id, v_id),
                )
                for v_id in range(N_VM)
            ]
            for t_id in range(N_TASK)
        ],
        dtype=np.float32,
    )

    task_mask = np.array([feat_task_is_schedulable(t_id) for t_id in range(N_TASK)])
    vm_mask = np.array(
        [[feat_task_vm_is_schedulable(t_id, v_id) for v_id in range(N_VM)] for t_id in range(N_TASK)],
        dtype=np.int32,
    )
    task_dependencies_matrix = np.array(
        [[feat_task_task_dependent(p_id, c_id) for c_id in range(N_TASK)] for p_id in range(N_TASK)],
        dtype=np.int32,
    )

    return EnvObs(
        task_features=task_features,
        vm_features=vm_features,
        task_mask=task_mask,
        vm_mask=vm_mask,
        task_dependencies=task_dependencies_matrix,
    )


class GnnTaskEncoder(nn.Module):
    def __init__(self, hidden_dim: int, embedding_dim: int, device: torch.device) -> None:
        super().__init__()  # pyright: ignore[reportUnknownMemberType]
        self.device = device
        self.embedding_dim = embedding_dim
        self.network = GAT(
            in_channels=F_TASK,
            hidden_channels=hidden_dim,
            num_layers=3,
            out_channels=embedding_dim,
            heads=4,
            concat=False,
        ).to(device)

    def forward(self, task_features: torch.Tensor, dependencies: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        bsz = task_features.shape[0]
        task_features_flat = task_features.reshape(bsz * N_TASK, F_TASK)
        edge_indices: list[torch.Tensor] = []
        for i in range(bsz):
            edge_index = torch.nonzero(dependencies[i], as_tuple=False).T
            edge_indices.append(edge_index + N_TASK * i)
        edge_indices_flat = torch.cat(edge_indices, dim=1)
        task_encoding_flat: torch.Tensor = self.network(task_features_flat, edge_index=edge_indices_flat)
        task_encodings = task_encoding_flat.reshape(bsz, N_TASK, self.embedding_dim)
        task_pool = task_encodings.mean(dim=1)
        return task_encodings, task_pool


class GnnVmEncoder(nn.Module):
    def __init__(self, hidden_dim: int, embedding_dim: int, device: torch.device) -> None:
        super().__init__()  # pyright: ignore[reportUnknownMemberType]
        self.device = device
        self.embedding_dim = embedding_dim
        self.network = nn.Sequential(
            nn.Linear(F_VM, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, embedding_dim),
        ).to(device)

    def forward(self, vm_features: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        bsz = vm_features.shape[0]
        vm_features_flat = vm_features.reshape(bsz * N_VM, F_VM)
        vm_encoding_flat: torch.Tensor = self.network(vm_features_flat)
        vm_encoding = vm_encoding_flat.reshape(bsz, N_VM, self.embedding_dim)
        vm_pool = vm_encoding.mean(dim=1)
        return vm_encoding, vm_pool


class GnnDecoder(nn.Module):
    def __init__(self, hidden_dim: int, embedding_dim: int, device: torch.device) -> None:
        super().__init__()  # pyright: ignore[reportUnknownMemberType]
        self.device = device
        self.network = nn.Sequential(
            nn.Linear(3 * embedding_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, 1),
        ).to(device)

    def forward(
        self, encoding: torch.Tensor, mask: torch.Tensor, task_pool: torch.Tensor, vm_pool: torch.Tensor
    ) -> torch.Tensor:
        bsz = encoding.shape[0]
        num_x = encoding.shape[1]
        encoding_flat = encoding.reshape(bsz * num_x, -1)
        rep_task_pool = task_pool.repeat(num_x, 1)
        rep_vm_pool = vm_pool.repeat(num_x, 1)
        comb_encoding = torch.cat([encoding_flat, rep_task_pool, rep_vm_pool], dim=1)
        scores_flat: torch.Tensor = self.network(comb_encoding)
        scores = scores_flat.reshape(bsz, num_x)
        scores.masked_fill_(mask == 0, -1e8)
        return scores


class GnnAgentActor(nn.Module):
    def __init__(self, device: torch.device, embedding_dim: int = 32, hidden_dim: int = 64):
        super().__init__()  # pyright: ignore[reportUnknownMemberType]
        self.device = device
        self.task_encoder = GnnTaskEncoder(hidden_dim=hidden_dim, embedding_dim=embedding_dim, device=device)
        self.vm_encoder = GnnVmEncoder(hidden_dim=hidden_dim, embedding_dim=embedding_dim, device=device)
        self.task_decoder = GnnDecoder(hidden_dim=hidden_dim, embedding_dim=embedding_dim, device=device)
        self.vm_decoder = GnnDecoder(hidden_dim=hidden_dim, embedding_dim=embedding_dim, device=device)

    def forward(
        self, x: torch.Tensor, action: torch.Tensor | None = None
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        decoded_obs = _decode_env_obs_batched(x.to(self.device))
        bsz = decoded_obs.vm_features.shape[0]

        task_features = decoded_obs.task_features
        vm_features = decoded_obs.vm_features
        dependencies = decoded_obs.task_dependencies
        task_encoding, task_pool = self.task_encoder(task_features, dependencies)

        avg_vm_features = vm_features.mean(dim=1)
        _, avg_vm_pool = self.vm_encoder(avg_vm_features)

        task_mask = decoded_obs.task_mask
        task_logits: torch.Tensor = self.task_decoder(task_encoding, task_mask, task_pool, avg_vm_pool)
        task_probs = torch.softmax(task_logits, dim=1)
        task_dist = torch.distributions.Categorical(task_probs)
        chosen_task = task_dist.sample() if action is None else action // N_VM
        task_log_prob = task_dist.log_prob(chosen_task)  # pyright: ignore[reportUnknownVariableType]
        task_entropy = task_dist.entropy()  # pyright: ignore[reportUnknownVariableType]

        chosen_vm_features = vm_features[torch.arange(bsz), chosen_task]
        vm_encoding, vm_pool = self.vm_encoder(chosen_vm_features)

        chosen_vm_mask = decoded_obs.vm_mask[torch.arange(bsz), chosen_task]
        vm_logits: torch.Tensor = self.vm_decoder(vm_encoding, chosen_vm_mask, task_pool, vm_pool)
        vm_probs = torch.softmax(vm_logits, dim=1)
        vm_dist = torch.distributions.Categorical(vm_probs)
        chosen_vm = vm_dist.sample() if action is None else action % N_VM
        vm_log_prob = vm_dist.log_prob(chosen_vm)  # pyright: ignore[reportUnknownVariableType]
        vm_entropy = vm_dist.entropy()  # pyright: ignore[reportUnknownVariableType]

        chosen_action = chosen_task * N_VM + chosen_vm
        total_log_prob = task_log_prob + vm_log_prob  # pyright: ignore[reportUnknownVariableType]
        total_entropy = task_entropy + vm_entropy  # pyright: ignore[reportUnknownVariableType]
        return chosen_action, total_log_prob, total_entropy  # pyright: ignore[reportUnknownVariableType]


class GnnAgentCritic(nn.Module):
    def __init__(self, hidden_dim: int, embedding_dim: int, device: torch.device) -> None:
        super().__init__()  # pyright: ignore[reportUnknownMemberType]
        self.device = device
        self.task_encoder = GnnTaskEncoder(hidden_dim=hidden_dim, embedding_dim=embedding_dim, device=device)
        self.vm_encoder = GnnVmEncoder(hidden_dim=hidden_dim, embedding_dim=embedding_dim, device=device)
        self.network = nn.Sequential(
            nn.Linear(2 * embedding_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, 1),
        ).to(device)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        decoded_obs = _decode_env_obs_batched(x.to(self.device))
        task_features = decoded_obs.task_features
        dependencies = decoded_obs.task_dependencies
        _, task_pool = self.task_encoder(task_features, dependencies)
        avg_vm_features = decoded_obs.vm_features.mean(dim=1)
        _, avg_vm_pool = self.vm_encoder(avg_vm_features)
        comb_encoding = torch.cat([task_pool, avg_vm_pool], dim=1)
        state_value: torch.Tensor = self.network(comb_encoding)
        return state_value.squeeze(dim=-1)


class GnnAgent(nn.Module):
    def __init__(self, device: torch.device, embedding_dim: int = 8, hidden_dim: int = 64):
        super().__init__()  # pyright: ignore[reportUnknownMemberType]
        self.device = device
        self.actor = GnnAgentActor(hidden_dim=hidden_dim, embedding_dim=embedding_dim, device=device)
        self.critic = GnnAgentCritic(hidden_dim=hidden_dim, embedding_dim=embedding_dim, device=device)

    def get_action_and_value(
        self, x: torch.Tensor, action: torch.Tensor | None = None
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        chosen_action, log_prob, entropy = self.actor(x, action)
        value: torch.Tensor = self.critic(x)
        return chosen_action, log_prob, entropy, value


def _get_agent() -> GnnAgent:
    global _cached_agent_global
    if _cached_agent_global is not None:
        return _cached_agent_global

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    agent = GnnAgent(device=device)
    try:
        state = torch.load(  # pyright: ignore[reportUnknownMemberType]
            MODEL_PATH, weights_only=True, map_location=device
        )
    except TypeError:
        state = torch.load(MODEL_PATH, map_location=device)  # pyright: ignore[reportUnknownMemberType]
    agent.load_state_dict(state)
    agent.eval()
    _cached_agent_global = agent
    return agent


class DRLScheduler(SchedulerStrategy):
    async def schedule(self, workers: list[WorkerState], tasks: list[Task]) -> tuple[WorkerId, TaskId] | None:
        # Create a file of format of Input
        try:
            if not workers or not tasks:
                logger.info("No workers or tasks available for scheduling")
                return None

            logger.info(f"Scheduling with DRL strategy with {len(tasks)} tasks and {len(workers)} workers")
            obs = _build_obs(workers, tasks)
            encoded_obs = _encode_env_obs(obs)
            agent = _get_agent()
            logger.info(f"Encoded observation shape: {encoded_obs.shape}, device: {agent.device}")

            with torch.no_grad():
                encoded_obs_tensor = torch.tensor(encoded_obs, dtype=torch.float32, device=agent.device).unsqueeze(0)
                action, _, _, _ = agent.get_action_and_value(encoded_obs_tensor)

            action_idx = int(action.item())
            task_idx = action_idx // N_VM
            worker_idx = action_idx % N_VM
            logger.info(
                f"DRL Scheduler chose task_idx={task_idx} and worker_idx={worker_idx} from action_idx={action_idx} with {len(tasks)} tasks and {len(workers)} workers"
            )

            if task_idx < len(tasks) and worker_idx < len(workers):
                task = tasks[task_idx]
                worker = workers[worker_idx]
                if (
                    task.state.is_schedulable
                    and not task.state.is_scheduled
                    and worker.is_ready
                    and worker.is_compatible(task)
                ):
                    return worker.id, task.definition.id

            return None
        except Exception as e:
            logger.error(f"Error in DRL Scheduler: {e}")
            return None
