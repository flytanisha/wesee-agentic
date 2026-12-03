# Fleet Readiness – Workflow Guide

How to run the workflow, which agent calls which agent/tool, and which file each tool reads or writes.

---

## 1. Ways to run the workflow

There are four entry points. All four run the same tool functions in [`wxo_tools.py`](wxo_tools.py) against the same CSV data and manuals.

| # | Mode | Command | Which code path runs |
|---|------|---------|----------------------|
| A | **Local CLI (scripted)** | `python3 fleet-readiness2/supervisor_orchestrator.py` | [`supervisor_orchestrator.py`](supervisor_orchestrator.py) → [`wxo_tools.py`](wxo_tools.py). Runs V-12 with `auto_approve=True`. |
| B | **Local CLI (interactive)** | `python3 fleet-readiness2/run_demo.py` | [`run_demo.py`](run_demo.py) → `FleetSupervisorAgent.evaluate_vehicle_workflow(..., auto_approve=False)`. It prompts `[Y/n]` at the HITL gate. |
| C | **Web chatbot + REST API** | `pip install fastapi uvicorn` then `python3 fleet-readiness2/server.py` and open `http://localhost:8004/` | [`server.py`](server.py) serves [`chatbot.html`](chatbot.html) and the `/api/...` endpoints, which call [`wxo_tools.py`](wxo_tools.py). |
| D | **Watsonx Orchestrate (real LLM agents)** | `bash fleet-readiness2/deploy_to_orchestrate.sh`, then `orchestrate chat start` | [`agents/*.yaml`](agents/) + [`wxo_tools.py`](wxo_tools.py). Uses LLM `groq/openai/gpt-oss-120b`. |

### Before every demo: reset the data
Approving a work order mutates the CSVs. Restore them from `data/seed/`:

```bash
python3 fleet-readiness2/reset_data.py
```

### Demo test cases (seed data)

| Vehicle | Fault | Expected result |
|---------|-------|-----------------|
| `V-12` | `E-201` engine overheat | CP-90 (qty 2, Low Stock), GK-14 (qty 11, In Stock). Readiness AMBER. Needs approval. |
| `V-15` | `H-401` hydraulic pressure drop | HS-44 (qty 5, In Stock), HV-12 (qty 2, Low Stock). Readiness ORANGE (labor > 3 h). Needs approval. |
| `V-18` | `T-305` transmission slippage | TM-88 qty 0 (Out of Stock), TC-09 qty 1 (Low Stock). Readiness RED (NMC). Execution is blocked. |
| `V-30` | `B-210` brake fault | BC-33 (qty 3, Low Stock), BP-21 (qty 8, In Stock). Readiness AMBER. Needs approval. |
| `V-33` | `F-120` fuel starvation | FP-55 (qty 6, In Stock), FI-18 (qty 0, Out of Stock). Readiness RED (NMC). Blocked. |
| `V-36` | `A-501` charging fault | AL-07 (qty 4, Low Stock), BT-12 (qty 0, Out of Stock). Readiness RED (NMC). Blocked. |
| `V-40` | `E-105` low oil pressure | OF-01 (qty 25, In Stock). Readiness AMBER. Needs approval. |
| `V-10`, `V-22`, `V-25`, `V-27`, `V-42` | `NONE` | Nominal. Readiness GREEN. No action. |

**Stock status rule** (from quantity on hand): `0` = Out of Stock, `1-4` = Low Stock, `5 or more` = In Stock. Low Stock parts can still be used for a repair if the quantity on hand covers what the SOP needs.

---

## 2. Agent hierarchy (Orchestrate deployment)

```mermaid
flowchart TD
    U[User / Commander] --> S[fleet_supervisor_agent<br/>agents/supervisor.yaml<br/>no tools, only collaborators]
    S -->|1. telemetry / list fleet| A1[fleet_telemetry_agent<br/>agents/agent1_telemetry.yaml]
    S -->|2. fault code to SOP| A2[technical_manuals_rag_agent<br/>agents/agent2_manuals.yaml]
    S -->|3. stock + readiness<br/>5. repair after approval| A3[logistics_and_execution_agent<br/>agents/agent3_logistics.yaml]
    A1 --> T1[get_vehicle_telemetry<br/>list_fleet_vehicles]
    A2 --> T2[retrieve_repair_sop]
    A3 --> T3[get_part_inventory_stock<br/>adjust_part_inventory_stock<br/>assess_parts_and_readiness<br/>execute_approved_work_order]
```

The supervisor has `tools: []`. It only delegates to its three collaborators.

---

## 3. Step-by-step workflow (new maintenance assessment)

