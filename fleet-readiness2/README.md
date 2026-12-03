# Fleet Readiness & Autonomous Maintenance (Watsonx Orchestrate)

A 4-Agent collaborative system for fleet telemetry diagnostics, technical manual RAG retrieval, parts inventory check, and persistent maintenance work order dispatching.

---

## 1. Directory Structure

```
fleet-readiness2/
├── architecture_pipeline.md     # Full architectural specification
├── data/
│   ├── fleet_data.csv           # Vehicle telemetry, sensor readings & active faults
│   ├── parts_inventory.csv      # Spare parts inventory, quantities, and bin locations
│   ├── maintenance_orders.csv   # Work order ledger (updated upon human approval)
│   └── seed/                    # Pristine copies of the 3 CSVs (restored by reset_data.py)
├── manuals/
│   ├── engine_sop_manual.txt    # Engine cooling & lubrication SOPs
│   ├── hydraulic_sop_manual.txt # Hydraulic & turret actuator SOPs
│   └── transmission_sop_manual.txt # Heavy transmission overhaul SOPs
├── wxo_tools.py                 # All agent tools (telemetry, manuals RAG, logistics); single source of logic
├── agents/                      # Orchestrate agent YAMLs (supervisor + 3 specialists)
├── supervisor_orchestrator.py   # Local supervisor coordination & HITL approval loop
├── server.py                    # REST API service + chatbot UI (port 8004)
├── reset_data.py                # Restores data/*.csv from data/seed/ before a demo
├── requirements-local.txt       # Local venv packages (server + orchestrate CLI); not uploaded
├── deploy_to_orchestrate.sh     # Imports tools (wxo_tools.py + data/ + manuals/) and agents
└── README.md
```

---

## 2. Quick Local Verification

This folder is self-contained. Create its own environment once (run from the repo root):

```bash
python3 -m venv fleet-readiness2/.venv
fleet-readiness2/.venv/bin/pip install -r fleet-readiness2/requirements-local.txt
source fleet-readiness2/.venv/bin/activate
```

The tools themselves need only the standard library; the venv provides `fastapi`/`uvicorn` for `server.py`
and the `orchestrate` CLI for deployment. Local scripts work with or without the IBM ADK installed.

You can test the entire 4-agent workflow locally in seconds:

```bash
# Run the Supervisor Orchestrator (demonstrates Agents 1, 2, 3 + HITL approval)
python3 fleet-readiness2/supervisor_orchestrator.py
```

Approving a work order permanently edits `data/*.csv` (V-12 gets repaired, parts are deducted,
a work order is appended). Restore the original demo state before each run:

```bash
python3 fleet-readiness2/reset_data.py
```

---

## 3. Connecting to Watsonx Orchestrate (`wesee2`)

### Step 3.1: Activate Your Environment
Run the following in your terminal:
```bash
orchestrate env add -n wesee2 -u https://api.ca-tor.watson-orchestrate.cloud.ibm.com/instances/ad6ea57a-95e9-45e1-8364-33a1cc17d0f3 --type ibm_iam --activate
```

### Step 3.2: Import the Agent Tools
The tool functions in [`fleet-readiness2/wxo_tools.py`](fleet-readiness2/wxo_tools.py) are pure Python standard library functions with explicit typing and docstrings, decorated with `@tool`. Import them (and the agents) with `bash fleet-readiness2/deploy_to_orchestrate.sh`.

---

## 4. Agent Configuration in Watsonx Orchestrate

Create **1 Supervisor Agent** and **3 Specialized Agents** in Orchestrate:

### 1. Supervisor Agent (Orchestrator)
- **Role:** Fleet Operations Supervisor.
- **Instruction Prompt:**
  > "You coordinate fleet maintenance. When given a vehicle ID:
  > 1. Call Agent 1 to check telemetry and active error codes.
  > 2. If a fault exists, call Agent 2 to retrieve the repair SOP and required parts list.
  > 3. Call Agent 3 to verify parts stock and calculate readiness.
  > 4. Present the complete assessment to the user and request explicit confirmation: 'Do you approve dispatching this Work Order?'
  > 5. Only after the user confirms approval, call Agent 3's `execute_approved_work_order` tool to update files and dispatch the work order."

### 2. Agent 1: Telemetry & Diagnostics Agent
- **Bound Tools:** `get_vehicle_telemetry`, `list_fleet_vehicles`.
- **Data Source:** [`fleet_data.csv`](fleet-readiness2/data/fleet_data.csv).

### 3. Agent 2: Technical Manuals RAG Agent
- **Bound Tools:** `retrieve_repair_sop`.
- **Data Source:** Local technical manual files in [`manuals/`](fleet-readiness2/manuals/).

### 4. Agent 3: Logistics & Action Agent
- **Bound Tools:** `get_part_inventory_stock`, `assess_parts_and_readiness`, `execute_approved_work_order`.
- **Data Source:** [`parts_inventory.csv`](fleet-readiness2/data/parts_inventory.csv), [`maintenance_orders.csv`](fleet-readiness2/data/maintenance_orders.csv), [`fleet_data.csv`](fleet-readiness2/data/fleet_data.csv).
