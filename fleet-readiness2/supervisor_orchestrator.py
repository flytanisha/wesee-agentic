"""
Fleet Supervisor Agent Orchestrator
Coordinates Agent 1 (Telemetry), Agent 2 (Manuals RAG), Agent 3 (Logistics/Actions),
and provides a Human-in-the-Loop (HITL) approval gateway.

Uses the same tool functions that are deployed to Watsonx Orchestrate (wxo_tools.py).
"""

import os
import sys
from typing import Dict, Any

# Ensure wxo_tools can be imported
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import wxo_tools as _wxo

# Plain functions (works with or without the IBM ADK installed)
get_vehicle_telemetry = _wxo.local_tool(_wxo.get_vehicle_telemetry)
retrieve_repair_sop = _wxo.local_tool(_wxo.retrieve_repair_sop)
assess_parts_and_readiness = _wxo.local_tool(_wxo.assess_parts_and_readiness)
execute_approved_work_order = _wxo.local_tool(_wxo.execute_approved_work_order)


def _has_fault(telemetry: Dict[str, Any]) -> bool:
    return telemetry["system_health"].startswith("Active Fault")


def _part_specs(parts: list) -> list:
    """Converts SOP part dicts into the 'PART_ID:QUANTITY' format the tools expect."""
    return [f"{p['part_id']}:{p['quantity_required']}" for p in parts]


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
        print("\n=======================================================")
        print(f"  SUPERVISOR AGENT: INITIATING ASSESSMENT FOR {vehicle_id.upper()}")
        print("=======================================================\n")

        # STEP 1: Agent 1 (Telemetry & Diagnostics)
        print("► [Agent 1: Telemetry & Diagnostics] Reading fleet telemetry...")
        telemetry_result = get_vehicle_telemetry(vehicle_id)
        if "query_status" in telemetry_result:
            print(f"✖ Vehicle not found: {telemetry_result.get('message')}")
            return {"status": "FAILED", "reason": telemetry_result.get("message")}

        print(f"  ✓ Asset: {telemetry_result['vehicle_id']} ({telemetry_result['vehicle_type']})")
        print(f"  ✓ Operational Status: {telemetry_result['operational_status']}")
        print(f"  ✓ Sensor Readings: Temp={telemetry_result['engine_temperature_celsius']}°C, Oil={telemetry_result['oil_pressure_psi']} PSI, Hyd={telemetry_result['hydraulic_pressure_psi']} PSI")
        print(f"  ✓ Active Error Code: {telemetry_result['active_fault_code']}")

        if not _has_fault(telemetry_result):
            print("\n► All systems nominal. No maintenance action required.")
            readiness = assess_parts_and_readiness(vehicle_id, [], 0.0)
            return {
                "status": "SUCCESS",
                "telemetry": telemetry_result,
                "readiness": readiness,
                "action_taken": "NONE"
            }

        # STEP 2: Agent 2 (Manuals RAG)
        err_code = telemetry_result["active_fault_code"]
        print(f"\n► [Agent 2: Technical Manuals RAG] Retrieving SOP for fault '{err_code}'...")
        sop = retrieve_repair_sop(err_code)

        if "query_status" in sop:
            print(f"⚠ No specific SOP found for {err_code}; using general inspection SOP.")
            sop_name = "General Diagnostic Inspection"
            required_parts = []
            labor_hours = 1.0
        else:
            sop_name = sop["procedure_title"]
            required_parts = sop["required_parts_list"]
            labor_hours = sop["estimated_labor_hours"]
            print(f"  ✓ Matched SOP: {sop_name}")
            print(f"  ✓ Root Cause: {sop['root_cause_analysis']}")
            print(f"  ✓ Required Parts: {[p['part_id'] for p in required_parts]}")
            print(f"  ✓ Est. Labor Hours: {labor_hours} hrs")

        # STEP 3: Agent 3 (Inventory & Readiness)
        print("\n► [Agent 3: Logistics & Readiness] Checking parts stock & readiness impact...")
        part_specs = _part_specs(required_parts)
        readiness = assess_parts_and_readiness(vehicle_id, part_specs, labor_hours)
        sop_found = "query_status" not in sop
        all_parts_ready = (
            sop_found
            and len(readiness["parts_breakdown"]) > 0
            and all(p["stock_availability"] == "Enough for this repair" for p in readiness["parts_breakdown"])
        )

        for p in readiness["parts_breakdown"]:
            status_txt = f"{p.get('stock_status', 'Out of Stock').upper()} (Qty: {p['quantity_on_hand']}, need {p['quantity_required']})"
            print(f"  • Part {p['part_id']} ({p['part_name']}): {status_txt} @ {p['storage_location']}")

        print(f"\n  ► Calculated Readiness Rating: [{readiness['readiness_rating']}] - {readiness['readiness_classification']}")
        print(f"  ► Parts Assessment: {readiness['parts_stock_assessment']}")

        # STEP 4: Human-in-the-Loop (HITL) Approval Gateway
        print("\n-------------------------------------------------------")
        print("  HUMAN-IN-THE-LOOP (HITL) APPROVAL GATEWAY")
        print("-------------------------------------------------------")
        print(f"  • Vehicle Target: {vehicle_id}")
        print(f"  • Maintenance Action: {sop_name}")
        print(f"  • Required Parts: {', '.join([p['part_id'] for p in required_parts])}")
        print(f"  • Est. Parts Cost: ${readiness['estimated_parts_cost_usd']:.2f}")
        print(f"  • Labor Downtime: {labor_hours} hrs")
        if not sop_found:
            print(f"  [!] BLOCKED: No repair SOP for {err_code}. Manual inspection required; no work order can be dispatched.")
        elif all_parts_ready:
            print("  • Ready to execute persistent updates to CSV files.")

        approved = auto_approve and all_parts_ready
        if not auto_approve and sop_found:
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
            exec_result = execute_approved_work_order(
                vehicle_id=vehicle_id,
                error_code=err_code,
                action_description=sop_name,
                part_ids=part_specs,
                labor_hours=labor_hours,
                approver_name=self.approver_name
            )
            if exec_result.get("confirmation") != "Success":
                print(f"\n✖ {exec_result.get('message')}\n")
                return {
                    "status": "REJECTED_OR_BLOCKED",
                    "telemetry": telemetry_result,
                    "manual_sop": sop,
                    "readiness": readiness,
                    "execution": exec_result
                }
            print(f"  ✓ {exec_result['status_summary']}")
            print(f"  ✓ Work Order Generated: {exec_result['work_order_id']}")
            print(f"  ✓ Parts Deducted: {', '.join(part_specs)}")
            if exec_result.get("remaining_stock_summary"):
                print(f"  ✓ Remaining Inventory: {exec_result['remaining_stock_summary']}")
            print("  ✓ Files Updated: parts_inventory.csv, maintenance_orders.csv, fleet_data.csv\n")

            return {
                "status": "APPROVED_AND_EXECUTED",
                "telemetry": telemetry_result,
                "manual_sop": sop,
                "readiness": readiness,
                "execution": exec_result
            }
        else:
            print("\n✖ Maintenance action NOT executed (Rejected or Missing Parts). No files modified.\n")
            return {
                "status": "REJECTED_OR_BLOCKED",
                "telemetry": telemetry_result,
                "manual_sop": sop,
                "readiness": readiness,
                "execution": None
            }


if __name__ == "__main__":
    supervisor = FleetSupervisorAgent()
    # Test on V-12
    result = supervisor.evaluate_vehicle_workflow("V-12", auto_approve=True)
