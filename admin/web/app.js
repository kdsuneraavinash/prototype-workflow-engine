const hostsTable = document.getElementById("hosts-table").querySelector("tbody");
const vmsTable = document.getElementById("vms-table").querySelector("tbody");
const workflowsTable = document.getElementById("workflows-table").querySelector("tbody");
const tasksTable = document.getElementById("tasks-table").querySelector("tbody");
const jsonPreview = document.getElementById("json-preview");
const validateResult = document.getElementById("validate-result");
const localErrors = document.getElementById("local-errors");
const fileInput = document.getElementById("file-input");
const setupVisual = document.getElementById("setup-visual");
const tabButtons = Array.from(document.querySelectorAll(".tab-btn"));
const tabPanels = Array.from(document.querySelectorAll(".tab-panel"));
const tabActions = Array.from(document.querySelectorAll(".tab-action"));
const vmStatus = document.getElementById("vm-status");
const engineStatus = document.getElementById("engine-status");
const engineAlgo = document.getElementById("engine-algo");

const sampleData = {
  key: "session-1",
  preference: { makespan: 1, energy_consumption: 1, sla_penalty: 1 },
  hosts: [
    {
      id: 0,
      cores: 16,
      cpu_speed_mips: 160000,
      power_idle_watt: 90,
      power_peak_watt: 320,
      actual_cpu_speed_mips: 160000,
      actual_power_idle_watt: 90,
      actual_power_peak_watt: 320,
    },
  ],
  vms: [
    {
      id: 0,
      host_id: 0,
      cpu_speed_mips: 8000,
      memory_gb: 8,
      core_count: 4,
      actual_cpu_speed_mips: 8000,
    },
    {
      id: 1,
      host_id: 0,
      cpu_speed_mips: 6000,
      memory_gb: 4,
      core_count: 2,
      actual_cpu_speed_mips: 6000,
    },
  ],
  workflows: [
    { id: 0, arrival_time: 0, priority: 1 },
  ],
  tasks: [
    {
      id: 0,
      workflow_id: 0,
      command: "echo 'task-0'",
      length: 12000,
      child_ids: [1],
      req_memory_gb: 2,
      req_core_count: 1,
      actual_length: 12000,
    },
    {
      id: 1,
      workflow_id: 0,
      command: "echo 'task-1'",
      length: 15000,
      child_ids: [],
      req_memory_gb: 4,
      req_core_count: 2,
      actual_length: 15000,
    },
  ],
  vm_events: [],
};

function createRow(templateId, table, values) {
  const template = document.getElementById(templateId);
  const clone = template.content.firstElementChild.cloneNode(true);
  const inputs = clone.querySelectorAll("input");
  inputs.forEach((input) => {
    const field = input.dataset.field;
    if (values && field in values) {
      input.value = values[field];
    }
    input.addEventListener("input", updatePreview);
  });
  clone.querySelector("[data-action='remove']").addEventListener("click", () => {
    clone.remove();
    updatePreview();
  });
  table.appendChild(clone);
}

function getRows(table) {
  return Array.from(table.querySelectorAll("tr[data-row]"));
}

function parseNumber(value) {
  if (value === "") {
    return 0;
  }
  const parsed = Number(value);
  return Number.isNaN(parsed) ? 0 : parsed;
}

function readTable(table, fields) {
  return getRows(table).map((row) => {
    const data = {};
    fields.forEach((field) => {
      const input = row.querySelector(`[data-field='${field}']`);
      if (!input) {
        return;
      }
      if (field === "child_ids") {
        const raw = input.value.trim();
        data.child_ids = raw ? raw.split(",").map((id) => parseNumber(id.trim())) : [];
        return;
      }
      if (field === "command") {
        data.command = input.value.trim() || null;
        return;
      }
      data[field] = parseNumber(input.value);
    });
    return data;
  });
}

