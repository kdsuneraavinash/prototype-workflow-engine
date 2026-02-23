# Implementation Description

This document describes the implementation of the pluggable scheduler prototype in this repository. The description is intended to be suitable as a thesis section and focuses on architecture, data flow, and key design decisions. The scheduler is assumed to invoke a reinforcement learning (RL) inference module to select the next `(worker, task)` assignment.

**Scope and Assumptions**
- The system targets event-driven scheduling of workflow tasks across distributed workers.
- The scheduling strategy is pluggable and, for the purpose of this document, is an RL-based inference policy that selects the next assignment.
- Workers execute tasks in a mocked fashion (sleep based on estimated CPU speed) to allow controlled evaluation of scheduling behavior.

**Architecture Overview**
The system is organized as three asynchronous services communicating via RabbitMQ:
- `Engine`: central scheduler that tracks tasks and worker states, invokes the scheduling strategy, and emits start commands.
- `Worker`: executes tasks and sends completion and status updates to the engine.
- `Submitter`: loads workflow inputs and sends a submission event to the engine.

A connector abstraction isolates message transport, enabling replacement of RabbitMQ without changing engine or worker logic.

**Component Responsibilities**
- **Engine Core** (`engine/core.py`):
  - Maintains in-memory state for tasks and workers.
  - Consumes events (`worker_registration`, `worker_update`, `task_completion`, `workflow_submission`).
  - Marks tasks schedulable once all dependencies complete.
  - Invokes the scheduler to select a `(worker_id, task_id)` pair.
  - Emits `start_task` commands to workers.

- **Scheduler Strategy** (`engine/core.py`, `engine/strategies/*`):
  - Defines a single async method: `schedule(workers, tasks) -> (WorkerId, TaskId) | None`.
  - In this thesis setting, the strategy is an RL inference policy that scores candidate assignments based on the current system state and returns the best action.

- **Worker Core** (`worker/core.py`):
  - Consumes `start_task` commands.
  - Simulates execution time and energy usage using task length and worker properties.
  - Emits `task_completion` events to the engine.

- **Connector** (`connector/core.py`, `connector/rabbitmq.py`):
  - Provides queues for the engine and each worker.
  - Supports engine-to-worker commands and worker-to-engine events.

- **Submitter** (`admin/admin.py`):
  - Parses workflow input JSON into task definitions and dependencies.
  - Sends a `workflow_submission` event to the engine.

- **Visualization** (`engine/runner.py`):
  - Renders a live Gantt chart (`gantt.png`) to visualize task execution by worker.

**Data Model**
The system uses Pydantic models for validation and serialization:
- **TaskDefinition**: ID, priority, dependencies, estimated length, and resource requirements.
- **TaskState**: schedulability, scheduling status, execution metadata, energy consumed, and QoS penalty.
- **WorkerProperties**: CPU speed, core count, memory, and estimated power rate.
- **Events/Commands**: JSON-serializable envelopes for engine-worker communication.

**Execution Flow**
1. **Workflow submission**: The submitter reads a JSON workflow, expands tasks into `TaskDefinition` objects, and sends a `workflow_submission` event.
2. **Registration and updates**: Each worker sends a `worker_registration` event and periodic `worker_update` events with properties.
3. **Scheduling loop**:
   - The engine ingests events and updates internal state.
   - Dependencies are resolved to mark tasks as schedulable.
   - The scheduler is invoked to select an assignment.
   - The engine emits a `start_task` command to the selected worker.
4. **Execution and completion**: The worker simulates execution time and emits a `task_completion` event, including energy consumed.
5. **Continuous rescheduling**: The engine re-triggers scheduling on events and on a periodic timer.

**RL-Based Scheduling (Assumed)**
The scheduler is assumed to be an RL inference module that maps the current system state to an action:
- **State representation** (conceptual):
  - Task queue features (priority, remaining dependencies, estimated length).
  - Worker features (CPU speed, memory, current load).
  - System-level metrics (elapsed time, energy accumulation, QoS penalty trends).
- **Action**: selection of a valid `(worker_id, task_id)` pair.
- **Reward** (conceptual): weighted combination of makespan, energy consumption, and QoS/SLA penalty.
- **Integration point**: replace the scheduling strategy in `engine/core.py` with an RL policy that implements the `schedule` method.

This design isolates RL inference from the rest of the system and allows direct comparison against baseline heuristics by swapping the strategy.

**Design Decisions and Rationale**
- **Event-driven architecture**: decouples engine and workers, enabling independent scaling and failure isolation.
- **Pluggable scheduler interface**: isolates decision logic for easy replacement with RL or heuristic policies.
- **Strongly typed models**: Pydantic ensures consistent serialization and validation across services.
- **Task dependency handling**: explicit dependency tracking to enforce workflow correctness in a DAG setting.
- **Asynchronous runtime**: asyncio simplifies concurrent message handling and periodic scheduling triggers.
- **Lightweight execution model**: simulated execution focuses evaluation on scheduling policy rather than actual computation.
- **Observable behavior**: periodic Gantt chart generation supports qualitative inspection of scheduling outcomes.

**Limitations (Current Prototype)**
- No persistence; all state is in-memory.
- No retries, backoff, or fault-tolerant mechanisms for message delivery.
- Single-engine assumption; no leader election or sharding.
- Resource usage is estimated, not measured.
- Security and multi-tenant isolation are out of scope.

**Extensibility**
- Additional connectors can be added by implementing `CoreConnector`.
- Additional scheduling strategies can be added under `engine/strategies/`.
- The worker execution model can be replaced with real task execution while keeping the same command/event interface.
