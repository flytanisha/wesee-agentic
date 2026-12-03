# Fleet Readiness & Autonomous Maintenance Multi-Agent Architecture

## 1. Executive Summary

This architecture implements a 4-Agent Autonomous Fleet Readiness and Maintenance Management System built on IBM Watsonx Orchestrate. The system coordinates 1 Supervisor Agent and 3 Specialized Sub-Agents to diagnose vehicle faults, retrieve technical manual repair instructions, assess spare parts stock, calculate asset readiness, request human approval, and maintain live data records across spreadsheet/CSV datasets.

---

## 2. Agent Topology & Responsibilities

The system consists of exactly 4 agents configured with specific boundaries and tool bindings:

```
[User / Commander]
       │
       ▼
[Supervisor Agent] (Fleet Orchestrator & HITL Coordinator)
 ├── 1. Query Diagnostics ──► [Agent 1: Telemetry & Diagnostics Agent] (CSV/Excel Reader)
 ├── 2. Repair Lookup   ──► [Agent 2: Technical Manuals RAG Agent] (PDF/TXT Vector Store)
 └── 3. Parts & Updates ──► [Agent 3: Parts & Maintenance Action Agent] (Inventory & File Updater)
       │
       ▼
[Human-in-the-Loop Gate] (Approval for Work Orders & Stock Reservation)
```

### 2.1 Agent Specifications

| Agent | Name / Role | Inputs / Data Sources | Outputs / Actions | Key Tools / Skills |
| :--- | :--- | :--- | :--- | :--- |
| **0** | **Supervisor Agent**<br>*(Team Lead & Orchestrator)* | User natural language prompts, agent outputs, human approval decisions. | Decomposes tasks, routes workflow sequentially, consolidates final report, triggers HITL approval cards. | Agent Routing Skill, HITL Approval Gateway, State Aggregator. |
| **1** | **Telemetry & Diagnostics Agent**<br>*(Fleet Data Reader)* | `fleet_data.csv` or `fleet_data.xlsx` (Vehicle status, sensor readings, error codes, last maintenance date). | Extracts vehicle telemetry status, identifies active error codes (e.g., `E-201`), calculates fault severity. | CSV/Excel File Reader Skill, Vehicle Diagnostics Tool. |
| **2** | **Technical Manuals RAG Agent**<br>*(Knowledge & Procedures)* | Unstructured technical manuals (`.pdf`, `.txt`, OEM service guides) indexed in a Vector Store / Collection. | Identifies root cause, step-by-step repair procedures (SOPs), required spare parts list, and estimated repair labor hours. | Vector Search / RAG Retrieval Skill, Text Chunk Extraction Tool. |
| **3** | **Parts & Maintenance Action Agent**<br>*(Inventory & Execution)* | `parts_inventory.csv`, `maintenance_orders.csv`, and repair requirements from Agent 2. | Checks spare parts stock, computes vehicle readiness level, and upon approval updates files (deducts stock, creates work order, updates vehicle status). | Inventory Check Skill, File Update/Write Skill, Work Order Creator. |

---

## 3. Data Flow & Sequential Pipeline

### Step 1: User Request Ingestion
- User submits a query (e.g., *"Assess readiness for Vehicle V-12 and prepare any necessary maintenance actions"*).
- Supervisor parses intent and initializes the execution context.

### Step 2: Diagnostic Inspection (Agent 1)
- Supervisor delegates vehicle ID `V-12` to Agent 1.
- Agent 1 executes `read_fleet_data(vehicle_id="V-12")` against `fleet_data.csv`.
- Extracted Data:
  - Asset: Vehicle `V-12`
  - Current Status: `Degraded`
  - Engine Temp: `112°C` (Threshold breach > 95°C)
  - Active Error Code: `E-201` (Coolant System Failure)
- Agent 1 returns findings to the Supervisor.

### Step 3: Technical Knowledge Retrieval via RAG (Agent 2)
- Supervisor passes `E-201` and `Coolant System Failure` to Agent 2.
- Agent 2 executes vector similarity search against indexed technical manual documents (`manuals.pdf` / `manuals.txt`).
- Extracted Data:
  - Procedure: `SOP-ENG-201` (Coolant Pump Replacement)
  - Required Parts: `Part #CP-90` (Coolant Pump Assembly), `Part #GK-14` (Gasket Seal)
  - Estimated Repair Time: `2.0 Hours`
  - Safety Warning: `Coolant system under high thermal pressure. Allow 30 min cooldown.`
- Agent 2 returns procedure and required bill of materials to the Supervisor.

### Step 4: Inventory Assessment & Readiness Calculation (Agent 3)
- Supervisor forwards required parts (`CP-90`, `GK-14`) to Agent 3.
- Agent 3 executes `check_inventory(part_ids=["CP-90", "GK-14"])` against `parts_inventory.csv`.
- Extracted Data:
  - `CP-90`: 3 in stock (Depot Bay 2)
  - `GK-14`: 12 in stock (Depot Bay 2)
- Readiness Evaluation:
  - Parts Available: `Yes`
  - Labor Time: `2.0 Hours`
  - Readiness Status: `Degraded (Fast Turnaround < 4 hrs)`