function buildPayload() {
  const preference = {
    makespan: parseNumber(document.getElementById("pref-makespan").value),
    energy_consumption: parseNumber(document.getElementById("pref-energy").value),
    sla_penalty: parseNumber(document.getElementById("pref-sla").value),
  };

  const key = document.getElementById("input-key").value.trim() || "session-1";

  const hosts = readTable(hostsTable, ["id", "cores", "cpu_speed_mips", "power_idle_watt", "power_peak_watt"]).map(
    (host) => ({
      ...host,
      actual_cpu_speed_mips: host.cpu_speed_mips,
      actual_power_idle_watt: host.power_idle_watt,
      actual_power_peak_watt: host.power_peak_watt,
    })
  );

  const vms = readTable(vmsTable, ["id", "host_id", "cpu_speed_mips", "memory_gb", "core_count"]).map((vm) => ({
    ...vm,
    actual_cpu_speed_mips: vm.cpu_speed_mips,
  }));

  const workflows = readTable(workflowsTable, ["id", "arrival_time", "priority"]);

  const tasks = readTable(tasksTable, [
    "id",
    "workflow_id",
    "length",
    "child_ids",
    "req_memory_gb",
    "req_core_count",
    "command",
  ]).map((task) => ({
    ...task,
    actual_length: task.length,
  }));

  return {
    key,
    preference,
    workflows,
    tasks,
    vms,
    hosts,
    vm_events: [],
  };
}

function renderPayload() {
  const payload = buildPayload();
  jsonPreview.textContent = JSON.stringify(payload, null, 2);
  return payload;
}

function clearTables() {
  [hostsTable, vmsTable, workflowsTable, tasksTable].forEach((table) => {
    table.innerHTML = "";
  });
}

function loadSample(data) {
  clearTables();
  data.hosts.forEach((host) => createRow("row-host", hostsTable, host));
  data.vms.forEach((vm) => createRow("row-vm", vmsTable, vm));
  data.workflows.forEach((wf) => createRow("row-workflow", workflowsTable, wf));
  data.tasks.forEach((task) => {
    createRow("row-task", tasksTable, {
      ...task,
      child_ids: task.child_ids.join(","),
    });
  });
  document.getElementById("pref-makespan").value = data.preference.makespan;
  document.getElementById("pref-energy").value = data.preference.energy_consumption;
  document.getElementById("pref-sla").value = data.preference.sla_penalty;
  document.getElementById("input-key").value = data.key;
  updatePreview();
}

function loadFromJson(payload) {
  if (!payload || typeof payload !== "object") {
    throw new Error("Invalid JSON payload.");
  }
  const data = {
    key: payload.key || "session-1",
    preference: payload.preference || { makespan: 1, energy_consumption: 1, sla_penalty: 1 },
    hosts: payload.hosts || [],
    vms: payload.vms || [],
    workflows: payload.workflows || [],
    tasks: payload.tasks || [],
  };
  loadSample(data);
}

function localValidate(payload) {
  const errors = [];
  const hostIds = new Set(payload.hosts.map((h) => h.id));
  const workflowIds = new Set(payload.workflows.map((w) => w.id));

  payload.vms.forEach((vm) => {
    if (!hostIds.has(vm.host_id)) {
      errors.push(`VM ${vm.id} references missing host ${vm.host_id}.`);
    }
  });

  const tasksByWorkflow = new Map();
  payload.tasks.forEach((task) => {
    if (!workflowIds.has(task.workflow_id)) {
      errors.push(`Task ${task.id} references missing workflow ${task.workflow_id}.`);
    }
    const list = tasksByWorkflow.get(task.workflow_id) || [];
    list.push(task.id);
    tasksByWorkflow.set(task.workflow_id, list);
  });

  payload.tasks.forEach((task) => {
    const validIds = new Set(tasksByWorkflow.get(task.workflow_id) || []);
    task.child_ids.forEach((childId) => {
      if (!validIds.has(childId)) {
        errors.push(`Task ${task.id} has child ${childId} not in workflow ${task.workflow_id}.`);
      }
    });
  });

  return errors;
}

function updatePreview() {
  const payload = renderPayload();
  const errors = localValidate(payload);
  localErrors.textContent = errors.length ? errors.join("\n") : "";
}

