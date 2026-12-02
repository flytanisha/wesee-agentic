"""
FastAPI Server Wrapper for Watsonx Orchestrate Skill Integration
Serves the 3 Specialized Agent Tools as REST API endpoints.
"""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Dict, Any, Optional

from tools.telemetry_tool import get_vehicle_telemetry, list_faulted_vehicles
from tools.manuals_rag_tool import search_manual_by_error_code, search_manuals_by_keyword
from tools.logistics_tool import check_parts_availability, calculate_fleet_readiness, execute_maintenance_action

app = FastAPI(
    title="Fleet Readiness & Autonomous Maintenance API",
    description="Agentic endpoints for Watsonx Orchestrate multi-agent system",
    version="1.0.0"
)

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

# ----------------- Agent 1 Endpoints -----------------
@app.get("/api/agent1/telemetry/{vehicle_id}", tags=["Agent 1: Telemetry"])
def get_telemetry_endpoint(vehicle_id: str):
    res = get_vehicle_telemetry(vehicle_id)
    if not res.get("found"):
        raise HTTPException(status_code=404, detail=res.get("error"))
    return res

@app.get("/api/agent1/faulted_vehicles", tags=["Agent 1: Telemetry"])
def get_faulted_vehicles_endpoint():
    return list_faulted_vehicles()

# ----------------- Agent 2 Endpoints -----------------
@app.get("/api/agent2/sop/{error_code}", tags=["Agent 2: Manuals RAG"])
def get_sop_endpoint(error_code: str):
    res = search_manual_by_error_code(error_code)
    return res

@app.get("/api/agent2/search", tags=["Agent 2: Manuals RAG"])
def search_manuals_endpoint(query: str):
    return search_manuals_by_keyword(query)

# ----------------- Agent 3 Endpoints -----------------
@app.post("/api/agent3/readiness", tags=["Agent 3: Logistics"])
def assess_readiness_endpoint(req: ReadinessRequest):
    parts_check = check_parts_availability(req.required_parts)
    readiness = calculate_fleet_readiness(
        vehicle_id=req.vehicle_id,
        has_active_fault=req.has_active_fault,
        error_code=req.error_code,
        parts_available=parts_check["all_parts_available"],
        labor_hours=req.labor_hours
    )
    return {
        "parts_check": parts_check,
        "readiness_assessment": readiness
    }

@app.post("/api/agent3/execute_work_order", tags=["Agent 3: Logistics"])
def execute_work_order_endpoint(req: ExecuteActionRequest):
    res = execute_maintenance_action(
        vehicle_id=req.vehicle_id,
        error_code=req.error_code,
        action_description=req.action_description,
        parts_to_use=req.parts_to_use,
        labor_hours=req.labor_hours,
        approved_by=req.approved_by
    )
    return res

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=True)
