"""
Interactive Fleet Readiness 4-Agent Workflow Demonstration
Run this to test the entire agentic pipeline locally on your machine.
"""

import os
import sys
import time

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from supervisor_orchestrator import FleetSupervisorAgent
import wxo_tools as _wxo

# Plain functions (works with or without the IBM ADK installed)
list_fleet_vehicles = _wxo.local_tool(_wxo.list_fleet_vehicles)
get_vehicle_telemetry = _wxo.local_tool(_wxo.get_vehicle_telemetry)

def print_header(title: str):
    print("\n" + "=" * 65)
    print(f"  {title.center(61)}")
    print("=" * 65 + "\n")

def display_current_fleet_table():
    vehicles = list_fleet_vehicles()["fleet_vehicles"]
    print("CURRENT FLEET STATUS (from fleet_data.csv):")
    print("-" * 75)
    print(f"{'ID':<6} | {'Vehicle Type':<24} | {'Status':<16} | {'Fault Code':<10} | {'Temp (°C)':<8}")
    print("-" * 75)
    for v in vehicles:
        temp = get_vehicle_telemetry(v['vehicle_id'])['engine_temperature_celsius']
        print(f"{v['vehicle_id']:<6} | {v['vehicle_type']:<24} | {v['operational_status']:<16} | {v['active_fault_code']:<10} | {temp:<8}")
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
    test_cases = [
        ("V-12", "Engine Overheating (E-201) -> Parts available (CP-90 Low Stock) -> Needs Approval -> Updates CSV"),
        ("V-18", "Transmission Slippage (T-305) -> TM-88 Out of Stock -> Grounded (NMC), blocked"),
        ("V-15", "Turret Pressure Drop (H-401) -> Parts available (HV-12 Low Stock) -> Needs Approval"),
        ("V-10", "Healthy Vehicle (Nominal) -> No Maintenance Needed"),
        ("V-30", "Brake Fault (B-210) -> Parts available (BC-33 Low Stock) -> Needs Approval"),
        ("V-33", "Fuel Starvation (F-120) -> FI-18 Out of Stock -> Grounded (NMC), blocked"),
        ("V-36", "Charging Fault (A-501) -> BT-12 Out of Stock -> NMC, blocked"),
        ("V-40", "Low Oil Pressure (E-105) -> OF-01 In Stock -> Needs Approval"),
    ]
    custom_choice = str(len(test_cases) + 1)

    print("Available Test Cases:")
    for i, (vid, desc) in enumerate(test_cases, start=1):
        print(f"  {i}) {vid}: {desc}")
    print(f"  {custom_choice}) Custom Vehicle ID")

    choice = input(f"\nSelect a test case [1-{custom_choice}] (default: 1): ").strip()
    if choice == custom_choice:
        selected_id = input("Enter Vehicle ID (e.g. V-12, V-22): ").strip().upper()
    elif choice.isdigit() and 1 <= int(choice) <= len(test_cases):
        selected_id = test_cases[int(choice) - 1][0]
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