function renderVisualization(payload) {
  setupVisual.innerHTML = "";
  const grid = document.createElement("div");
  grid.className = "visual-grid";

  const hostCol = document.createElement("div");
  hostCol.className = "visual-column";
  const hostTitle = document.createElement("h3");
  hostTitle.textContent = "Hosts & VMs";
  hostCol.appendChild(hostTitle);

  if (payload.hosts.length === 0) {
    const empty = document.createElement("div");
    empty.className = "visual-card muted";
    empty.textContent = "No hosts defined.";
    hostCol.appendChild(empty);
  } else {
    const vmsByHost = new Map();
    payload.vms.forEach((vm) => {
      const list = vmsByHost.get(vm.host_id) || [];
      list.push(vm);
      vmsByHost.set(vm.host_id, list);
    });

    payload.hosts.forEach((host) => {
      const card = document.createElement("div");
      card.className = "visual-card";
      const title = document.createElement("strong");
      title.textContent = `Host ${host.id}`;
      card.appendChild(title);

      const meta = document.createElement("div");
      meta.className = "pill-row";
      meta.appendChild(makePill(`${host.cores} cores`, "accent"));
      meta.appendChild(makePill(`${host.cpu_speed_mips} MIPS`, "accent"));
      meta.appendChild(makePill(`${host.power_peak_watt} W peak`, "warm"));
      card.appendChild(meta);

      const vmRow = document.createElement("div");
      vmRow.className = "pill-row";
      const hostVms = vmsByHost.get(host.id) || [];
      if (hostVms.length === 0) {
        vmRow.appendChild(makePill("No VMs", ""));
      } else {
        hostVms.forEach((vm) => {
          vmRow.appendChild(makePill(`VM ${vm.id} · ${vm.core_count}c · ${vm.memory_gb}GB`, "accent"));
        });
      }
      card.appendChild(vmRow);
      hostCol.appendChild(card);
    });
  }

  const taskCol = document.createElement("div");
  taskCol.className = "visual-column";
  const taskTitle = document.createElement("h3");
  taskTitle.textContent = "Workflows & Tasks";
  taskCol.appendChild(taskTitle);

  if (payload.workflows.length === 0) {
    const empty = document.createElement("div");
    empty.className = "visual-card muted";
    empty.textContent = "No workflows defined.";
    taskCol.appendChild(empty);
  } else {
    const tasksByWorkflow = new Map();
    payload.tasks.forEach((task) => {
      const list = tasksByWorkflow.get(task.workflow_id) || [];
      list.push(task);
      tasksByWorkflow.set(task.workflow_id, list);
    });

    payload.workflows.forEach((workflow) => {
      const card = document.createElement("div");
      card.className = "visual-card";
      const title = document.createElement("strong");
      title.textContent = `Workflow ${workflow.id}`;
      card.appendChild(title);

      const meta = document.createElement("div");
      meta.className = "pill-row";
      meta.appendChild(makePill(`Arrival ${workflow.arrival_time}`, "accent"));
      meta.appendChild(makePill(`Priority ${workflow.priority}`, "warm"));
      card.appendChild(meta);

      const tasks = tasksByWorkflow.get(workflow.id) || [];
      if (tasks.length === 0) {
        const empty = document.createElement("div");
        empty.className = "pill-row";
        empty.appendChild(makePill("No tasks", ""));
        card.appendChild(empty);
      } else {
        const dag = renderDag(workflow.id, tasks);
        card.appendChild(dag);
      }
      taskCol.appendChild(card);
    });
  }

  grid.appendChild(hostCol);
  grid.appendChild(taskCol);
  setupVisual.appendChild(grid);
}

function makePill(label, variant) {
  const pill = document.createElement("span");
  pill.className = `pill ${variant}`.trim();
  pill.textContent = label;
  return pill;
}

function renderDag(workflowId, tasks) {
  const dagWrap = document.createElement("div");
  dagWrap.className = "dag";

  const { nodes, edges, levels } = buildDagLayout(tasks);
  const colGap = 120;
  const rowGap = 60;
  const nodeWidth = 54;
  const nodeHeight = 26;

  const width = Math.max(360, (levels.length - 1) * colGap + 140);
  const maxRows = Math.max(...levels.map((level) => level.length));
  const height = Math.max(140, maxRows * rowGap + 40);

  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("aria-label", `Workflow ${workflowId} DAG`);

  const defs = document.createElementNS("http://www.w3.org/2000/svg", "defs");
  const marker = document.createElementNS("http://www.w3.org/2000/svg", "marker");
  marker.setAttribute("id", "arrow");
  marker.setAttribute("markerWidth", "6");
  marker.setAttribute("markerHeight", "6");
  marker.setAttribute("refX", "5");
  marker.setAttribute("refY", "3");
  marker.setAttribute("orient", "auto");
  const markerPath = document.createElementNS("http://www.w3.org/2000/svg", "path");
  markerPath.setAttribute("d", "M0,0 L6,3 L0,6 Z");
  markerPath.setAttribute("fill", "rgba(23, 22, 26, 0.45)");
  marker.appendChild(markerPath);
  defs.appendChild(marker);
  svg.appendChild(defs);

  edges.forEach((edge) => {
    const from = nodes.get(edge.from);
    const to = nodes.get(edge.to);
    if (!from || !to) {
      return;
    }
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    const x1 = from.x + nodeWidth;
    const y1 = from.y + nodeHeight / 2;
    const x2 = to.x;
    const y2 = to.y + nodeHeight / 2;
    const mid = (x1 + x2) / 2;
    path.setAttribute("d", `M ${x1} ${y1} C ${mid} ${y1}, ${mid} ${y2}, ${x2} ${y2}`);
    path.setAttribute("class", "dag-edge");
    svg.appendChild(path);
  });

  nodes.forEach((node) => {
    const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    rect.setAttribute("x", `${node.x}`);
    rect.setAttribute("y", `${node.y}`);
    rect.setAttribute("width", `${nodeWidth}`);
    rect.setAttribute("height", `${nodeHeight}`);
    rect.setAttribute("rx", "8");
    rect.setAttribute("class", `dag-node ${node.isRoot ? "dag-node-accent" : ""}`.trim());
    svg.appendChild(rect);

    const label = document.createElementNS("http://www.w3.org/2000/svg", "text");
    label.setAttribute("x", `${node.x + nodeWidth / 2}`);
    label.setAttribute("y", `${node.y + nodeHeight / 2 + 4}`);
    label.setAttribute("text-anchor", "middle");
    label.setAttribute("class", "dag-label");
    label.textContent = `T${node.id}`;
    svg.appendChild(label);
  });

  dagWrap.appendChild(svg);
  return dagWrap;
}