- Agent 3 drafts Work Order `WO-101` and returns summary to the Supervisor.

### Step 5: Human-in-the-Loop (HITL) Approval Gate
- Supervisor compiles the action proposal:
  - Vehicle: `V-12`
  - Detected Issue: `Engine Overheating (E-201)`
  - Recommended Action: `Execute SOP-ENG-201 (Replace CP-90 & GK-14)`
  - Readiness Impact: `Temporarily Grounded during 2-hour maintenance`
  - Parts to Reserve: `1x CP-90, 1x GK-14`
- An interactive approval card is presented to the Maintenance Chief / Commander.
- **Decision:** Human clicks `[Approve]`.

### Step 6: File Updates & Record Synchronization (Agent 3)
Upon approval, Supervisor commands Agent 3 to execute persistent record updates:
1. **`parts_inventory.csv`**: Deducts 1 unit of `CP-90` (Stock: `3 -> 2`) and 1 unit of `GK-14` (Stock: `12 -> 11`).
2. **`maintenance_orders.csv`**: Appends record `[WO-101, V-12, Replace Coolant Pump, CP-90 + GK-14, Approved, Completed, 2026-03-30]`.
3. **`fleet_data.csv`**: Restores Vehicle `V-12` to `Operational`, clears fault code `E-201` and resets sensors to baseline (the repair completes in one step; there is no Under Maintenance state).

### Step 7: Final Consolidated Response
Supervisor returns a complete mission readiness briefing and confirms all system records are updated.

---

## 4. Dataset Schemas

### 4.1 `fleet_data.csv`
```csv
vehicle_id,vehicle_type,operational_status,mileage_km,engine_temp_c,oil_pressure_psi,last_service_date,active_error_code,notes
V-10,Armored Carrier,Operational,12400,88,45,2026-01-15,NONE,Nominal
V-12,Light Tactical,Operational,18200,86,45,2026-03-30,NONE,WO-101 repair completed
V-15,Heavy Transport,Grounded,34100,90,15,2025-08-10,E-504,Awaiting Transmission Part
```

### 4.2 `parts_inventory.csv`
```csv
part_id,part_name,category,quantity_on_hand,unit_cost_usd,bin_location
CP-90,Coolant Pump Assembly,Engine,2,450.00,Bay-02-Shelf-A
GK-14,Gasket Seal Kit,Engine,11,35.00,Bay-02-Shelf-B
TM-88,Transmission Gearbox,Drivetrain,0,3200.00,Bay-05-Shelf-C
```

### 4.3 `maintenance_orders.csv`
```csv
work_order_id,vehicle_id,error_code,action_description,parts_used,estimated_hours,status,approved_by,created_at
WO-101,V-12,E-201,Replace Coolant Pump & Gasket,CP-90;GK-14,2.0,Completed,Commander_Smith,2026-03-30T10:15:00Z
```

---

## 5. Watsonx Orchestrate Implementation Details

### 5.1 Supervisor Agent Configuration
- **Model:** Granite / Llama-3 instruction models hosted on watsonx.ai.
- **System Prompt:** Instructs the Supervisor to act as fleet commander, maintaining conversation state, calling sub-agents in order, and strictly enforcing the human approval check before any file write operations.

### 5.2 Agent 1: Data Reader Skill
- Implemented as a Python Skill or OpenAPI tool.
- Provides functions:
  - `get_vehicle_telemetry(vehicle_id: str)`
  - `list_faulted_vehicles()`

### 5.3 Agent 2: Knowledge Retrieval (RAG) Skill
- Connected to a watsonx.ai Vector Index / Milvus containing chunked PDF/TXT technical maintenance manuals.
- Provides functions:
  - `search_maintenance_manual(error_code: str, query: str)`

### 5.4 Agent 3: Logistics & File Update Skill
- Implemented as a Python Skill with read/write access to CSV/Excel datasets.
- Provides functions:
  - `check_part_stock(part_ids: list)`
  - `create_work_order(vehicle_id: str, error_code: str, parts: list, labor_hours: float)`
  - `deduct_inventory(part_ids: list, quantities: list)`
  - `update_vehicle_status(vehicle_id: str, new_status: str, active_wo: str)`

### 5.5 Human-in-the-Loop Gateway
- Configured using Orchestrate's native user confirmation / form interaction skill.
- Halts execution until explicit authorization token / click event is received.

---

## 6. Exception Handling & Edge Cases

1. **Part Out of Stock:**
   - If Agent 3 detects `quantity_on_hand == 0`, vehicle readiness is calculated as `Grounded / Non-Mission Capable (NMC)`.
   - Supervisor alerts the user with estimated supplier lead times and offers to log a procurement request.
2. **Missing Manual Entry for Error Code:**
   - If Agent 2 cannot locate an exact SOP in the vector store, it falls back to generalized sub-system troubleshooting guides and flags `Manual Inspection Required` in the report.
3. **Human Rejection:**
   - If the human clicks `[Reject]`, no files are modified, no parts are deducted, and the Supervisor logs the rejection reason in conversation memory.
