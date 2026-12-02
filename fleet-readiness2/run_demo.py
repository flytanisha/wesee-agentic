"""
Interactive Fleet Readiness 4-Agent Workflow Demonstration
Run this to test the entire agentic pipeline locally on your machine.
"""

import os
import sys
import time

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from supervisor_orchestrator import FleetSupervisorAgent
from tools.telemetry_tool import _load_fleet_data

def print_header(title: str):
    print("\n" + "=" * 65)
    print(f"  {title.center(61)}")
    print("=" * 65 + "\n")

def display_current_fleet_table():
    vehicles = _load_fleet_data()
    print("CURRENT FLEET STATUS (from fleet_data.csv):")
    print("-" * 75)
    print(f"{'ID':<6} | {'Vehicle Type':<24} | {'Status':<16} | {'Fault Code':<10} | {'Temp (°C)':<8}")
    print("-" * 75)
    for v in vehicles:
        print(f"{v['vehicle_id']:<6} | {v['vehicle_type']:<24} | {v['operational_status']:<16} | {v['active_error_code']:<10} | {v['engine_temp_c']:<8}")
    print("-" * 75 + "\n")

def run_interactive_session():
    print_header("FLEET READINESS & AUTONOMOUS MAINTENANCE WORKFLOW")
    print("This simulation runs the 4-Agent system locally on your machine:")
    print("  • Supervisor Agent : Team Leader & HITL Orchestrator")
    print("  • Agent 1 (Diagnostics) : Reads telemetry from CSV & detects fault codes")
    print("  • Agent 2 (Manuals RAG) : Retrieves repair SOP & parts list from text manuals")
    print("  • Agent 3 (Logistics)   : Checks inventory, evaluates readiness & updates records")
    print()

    display_current_fleet_table()

    # Prompt user for vehicle selection
    print("Available Test Cases:")
    print("  1) V-12: Engine Overheating (E-201) -> In Stock -> Needs Approval -> Updates CSV")
    print("  2) V-18: Transmission Slippage (T-305) -> Part Out of Stock -> Grounded (NMC)")
    print("  3) V-15: Turret Pressure Drop (H-401) -> In Stock -> Needs Approval")
    print("  4) V-10: Healthy Vehicle (Nominal) -> No Maintenance Needed")
    print("  5) Custom Vehicle ID")
    
    choice = input("\nSelect a test case [1-5] (default: 1): ").strip()
    if choice == "2":
        selected_id = "V-18"
    elif choice == "3":
        selected_id = "V-15"
    elif choice == "4":
        selected_id = "V-10"
    elif choice == "5":
        selected_id = input("Enter Vehicle ID (e.g. V-12, V-22): ").strip().upper()
    else:
        selected_id = "V-12"

    print(f"\n[Starting Multi-Agent Workflow for {selected_id}...]")
    time.sleep(0.5)

    supervisor = FleetSupervisorAgent(approver_name="Commander_Tester")
    supervisor.evaluate_vehicle_workflow(selected_id, auto_approve=False)

    print("\n" + "=" * 65)
    print("  POST-WORKFLOW FLEET STATE:")
    print("=" * 65)
    display_current_fleet_table()

if __name__ == "__main__":
    run_interactive_session()