function buildDagLayout(tasks) {
  const byId = new Map();
  tasks.forEach((task) => {
    byId.set(task.id, { task, parents: new Set(), children: new Set() });
  });

  tasks.forEach((task) => {
    task.child_ids.forEach((childId) => {
      if (!byId.has(childId)) {
        return;
      }
      byId.get(task.id).children.add(childId);
      byId.get(childId).parents.add(task.id);
    });
  });

  const indegree = new Map();
  byId.forEach((value, id) => {
    indegree.set(id, value.parents.size);
  });

  const queue = [];
  indegree.forEach((count, id) => {
    if (count === 0) {
      queue.push(id);
    }
  });

  const order = [];
  while (queue.length) {
    const id = queue.shift();
    order.push(id);
    byId.get(id).children.forEach((childId) => {
      const next = indegree.get(childId) - 1;
      indegree.set(childId, next);
      if (next === 0) {
        queue.push(childId);
      }
    });
  }

  const levels = [];
  const levelById = new Map();
  order.forEach((id) => {
    const parents = byId.get(id).parents;
    let level = 0;
    parents.forEach((parentId) => {
      level = Math.max(level, (levelById.get(parentId) || 0) + 1);
    });
    levelById.set(id, level);
    if (!levels[level]) {
      levels[level] = [];
    }
    levels[level].push(id);
  });

  // For cycles or disconnected nodes, ensure they appear.
  if (order.length !== byId.size) {
    byId.forEach((_value, id) => {
      if (!levelById.has(id)) {
        const level = levels.length;
        levelById.set(id, level);
        levels[level] = [id];
      }
    });
  }

  const nodes = new Map();
  const edges = [];
  const colGap = 120;
  const rowGap = 60;
  const nodeWidth = 54;
  const nodeHeight = 26;
  const padding = { x: 20, y: 20 };

  levels.forEach((level, col) => {
    level.forEach((id, row) => {
      nodes.set(id, {
        id,
        x: padding.x + col * colGap,
        y: padding.y + row * rowGap,
        isRoot: byId.get(id).parents.size === 0,
      });
    });
  });

  byId.forEach((value, id) => {
    value.children.forEach((childId) => {
      edges.push({ from: id, to: childId });
    });
  });

  return { nodes, edges, levels, nodeWidth, nodeHeight };
}

async function submitPayload() {
  validateResult.textContent = "Submitting...";
  validateResult.className = "status";
  const payload = buildPayload();
  try {
    const response = await fetch("/api/submit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || "Submission failed");
    }
    validateResult.textContent = "Submitted successfully.";
  } catch (error) {
    validateResult.textContent = `Submit failed: ${error.message}`;
    validateResult.className = "status error";
  }
}

async function validatePayload() {
  validateResult.textContent = "Validating...";
  validateResult.className = "status";
  const payload = buildPayload();
  try {
    const response = await fetch("/api/validate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || "Validation failed");
    }
    validateResult.textContent = "Server validation passed.";
  } catch (error) {
    validateResult.textContent = `Validation failed: ${error.message}`;
    validateResult.className = "status error";
  }
}

async function startVms() {
  vmStatus.textContent = "Starting VMs...";
  const payload = buildPayload();
  try {
    const response = await fetch("/api/workers/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || "Failed to start VMs");
    }
    const started = data.started || [];
    const running = data.already_running || [];
    vmStatus.textContent = `VMs running: ${[...started, ...running].length}`;
  } catch (error) {
    vmStatus.textContent = `Start failed: ${error.message}`;
  }
}

