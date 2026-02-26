import json
from typing import Any
import sys

# ---------- Load JSON ----------
file_name = sys.argv[1] if len(sys.argv) > 1 else "tasks_dump.json"
with open(file_name, "r") as f:
    tasks: list[dict[str, Any]] = json.load(f)


# ---------- Metric Calculation ----------
def compute_metrics(tasks: list[dict[str, Any]]) -> tuple[float, float, float]:
    start_times: list[float] = []
    completion_times: list[float] = []
    total_energy = 0.0
    total_qos_penalty = 0.0

    for task in tasks:
        state = task.get("state", {})

        # consider only executed tasks
        if state.get("is_scheduled", False):
            start = state.get("started_at")
            end = state.get("completed_at")

            if start is not None and end is not None:
                start_times.append(start)
                completion_times.append(end)

            total_energy += state.get("energy_consumed", 0.0)
            total_qos_penalty += state.get("qos_penalty", 0.0)

    # Makespan calculation
    if start_times and completion_times:
        makespan = max(completion_times) - min(start_times)
    else:
        makespan = 0.0

    return makespan, total_energy, total_qos_penalty


# ---------- Run ----------
makespan, energy, qos_penalty = compute_metrics(tasks)

print(f"Makespan: {makespan:.4f} seconds")
print(f"Total Energy Consumption: {energy:.4f}")
print(f"Total QoS Penalty: {qos_penalty:.4f}")

# kdsuneraavinash@altair ~/P/P/pluggable-scheduler (master)> uv run dump_reader.py tasks_dump_drl.json
# Makespan: 370.3899 seconds
# Total Energy Consumption: 2033103.9306
# Total QoS Penalty: 7705.2847
# kdsuneraavinash@altair ~/P/P/pluggable-scheduler (master)> uv run dump_reader.py tasks_dump_heft.json
# Makespan: 367.8012 seconds
# Total Energy Consumption: 2167853.3200
# Total QoS Penalty: 15548.3310
# kdsuneraavinash@altair ~/P/P/pluggable-scheduler (master)> uv run dump_reader.py tasks_dump_random.json
# Makespan: 545.2233 seconds
# Total Energy Consumption: 3985176.5566
# Total QoS Penalty: 14949.0217