```mermaid
sequenceDiagram
    participant U as User
    participant S as Supervisor
    participant A1 as Agent 1 Telemetry
    participant A2 as Agent 2 Manuals RAG
    participant A3 as Agent 3 Logistics
    U->>S: "Audit V-12"
    S->>A1: get_vehicle_telemetry(V-12)
    A1-->>S: fault E-201, temp 108.5C
    alt no fault
        S-->>U: Nominal, FMC (stop)
    else fault found
        S->>A2: retrieve_repair_sop(E-201)
        A2-->>S: SOP, parts CP-90 + GK-14, 2.0 h
        S->>A3: assess_parts_and_readiness(V-12, parts, hours)
        A3-->>S: parts in stock, rating AMBER
        S-->>U: ALERT + parts + "Do you approve the work order?"
        U->>S: Yes (HITL approval)
        S->>A3: execute_approved_work_order(...)
        A3-->>S: WO id, parts deducted, V-12 Operational
        S-->>U: Repair complete, V-12 Operational
    end
```

| Step | Who | Action | Reads | Writes |
|------|-----|--------|-------|--------|
| 1 | Agent 1 | Read telemetry and detect the active fault | `data/fleet_data.csv` | none |
| 2 | Agent 2 | Look up the SOP, parts and labor hours for the fault code | `manuals/*.txt` | none |
| 3 | Agent 3 | Check stock and compute the readiness rating | `data/parts_inventory.csv` (and `data/fleet_data.csv` in the Orchestrate version) | none |
| 4 | Supervisor | **HITL gate**: show the summary and ask for approval | none | none |
| 5 | Agent 3 | Perform the approved repair in one step: deduct parts, log the work order as `Completed`, set the vehicle `Operational` with fault `NONE` | `data/parts_inventory.csv`, `data/fleet_data.csv` | `data/parts_inventory.csv`, `data/maintenance_orders.csv`, `data/fleet_data.csv` |

Supervisor routing rules (from [`agents/supervisor.yaml`](agents/supervisor.yaml)):
- "List vehicles / fleet summary": Agent 1 → `list_fleet_vehicles`.
- "Assess / why / status of vehicle X": Agent 1 → Agent 2 → Agent 3. A faulted vehicle gets an `ALERT: ... IS NON-OPERATIONAL` headline, the fault, rating, parts with stock status, and ends with **"Do you approve the work order?"** when every part is on hand. If a part is short, it says procurement is needed and does not ask for approval.
- "Inventory / stock": Agent 3 → `get_part_inventory_stock("ALL")` with the three stock statuses.

---

## 4. Tool reference

### 4.1 Tools – [`wxo_tools.py`](wxo_tools.py) (single source of logic)
These are the tools the YAML agents call in Orchestrate. The local script, demo and REST server import the same functions, so there is one copy of the logic. Without the Orchestrate SDK installed, the `@tool` decorator falls back to a no-op. Paths resolve through `FLEET_DATA_DIR` and `FLEET_MANUALS_DIR` (env vars), with `data/` and `manuals/` next to the file as the default.

| Tool | Used by | What it does | File(s) touched |
|------|---------|--------------|-----------------|
| `list_fleet_vehicles()` | Agent 1 | Lists all vehicles with status, fault code and mileage. | R: `fleet_data.csv` |
| `get_vehicle_telemetry(vehicle_id)` | Agent 1 | Returns sensor readings and flags anomalies (temp > 100 °C, oil < 25 PSI, hydraulic < 2000 PSI). Accepts `V12`, `v-12` or `12`. | R: `fleet_data.csv` |
| `retrieve_repair_sop(error_code)` | Agent 2 | Regex-parses the `FAULT CODE:` block for SOP title, root cause, parts and labor hours. | R: `manuals/*.txt` (`.md` and `.log` are also scanned) |
| `get_part_inventory_stock(part_id)` | Agent 3 | Quantity, stock status (Out of Stock / Low Stock / In Stock), cost and bin for one part. `ALL` returns the whole catalog. | R: `parts_inventory.csv` |
| `adjust_part_inventory_stock(part_id, quantity_delta, reason)` | Agent 3 | Directly adjusts (deducts, reduces, or restocks) quantity on hand for a specific part. | R/W: `parts_inventory.csv` |
| `assess_parts_and_readiness(vehicle_id, required_part_ids, labor_hours)` | Agent 3 | Checks stock and reads live vehicle status. Returns GREEN / RED / AMBER / ORANGE. | R: `parts_inventory.csv`, `fleet_data.csv` |
| `execute_approved_work_order(vehicle_id, error_code, action_description, part_ids, labor_hours, approver_name)` | Agent 3 | Deducts the SOP quantity of each part (`PART_ID:QTY`), appends a work order as `Completed`, and restores the vehicle to `Operational` with fault `NONE` and baseline sensors (86 °C, 45 PSI oil, 2800 PSI hydraulic). | R/W: `parts_inventory.csv`, `maintenance_orders.csv`, `fleet_data.csv` |

Readiness logic in `assess_parts_and_readiness`, in order:
1. Status `Operational` and fault `NONE`: **GREEN (FMC)**.
2. Any part missing: **RED (NMC)**.
3. Labor ≤ 3 h: **AMBER (PMC-Quick)**.
4. Otherwise: **ORANGE (PMC-Heavy)**.

### 4.2 Who calls the tools

