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
│   └── maintenance_orders.csv   # Work order ledger (updated upon human approval)
├── manuals/
│   ├── engine_sop_manual.txt    # Engine cooling & lubrication SOPs
│   ├── hydraulic_sop_manual.txt # Hydraulic & turret actuator SOPs
│   └── transmission_sop_manual.txt # Heavy transmission overhaul SOPs
├── tools/
│   ├── telemetry_tool.py        # Agent 1: Reads fleet telemetry CSV & diagnoses faults
│   ├── manuals_rag_tool.py      # Agent 2: Local RAG retriever over technical manuals
│   └── logistics_tool.py        # Agent 3: Checks stock, calculates readiness, updates files
├── supervisor_orchestrator.py   # Supervisor Agent coordination & HITL approval loop
├── server.py                    # REST API service exposing agent tools
├── openapi_spec.json            # OpenAPI 3.0 specification for Watsonx Orchestrate import
└── README.md
```

---

## 2. Quick Local Verification

You can test the entire 4-agent workflow locally in seconds:

```bash
# Run the Supervisor Orchestrator (demonstrates Agents 1, 2, 3 + HITL approval)
python3 fleet-readiness2/supervisor_orchestrator.py
```

---

## 3. Connecting to Watsonx Orchestrate (`wesee2`)

### Step 3.1: Activate Your Environment
Run the following in your terminal:
```bash
orchestrate env add -n wesee2 -u https://api.ca-tor.watson-orchestrate.cloud.ibm.com/instances/ad6ea57a-95e9-45e1-8364-33a1cc17d0f3 --type ibm_iam --activate
```

### Step 3.2: Expose / Import the Agent Tools
You have two straightforward methods to import into Orchestrate:

#### Method A: Direct OpenAPI Skill Import (Recommended)
1. Start the local server:
   ```bash
   python3 -m pip install fastapi uvicorn
   python3 fleet-readiness2/server.py
   ```
2. In Watsonx Orchestrate UI:
   - Navigate to **Skill Studio** $\rightarrow$ **Add Skill** $\rightarrow$ **Import from OpenAPI Spec**.
   - Upload [`fleet-readiness2/openapi_spec.json`](fleet-readiness2/openapi_spec.json).
   - This automatically creates 4 skills:
     - `getVehicleTelemetry` (Agent 1)
     - `retrieveRepairSOP` (Agent 2)
     - `assessFleetReadiness` (Agent 3)
     - `executeMaintenanceAction` (Agent 3 - Write/Update)

#### Method B: Custom Python Tools in Orchestrate ADK
The tool functions in [`fleet-readiness2/tools/`](fleet-readiness2/tools/) are pure Python standard library functions with explicit typing and docstrings. They can be pasted directly into Orchestrate's Python Skill editor.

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
  > 5. Only after the user confirms approval, call Agent 3's executeMaintenanceAction skill to update files and dispatch the work order."

### 2. Agent 1: Telemetry & Diagnostics Agent
- **Bound Skills:** `getVehicleTelemetry`, `listFaultedVehicles`.
- **Data Source:** [`fleet_data.csv`](fleet-readiness2/data/fleet_data.csv).

### 3. Agent 2: Technical Manuals RAG Agent
- **Bound Skills:** `retrieveRepairSOP`, `searchManualsByKeyword`.
- **Data Source:** Local technical manual files in [`manuals/`](fleet-readiness2/manuals/).

### 4. Agent 3: Logistics & Action Agent
- **Bound Skills:** `assessFleetReadiness`, `executeMaintenanceAction`.
- **Data Source:** [`parts_inventory.csv`](fleet-readiness2/data/parts_inventory.csv), [`maintenance_orders.csv`](fleet-readiness2/data/maintenance_orders.csv), [`fleet_data.csv`](fleet-readiness2/data/fleet_data.csv).