async function stopVms() {
  vmStatus.textContent = "Stopping VMs...";
  try {
    const response = await fetch("/api/workers/stop", { method: "POST" });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || "Failed to stop VMs");
    }
    const stopped = data.stopped || [];
    vmStatus.textContent = stopped.length ? `Stopped ${stopped.length} VMs` : "VMs stopped";
  } catch (error) {
    vmStatus.textContent = `Stop failed: ${error.message}`;
  }
}

async function startEngine() {
  engineStatus.textContent = "Starting engine...";
  try {
    const response = await fetch("/api/engine/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ algorithm: engineAlgo.value }),
    });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || "Failed to start engine");
    }
    if (data.already_running) {
      engineStatus.textContent = "Engine already running";
      return;
    }
    engineStatus.textContent = `Engine running (${data.algorithm})`;
  } catch (error) {
    engineStatus.textContent = `Start failed: ${error.message}`;
  }
}

function exportJson() {
  const payload = buildPayload();
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "workflow.json";
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function refreshGantt() {
  const image = document.getElementById("gantt-image");
  const status = document.getElementById("gantt-status");
  const ts = Date.now();
  image.onload = () => {
    status.textContent = `Updated ${new Date().toLocaleTimeString()}`;
  };
  image.onerror = () => {
    status.textContent = "gantt.png not found. Start the engine.";
  };
  image.src = `/api/gantt?ts=${ts}`;
}

function wireButtons() {
  document.getElementById("add-host").addEventListener("click", () => {
    createRow("row-host", hostsTable, { id: getRows(hostsTable).length });
    updatePreview();
  });
  document.getElementById("add-vm").addEventListener("click", () => {
    createRow("row-vm", vmsTable, { id: getRows(vmsTable).length, host_id: 0 });
    updatePreview();
  });
  document.getElementById("add-workflow").addEventListener("click", () => {
    createRow("row-workflow", workflowsTable, { id: getRows(workflowsTable).length, arrival_time: 0, priority: 0 });
    updatePreview();
  });
  document.getElementById("add-task").addEventListener("click", () => {
    createRow("row-task", tasksTable, {
      id: getRows(tasksTable).length,
      workflow_id: 0,
      length: 10000,
      child_ids: "",
      req_memory_gb: 1,
      req_core_count: 1,
      command: "echo 'task'",
    });
    updatePreview();
  });
  document.getElementById("btn-submit").addEventListener("click", submitPayload);
  document.getElementById("btn-validate").addEventListener("click", validatePayload);
  document.getElementById("btn-export").addEventListener("click", exportJson);
  document.getElementById("btn-load-sample").addEventListener("click", () => loadSample(sampleData));
  document.getElementById("btn-visualize").addEventListener("click", () => {
    const payload = buildPayload();
    renderVisualization(payload);
  });
  document.getElementById("btn-start-vms").addEventListener("click", startVms);
  document.getElementById("btn-stop-vms").addEventListener("click", stopVms);
  document.getElementById("btn-start-engine").addEventListener("click", startEngine);
  document.getElementById("btn-clear").addEventListener("click", () => {
    clearTables();
    updatePreview();
  });
  document.getElementById("btn-refresh").addEventListener("click", refreshGantt);
  fileInput.addEventListener("change", async (event) => {
    const file = event.target.files[0];
    if (!file) {
      return;
    }
    try {
      const text = await file.text();
      const payload = JSON.parse(text);
      loadFromJson(payload);
      validateResult.textContent = "Loaded JSON file.";
      validateResult.className = "status";
    } catch (error) {
      validateResult.textContent = `Failed to load JSON: ${error.message}`;
      validateResult.className = "status error";
    } finally {
      event.target.value = "";
    }
  });
}

function init() {
  wireButtons();
  loadSample(sampleData);
  refreshGantt();
  setInterval(refreshGantt, 2000);
  setActiveTab("visualizer");
}

init();

function setActiveTab(tabName) {
  tabButtons.forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  tabPanels.forEach((panel) => {
    panel.classList.toggle("active", panel.dataset.tabPanel === tabName);
  });
  tabActions.forEach((action) => {
    action.classList.toggle("active", action.dataset.tabAction === tabName);
  });
}

tabButtons.forEach((btn) => {
  btn.addEventListener("click", () => {
    setActiveTab(btn.dataset.tab);
  });
});
