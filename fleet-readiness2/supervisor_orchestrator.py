"""
Fleet Supervisor Agent Orchestrator
Coordinates Agent 1 (Telemetry), Agent 2 (Manuals RAG), Agent 3 (Logistics/Actions),
and provides a Human-in-the-Loop (HITL) approval gateway.
"""

import os
import sys
import json
from typing import Dict, Any, Optional

# Ensure tools can be imported
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from tools.telemetry_tool import get_vehicle_telemetry, list_faulted_vehicles
from tools.manuals_rag_tool import search_manual_by_error_code, search_manuals_by_keyword
from tools.logistics_tool import check_parts_availability, calculate_fleet_readiness, execute_maintenance_action


class FleetSupervisorAgent:
    def __init__(self, approver_name: str = "Fleet_Commander_Smith"):
        self.approver_name = approver_name

    def evaluate_vehicle_workflow(self, vehicle_id: str, auto_approve: bool = False) -> Dict[str, Any]:
        """
        Runs the end-to-end 4-agent collaborative workflow for a single vehicle:
        1. Agent 1 inspects telemetry & faults
        2. Agent 2 retrieves repair SOP & parts from manuals RAG
        3. Agent 3 checks parts inventory & calculates readiness
        4. HITL Approval Gate
        5. Agent 3 writes back updates if approved
        """
        print(f"\n=======================================================")
        print(f"  SUPERVISOR AGENT: INITIATING ASSESSMENT FOR {vehicle_id.upper()}")
        print(f"=======================================================\n")
        
        # STEP 1: Agent 1 (Telemetry & Diagnostics)
        print("► [Agent 1: Telemetry & Diagnostics] Reading fleet telemetry...")
        telemetry_result = get_vehicle_telemetry(vehicle_id)
        if not telemetry_result.get("found"):
            print(f"✖ Vehicle not found: {telemetry_result.get('error')}")
            return {"status": "FAILED", "reason": telemetry_result.get("error")}
            
        print(f"  ✓ Asset: {telemetry_result['vehicle_id']} ({telemetry_result['vehicle_type']})")
        print(f"  ✓ Operational Status: {telemetry_result['operational_status']}")
        print(f"  ✓ Sensor Readings: Temp={telemetry_result['telemetry']['engine_temp_c']}°C, Oil={telemetry_result['telemetry']['oil_pressure_psi']} PSI, Hyd={telemetry_result['telemetry']['hydraulic_pressure_psi']} PSI")
        print(f"  ✓ Active Error Code: {telemetry_result['active_error_code']}")
        
        if not telemetry_result["has_active_fault"]:
            print("\n► All systems nominal. No maintenance action required.")
            readiness = calculate_fleet_readiness(vehicle_id, False, "NONE", True, 0.0)
            return {
                "status": "SUCCESS",
                "telemetry": telemetry_result,
                "readiness": readiness,
                "action_taken": "NONE"
            }
            
        # STEP 2: Agent 2 (Manuals RAG)
        err_code = telemetry_result["active_error_code"]
        print(f"\n► [Agent 2: Technical Manuals RAG] Retrieving SOP for fault '{err_code}'...")
        manual_result = search_manual_by_error_code(err_code)
        
        if not manual_result.get("found"):
            print(f"⚠ No specific SOP found for {err_code}. Searching by keywords...")
            kw_results = search_manuals_by_keyword(telemetry_result["notes"])
            manual_result = {
                "sop_name": "General Diagnostic Inspection",
                "required_parts": [],
                "estimated_labor_hours": 1.0,
                "root_cause": "Unspecified anomaly",
                "severity_level": "Medium"
            }
        else:
            print(f"  ✓ Matched SOP: {manual_result['sop_name']}")
            print(f"  ✓ Root Cause: {manual_result['root_cause']}")
            print(f"  ✓ Required Parts: {[p['part_id'] for p in manual_result['required_parts']]}")
            print(f"  ✓ Est. Labor Hours: {manual_result['estimated_labor_hours']} hrs")

        # STEP 3: Agent 3 (Inventory & Readiness)
        print(f"\n► [Agent 3: Logistics & Readiness] Checking parts stock & readiness impact...")
        parts_check = check_parts_availability(manual_result["required_parts"])
        all_parts_ready = parts_check["all_parts_available"]
        
        for p in parts_check["parts_breakdown"]:
            status_txt = f"IN STOCK (Qty: {p['quantity_on_hand']})" if p["in_stock"] else "OUT OF STOCK"
            print(f"  • Part {p['part_id']} ({p['part_name']}): {status_txt} @ {p['bin_location']}")
            
        readiness = calculate_fleet_readiness(
            vehicle_id=vehicle_id,
            has_active_fault=True,
            error_code=err_code,
            parts_available=all_parts_ready,
            labor_hours=manual_result["estimated_labor_hours"]
        )
        print(f"\n  ► Calculated Readiness Rating: [{readiness['operational_rating']}] - {readiness['readiness_status']}")
        print(f"  ► Recommendation: {readiness['recommendation']}")

        # STEP 4: Human-in-the-Loop (HITL) Approval Gateway
        print(f"\n-------------------------------------------------------")
        print(f"  HUMAN-IN-THE-LOOP (HITL) APPROVAL GATEWAY")
        print(f"-------------------------------------------------------")
        print(f"  • Vehicle Target: {vehicle_id}")
        print(f"  • Maintenance Action: {manual_result['sop_name']}")
        print(f"  • Required Parts: {', '.join([p['part_id'] for p in manual_result['required_parts']])}")
        print(f"  • Est. Parts Cost: ${parts_check['estimated_total_parts_cost_usd']:.2f}")
        print(f"  • Labor Downtime: {manual_result['estimated_labor_hours']} hrs")
        print(f"  • Ready to execute persistent updates to CSV files.")
        
        approved = auto_approve
        if not auto_approve:
            if not all_parts_ready:
                print("  [!] WARNING: Parts are missing. Action cannot proceed directly.")
                user_choice = input("\n  Parts out of stock. Ground vehicle and log procurement? [y/N]: ").strip().lower()
                approved = (user_choice == 'y')
            else:
                user_choice = input("\n  Do you authorize Work Order dispatch and parts reservation? [Y/n]: ").strip().lower()
                approved = (user_choice in ['y', 'yes', ''])

        # STEP 5: Execution & Persistence (Agent 3)
        if approved and all_parts_ready:
            print(f"\n► [Agent 3: Execution Agent] Approval confirmed by {self.approver_name}. Updating datasets...")
            exec_result = execute_maintenance_action(
                vehicle_id=vehicle_id,
                error_code=err_code,
                action_description=manual_result["sop_name"],
                parts_to_use=manual_result["required_parts"],
                labor_hours=manual_result["estimated_labor_hours"],
                approved_by=self.approver_name
            )
            print(f"  ✓ {exec_result['status']}")
            print(f"  ✓ Work Order Generated: {exec_result['work_order_id']}")
            print(f"  ✓ Parts Deducted: {', '.join(exec_result['parts_allocated'])}")
            print(f"  ✓ Files Updated: {', '.join(exec_result['files_updated'])}\n")
            
            return {
                "status": "APPROVED_AND_EXECUTED",
                "telemetry": telemetry_result,
                "manual_sop": manual_result,
                "parts_check": parts_check,
                "readiness": readiness,
                "execution": exec_result
            }
        else:
            print("\n✖ Maintenance action NOT executed (Rejected or Missing Parts). No files modified.\n")
            return {
                "status": "REJECTED_OR_BLOCKED",
                "telemetry": telemetry_result,
                "manual_sop": manual_result,
                "parts_check": parts_check,
                "readiness": readiness,
                "execution": None
            }


if __name__ == "__main__":
    supervisor = FleetSupervisorAgent()
    # Test on V-12
    result = supervisor.evaluate_vehicle_workflow("V-12", auto_approve=True)