| Caller | Tools used |
|--------|------------|
| Orchestrate agents ([`agents/*.yaml`](agents/)) | all 5 |
| [`supervisor_orchestrator.py`](supervisor_orchestrator.py) | `get_vehicle_telemetry`, `retrieve_repair_sop`, `assess_parts_and_readiness`, `execute_approved_work_order` |
| [`run_demo.py`](run_demo.py) | `list_fleet_vehicles`, `get_vehicle_telemetry` (plus the supervisor above) |
| [`server.py`](server.py) | `list_fleet_vehicles`, `get_vehicle_telemetry`, `retrieve_repair_sop`, `get_part_inventory_stock`, `assess_parts_and_readiness`, `execute_approved_work_order` |

The old `tools/` folder (separate local copies of the logic) was removed.

### 4.3 Manuals searched – [`manuals/`](manuals/)

| Fault code | File | Required parts |
|------------|------|----------------|
| `E-201` | `engine_sop_manual.txt` | CP-90, GK-14 |
| `E-105` | `engine_sop_manual.txt` | OF-01 |
| `B-210` | `brake_sop_manual.txt` | BC-33, BP-21 |
| `A-501` | `electrical_fuel_sop_manual.txt` | AL-07, BT-12 |
| `F-120` | `electrical_fuel_sop_manual.txt` | FP-55, FI-18 |
| `H-401` | `hydraulic_sop_manual.txt` | HS-44, HV-12 |
| `T-305` | `transmission_sop_manual.txt` | TM-88, TC-09 |

### 4.4 Data files – [`data/`](data/)

| File | Content | Mutated by |
|------|---------|------------|
| `fleet_data.csv` | Vehicle status, sensors, fault code, notes | `execute_*` |
| `parts_inventory.csv` | Part stock, cost, bin | `execute_*` |
| `maintenance_orders.csv` | Work order ledger | `execute_*` |
| `seed/*.csv` | Pristine copies | [`reset_data.py`](reset_data.py) copies them back into `data/` |

---

## 5. REST API (server.py, port 8004)

| Endpoint | Calls | Agent |
|----------|-------|-------|
| `GET /` or `/chatbot` | serves `chatbot.html` | UI |
| `GET /api/fleet/all` | `list_fleet_vehicles` | none |
| `GET /api/inventory/all` | `get_part_inventory_stock("ALL")` | none |
| `GET /api/agent1/telemetry/{vehicle_id}` | `get_vehicle_telemetry` | 1 |
| `GET /api/agent1/faulted_vehicles` | `list_fleet_vehicles` + `get_vehicle_telemetry` (loop in `server.py`) | 1 |
| `GET /api/agent2/sop/{error_code}` | `retrieve_repair_sop` | 2 |
| `POST /api/agent3/readiness` | `assess_parts_and_readiness` | 3 |
| `POST /api/agent3/execute_work_order` | `execute_approved_work_order` | 3 (writes CSVs) |
| `POST /api/chat` | Regex only. A `V-\d+` match returns `{"type":"workflow"}`, and the UI then drives the agent endpoints. The words `FAULT` or `GROUNDED` list the faulted vehicles. | Supervisor |

`/api/chat` does not call an LLM. It only pattern-matches the message.

---

## 6. Deploy to Watsonx Orchestrate

[`deploy_to_orchestrate.sh`](deploy_to_orchestrate.sh) runs these steps in order:

1. `orchestrate env add -n wesee2 ... --activate`
2. `orchestrate tools import -k python -p fleet-readiness2 -f fleet-readiness2/wxo_tools.py`. The `-p` flag bundles `data/` and `manuals/` with the tools.
3. Import the three sub-agents: `agent1_telemetry.yaml`, `agent2_manuals.yaml`, `agent3_logistics.yaml`.
4. Import `supervisor.yaml` last, because it references the three collaborators.
5. Test with `orchestrate chat start`.

Example prompts:
- "List all vehicles in the fleet"
- "Show inventory of all parts" → supervisor → Agent 3 → `get_part_inventory_stock("ALL")`
- "Run a maintenance assessment for V-12" → the supervisor runs steps 1–4 and asks for approval
- "Yes, approved" → `execute_approved_work_order` (repairs the vehicle in one step)
- "Audit V-18" → RED/NMC, because TM-88 is out of stock

### Cloud data persistence
Once imported, the tools run in Orchestrate with their own copy of `data/` and `manuals/`. CSV edits made on the cloud side are not written back to your local `data/` folder. Re-run the deploy script to push updated seed data.

---

## 7. Local vs Orchestrate differences

Both run the same `wxo_tools.py` functions. Only the orchestration differs.

| Aspect | Local (`supervisor_orchestrator.py`, `server.py`) | Orchestrate (`agents/*.yaml`) |
|--------|---------------------------------------------------|-------------------------------|
| Orchestration | Hard-coded Python control flow | LLM agents (`react_core`) |
| HITL | `input()` prompt, or `auto_approve` | Chat confirmation |
