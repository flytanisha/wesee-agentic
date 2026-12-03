"""
FastAPI Server Wrapper for Watsonx Orchestrate Skill Integration & Chatbot UI
Serves the 3 Specialized Agent Tools as REST API endpoints and hosts the interactive HTML chatbot.
All endpoints call the same tool functions that are deployed to Watsonx Orchestrate (wxo_tools.py).
"""

import os
import sys

# Ensure current directory is on python path for local imports
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, FileResponse
from pydantic import BaseModel
from typing import List, Dict, Any, Optional

import wxo_tools as _wxo

# Plain functions (works with or without the IBM ADK installed)
list_fleet_vehicles = _wxo.local_tool(_wxo.list_fleet_vehicles)
get_vehicle_telemetry = _wxo.local_tool(_wxo.get_vehicle_telemetry)
retrieve_repair_sop = _wxo.local_tool(_wxo.retrieve_repair_sop)
get_part_inventory_stock = _wxo.local_tool(_wxo.get_part_inventory_stock)
adjust_part_inventory_stock = _wxo.local_tool(_wxo.adjust_part_inventory_stock)
assess_parts_and_readiness = _wxo.local_tool(_wxo.assess_parts_and_readiness)
execute_approved_work_order = _wxo.local_tool(_wxo.execute_approved_work_order)


def _part_specs(parts: List[Dict[str, Any]]) -> List[str]:
    """Converts [{'part_id','quantity_required'}] into the 'PART_ID:QUANTITY' format the tools expect."""
    return [f"{p['part_id']}:{p.get('quantity_required', p.get('quantity_needed', 1))}" for p in parts]


def list_faulted_vehicles() -> Dict[str, Any]:
    """Scans the fleet and returns vehicles that have an active fault code or an out-of-limit sensor reading."""
    fleet = list_fleet_vehicles()["fleet_vehicles"]
    faulted = []
    for v in fleet:
        t = get_vehicle_telemetry(v["vehicle_id"])
        if t["system_health"].startswith("Active Fault"):
            faulted.append({
                "vehicle_id": v["vehicle_id"],
                "vehicle_type": v["vehicle_type"],
                "operational_status": v["operational_status"],
                "active_fault_code": v["active_fault_code"],
                "anomalies": t["diagnostic_alerts"]
            })
    return {
        "total_fleet_size": len(fleet),
        "faulted_count": len(faulted),
        "faulted_vehicles": faulted
    }

app = FastAPI(
    title="Fleet Readiness & Autonomous Maintenance API",
    description="Agentic endpoints and Chatbot UI for Watsonx Orchestrate multi-agent system",
    version="1.0.0"
)

# Enable CORS for web browser clients
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

HTML_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "chatbot.html")

# ----------------- UI Endpoints -----------------
@app.get("/", response_class=HTMLResponse, tags=["Chatbot UI"])
def serve_home():
    """Serves the Fleet Readiness Chatbot UI HTML page."""
    if os.path.exists(HTML_FILE_PATH):
        return FileResponse(HTML_FILE_PATH)
    return HTMLResponse("<h1>Chatbot UI file not found.</h1>", status_code=404)

@app.get("/chatbot", response_class=HTMLResponse, tags=["Chatbot UI"])
def serve_chatbot():
    """Serves the Fleet Readiness Chatbot UI HTML page."""
    if os.path.exists(HTML_FILE_PATH):
        return FileResponse(HTML_FILE_PATH)
    return HTMLResponse("<h1>Chatbot UI file not found.</h1>", status_code=404)

# ----------------- Models -----------------
class PartItem(BaseModel):
    part_id: str
    quantity_required: Optional[int] = 1

class ReadinessRequest(BaseModel):
    vehicle_id: str
    has_active_fault: bool
    error_code: str
    required_parts: List[Dict[str, Any]]
    labor_hours: float

class ExecuteActionRequest(BaseModel):
    vehicle_id: str
    error_code: str
    action_description: str
    parts_to_use: List[Dict[str, Any]]
    labor_hours: float
    approved_by: Optional[str] = "Commanding_Officer"

class ChatRequest(BaseModel):
    message: str

# ----------------- Fleet & Inventory Endpoints -----------------
@app.get("/api/fleet/all", tags=["Fleet Management"])
def get_all_fleet():
    """Returns the fleet roster with operational status and fault codes."""
    return list_fleet_vehicles()

@app.get("/api/inventory/all", tags=["Fleet Management"])
def get_all_inventory():
    """Returns the entire parts inventory."""
    return get_part_inventory_stock("ALL")["parts_catalog"]

# ----------------- Agent 1 Endpoints -----------------
@app.get("/api/agent1/telemetry/{vehicle_id}", tags=["Agent 1: Telemetry"])
def get_telemetry_endpoint(vehicle_id: str):
    res = get_vehicle_telemetry(vehicle_id)
    if "query_status" in res:
        raise HTTPException(status_code=404, detail=res.get("message"))
    return res

@app.get("/api/agent1/faulted_vehicles", tags=["Agent 1: Telemetry"])
def get_faulted_vehicles_endpoint():
    return list_faulted_vehicles()

# ----------------- Agent 2 Endpoints -----------------
@app.get("/api/agent2/sop/{error_code}", tags=["Agent 2: Manuals RAG"])
def get_sop_endpoint(error_code: str):
    return retrieve_repair_sop(error_code)

# ----------------- Agent 3 Endpoints -----------------
@app.post("/api/agent3/readiness", tags=["Agent 3: Logistics"])
def assess_readiness_endpoint(req: ReadinessRequest):
    return assess_parts_and_readiness(
        vehicle_id=req.vehicle_id,
        required_part_ids=_part_specs(req.required_parts),
        labor_hours=req.labor_hours
    )

@app.post("/api/agent3/execute_work_order", tags=["Agent 3: Logistics"])
def execute_work_order_endpoint(req: ExecuteActionRequest):
    specs = _part_specs(req.parts_to_use)
    res = execute_approved_work_order(
        vehicle_id=req.vehicle_id,
        error_code=req.error_code,
        action_description=req.action_description,
        part_ids=specs,
        labor_hours=req.labor_hours,
        approver_name=req.approved_by or "Commanding_Officer"
    )
    if res.get("confirmation") != "Success":
        raise HTTPException(status_code=409, detail=res.get("message"))
    res["parts_allocated"] = [f"{s.split(':')[0]} (x{s.split(':')[1]})" for s in specs]
    res["files_updated"] = ["parts_inventory.csv", "maintenance_orders.csv", "fleet_data.csv"]
    return res

# ----------------- Orchestrator Chat Endpoint -----------------
@app.post("/api/chat", tags=["Supervisor Agent"])
def chat_endpoint(req: ChatRequest):
    """Processes natural language chat queries from the embedded UI."""
    msg = req.message.strip().upper()
    import re
    vehicle_match = re.search(r"V-\d+", msg)
    if vehicle_match:
        vid = vehicle_match.group(0)
        return {
            "type": "workflow",
            "vehicle_id": vid,
            "message": f"Running 4-agent workflow on {vid}"
        }
    
    if "FAULT" in msg or "GROUNDED" in msg:
        faulted = list_faulted_vehicles()
        return {
            "type": "text",
            "html": f"<strong>Agent 1 Scan:</strong> Found {faulted['faulted_count']} faulted vehicle(s) across {faulted['total_fleet_size']} fleet assets."
        }
    
    return {
        "type": "text",
        "reply": "Supervisor ready. Query an asset (e.g., 'Audit V-12', 'Inspect V-18') or ask for inventory status."
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host="0.0.0.0", port=8004, reload=True)
