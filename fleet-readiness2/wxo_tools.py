"""
Watsonx Orchestrate Native Python Tools for Fleet Readiness
Strictly reads and writes to external data files (data/*.csv and manuals/*.txt).
Outputs human-friendly, professional operational descriptions without raw code fragments.
"""

import csv
import os
import re
import glob
import datetime
from typing import Dict, List, Any

try:
    from ibm_watsonx_orchestrate.agent_builder.tools import tool
except ImportError:
    def tool(func=None, *args, **kwargs):
        if func is not None and callable(func):
            return func
        def decorator(f):
            return f
        return decorator

# Paths resolved relative to this tool package
PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.getenv("FLEET_DATA_DIR", os.path.join(PACKAGE_DIR, "data"))
MANUALS_DIR = os.getenv("FLEET_MANUALS_DIR", os.path.join(PACKAGE_DIR, "manuals"))

FLEET_FILE = os.path.join(DATA_DIR, "fleet_data.csv")
INVENTORY_FILE = os.path.join(DATA_DIR, "parts_inventory.csv")
ORDERS_FILE = os.path.join(DATA_DIR, "maintenance_orders.csv")


def _get_data_file(filename: str) -> str:
    """Locates a data file either in configured DATA_DIR or current directory."""
    primary_path = os.path.join(DATA_DIR, filename)
    if os.path.exists(primary_path):
        return primary_path
    
    cwd_path = os.path.join(os.getcwd(), "data", filename)
    if os.path.exists(cwd_path):
        return cwd_path
        
    local_path = os.path.join(PACKAGE_DIR, filename)
    if os.path.exists(local_path):
        return local_path
        
    return primary_path


def _normalize_id(val: str) -> str:
    """Strips punctuation/spaces and converts to uppercase for flexible ID matching."""
    return re.sub(r'[^A-Za-z0-9]', '', str(val)).upper()

def _match_vehicle_id(record_id: str, query_id: str) -> bool:
    """Matches IDs like 'V10', 'v-10', 'Vehicle 10', '10' against 'V-10'."""
    r = _normalize_id(record_id)
    q = _normalize_id(query_id)
    if r == q:
        return True
    if q.startswith("VEHICLE"):
        q = "V" + q.replace("VEHICLE", "")
    if q.isdigit() and r == f"V{q}":
        return True
    return False


# -------------------------------------------------------------
# Agent 1 Tools: Telemetry & Diagnostics
# -------------------------------------------------------------

@tool
def list_fleet_vehicles() -> Dict[str, Any]:
    """Retrieves the complete list of all vehicles in the fleet and their operational status from fleet_data.csv.

    Returns:
        dict: Total vehicle count and list of all fleet assets with current operational statuses.
    """
    file_path = _get_data_file("fleet_data.csv")
    if not os.path.exists(file_path):
        return {"query_status": "File Error", "message": f"fleet_data.csv not found at {file_path}"}

    fleet = []
    with open(file_path, mode="r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            fleet.append({
                "vehicle_id": row["vehicle_id"].strip(),
                "vehicle_type": row["vehicle_type"].strip(),
                "operational_status": row["operational_status"].strip(),
                "active_fault_code": row["active_error_code"].strip(),
                "mileage_kilometers": int(row["mileage_km"])
            })

    return {
        "total_fleet_count": len(fleet),
        "fleet_vehicles": fleet
    }


@tool
def get_vehicle_telemetry(vehicle_id: str) -> Dict[str, Any]:
    """Retrieves real-time sensor telemetry, threshold breaches, and active fault codes for any vehicle from fleet_data.csv.

    Args:
        vehicle_id (str): The vehicle asset identifier (supports 'V-10', 'V10', 'V-12', 'V12', 'V-15', 'V15', 'V-18', 'V18', 'V-22', 'V22').

    Returns:
        dict: Sensor readings (engine temp, oil pressure, hydraulic pressure), operational status, and active error code.
    """
    file_path = _get_data_file("fleet_data.csv")
    if not os.path.exists(file_path):
        return {
            "query_status": "File Error",
            "message": f"fleet_data.csv not found at {file_path}. Ensure data folder is included in the package."
        }

    all_ids = []
    with open(file_path, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            all_ids.append(row["vehicle_id"].strip())
            if _match_vehicle_id(row["vehicle_id"], vehicle_id):
                temp = float(row["engine_temp_c"])
                oil = float(row["oil_pressure_psi"])
                hyd = float(row["hydraulic_pressure_psi"])
                code = row["active_error_code"].strip()

                anomalies = []
                if temp > 100.0:
                    anomalies.append(f"Engine temperature high ({temp}°C > 100°C)")
                if oil < 25.0:
                    anomalies.append(f"Low oil pressure ({oil} PSI < 25 PSI)")
                if hyd < 2000.0:
                    anomalies.append(f"Low hydraulic pressure ({hyd} PSI < 2000 PSI)")

                has_fault = (code != "NONE" or len(anomalies) > 0)
                fault_summary = f"Active Fault Code {code}" if has_fault else "Nominal - No Active Faults Detected"

                return {
                    "vehicle_id": row["vehicle_id"].strip(),
                    "vehicle_type": row["vehicle_type"].strip(),
                    "operational_status": row["operational_status"].strip(),
                    "system_health": fault_summary,
                    "engine_temperature_celsius": temp,
                    "oil_pressure_psi": oil,
                    "hydraulic_pressure_psi": hyd,
                    "mileage_kilometers": int(row["mileage_km"]),
                    "active_fault_code": code,
                    "diagnostic_alerts": anomalies if anomalies else ["All sensor readings within normal operating parameters"],
                    "maintenance_notes": row["notes"].strip()
                }

    return {
        "query_status": "Not Found",
        "message": f"Vehicle '{vehicle_id}' not found in fleet records. Available vehicle IDs: {', '.join(all_ids)}"
    }


# -------------------------------------------------------------
# Agent 2 Tool: Manuals RAG
# -------------------------------------------------------------

@tool
def retrieve_repair_sop(error_code: str) -> Dict[str, Any]:
    """Retrieves standard operating procedures, required spare parts, and labor hours from external technical manuals in manuals/ directory.

    Args:
        error_code (str): The diagnostic fault code (e.g., 'E-201', 'H-401', 'T-305', 'E-105').

    Returns:
        dict: Standard operating procedure name, root cause, required spare parts list, and estimated labor time.
    """
    clean_code = error_code.strip().upper()
    search_dir = MANUALS_DIR if os.path.exists(MANUALS_DIR) else os.path.join(os.getcwd(), "manuals")
    
    if not os.path.exists(search_dir):
        return {"query_status": "Manuals Missing", "message": f"Manuals directory not found at {search_dir}"}

    for file_path in glob.glob(os.path.join(search_dir, "*.*")):
        if file_path.endswith((".txt", ".md", ".log")):
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()

            pattern = rf"FAULT CODE:\s*{re.escape(clean_code)}.*?(?=(FAULT CODE:|================================================================================|\Z))"
            match = re.search(pattern, content, re.DOTALL | re.IGNORECASE)
            if match:
                block = match.group(0).strip()
                cause_m = re.search(r"ROOT CAUSE:\s*([^\n\r]+)", block, re.IGNORECASE)
                sop_m = re.search(r"STANDARD OPERATING PROCEDURE:\s*([^\n\r]+)", block, re.IGNORECASE)
                hours_m = re.search(r"ESTIMATED LABOR TIME:\s*([\d\.]+)\s*Hours?", block, re.IGNORECASE)

                parts_found = []
                parts_section_match = re.search(r"REQUIRED SPARE PARTS:\s*(.*?)(?=(ESTIMATED LABOR TIME:|REQUIRED TOOLING:|SEVERITY LEVEL:|\Z))", block, re.DOTALL | re.IGNORECASE)
                if parts_section_match:
                    for line in parts_section_match.group(1).splitlines():
                        line = line.strip()
                        m = re.search(r"-\s*([^:]+):\s*([A-Z0-9\-]+)\s*(?:\((.*?)\))?.*?Quantity:\s*(\d+)", line, re.IGNORECASE)
                        if m:
                            parts_found.append({
                                "part_id": m.group(2).strip(),
                                "part_description": (m.group(3) or m.group(1)).strip(),
                                "quantity_required": int(m.group(4))
                            })

                return {
                    "fault_code": clean_code,
                    "procedure_title": sop_m.group(1).strip() if sop_m else f"Standard Repair Procedure for {clean_code}",
                    "root_cause_analysis": cause_m.group(1).strip() if cause_m else "Unspecified root cause",
                    "required_parts_list": parts_found,
                    "estimated_labor_hours": float(hours_m.group(1)) if hours_m else 2.0,
                    "reference_document": os.path.basename(file_path)
                }

    return {"query_status": "Not Found", "message": f"No Standard Operating Procedure found in technical manuals for error code {clean_code}."}


# -------------------------------------------------------------
# Agent 3 Tools: Logistics, Readiness & Record Updates
# -------------------------------------------------------------

@tool
def get_part_inventory_stock(part_id: str) -> Dict[str, Any]:
    """Queries parts_inventory.csv for the live on-hand quantity, unit cost, and shelf location of a spare part.

    Args:
        part_id (str): The part ID (e.g., 'CP-90', 'GK-14', 'TM-88', 'OF-01', 'ALL').

    Returns:
        dict: Live stock quantity on hand, unit cost, bin location, and reorder status.
    """
    file_path = _get_data_file("parts_inventory.csv")
    if not os.path.exists(file_path):
        return {"query_status": "File Error", "message": f"parts_inventory.csv not found at {file_path}"}

    items = []
    with open(file_path, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            items.append({
                "part_id": r["part_id"].strip().upper(),
                "part_name": r["part_name"].strip(),
                "category": r["category"].strip(),
                "quantity_on_hand": int(r["quantity_on_hand"]),
                "minimum_threshold": int(r["minimum_threshold"]),
                "unit_cost_usd": float(r["unit_cost_usd"]),
                "bin_location": r["bin_location"].strip()
            })

    clean_id = part_id.strip().upper()
    if clean_id in ["ALL", "*", "LIST"]:
        return {"total_catalog_items": len(items), "parts_catalog": items}

    item = next((i for i in items if i["part_id"] == clean_id), None)
    if not item:
        return {
            "query_status": "Not Found",
            "message": f"Part '{part_id}' not found in inventory catalog."
        }

    status_str = f"Available in Stock ({item['quantity_on_hand']} units)" if item["quantity_on_hand"] > 0 else "Out of Stock - Reorder Required"

    return {
        "part_id": item["part_id"],
        "part_name": item["part_name"],
        "stock_level": status_str,
        "quantity_on_hand": item["quantity_on_hand"],
        "minimum_threshold": item["minimum_threshold"],
        "unit_cost_usd": item["unit_cost_usd"],
        "depot_storage_location": item["bin_location"]
    }


@tool
def assess_parts_and_readiness(vehicle_id: str, required_part_ids: List[str], labor_hours: float) -> Dict[str, Any]:
    """Checks stock availability in parts_inventory.csv, cross-references fleet_data.csv live status, and calculates military fleet readiness rating.

    Args:
        vehicle_id (str): The vehicle asset ID.
        required_part_ids (List[str]): List of part IDs needed (e.g. ['CP-90', 'GK-14']).
        labor_hours (float): Estimated repair labor hours.

    Returns:
        dict: Parts stock availability, total estimated cost, current operational state, and fleet readiness rating.
    """
    file_path = _get_data_file("parts_inventory.csv")
    fleet_path = _get_data_file("fleet_data.csv")

    if not os.path.exists(file_path):
        return {"query_status": "File Error", "message": f"parts_inventory.csv not found at {file_path}"}

    # 1. Check live vehicle status in fleet_data.csv
    current_fleet_status = "Unknown"
    active_error_code = "NONE"
    active_notes = ""
    if os.path.exists(fleet_path):
        with open(fleet_path, mode="r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if _match_vehicle_id(row["vehicle_id"], vehicle_id):
                    current_fleet_status = row["operational_status"].strip()
                    active_error_code = row["active_error_code"].strip()
                    active_notes = row["notes"].strip()
                    break

    # 2. Check parts stock
    inventory = []
    with open(file_path, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            inventory.append({
                "part_id": r["part_id"].strip().upper(),
                "part_name": r["part_name"].strip(),
                "quantity_on_hand": int(r["quantity_on_hand"]),
                "unit_cost_usd": float(r["unit_cost_usd"]),
                "bin_location": r["bin_location"].strip()
            })

    inv_map = {item["part_id"]: item for item in inventory}
    all_available = True
    parts_status = []
    total_cost = 0.0

    for pid in required_part_ids:
        pid_clean = pid.strip().upper()
        if not pid_clean:
            continue
        if pid_clean in inv_map:
            item = inv_map[pid_clean]
            in_stock = item["quantity_on_hand"] >= 1
            if not in_stock:
                all_available = False
            total_cost += item["unit_cost_usd"]
            parts_status.append({
                "part_id": pid_clean,
                "part_name": item["part_name"],
                "stock_availability": "In Stock" if in_stock else "Out of Stock",
                "quantity_on_hand": item["quantity_on_hand"],
                "storage_location": item["bin_location"]
            })
        else:
            all_available = False
            parts_status.append({
                "part_id": pid_clean,
                "part_name": "External Part",
                "stock_availability": "Not Stocked / External Order Required",
                "quantity_on_hand": 0,
                "storage_location": "External Order Required"
            })

    # 3. Determine Readiness with live status awareness
    if current_fleet_status == "Under Maintenance":
        readiness_status = f"Under Maintenance (Active Work Order in Progress - {active_notes})"
        rating = "BLUE (Under Maintenance)"
    elif current_fleet_status == "Operational" and active_error_code == "NONE":
        readiness_status = "Fully Mission Capable (Operational)"
        rating = "GREEN (FMC)"
    elif not all_available and len(required_part_ids) > 0:
        readiness_status = "Non-Mission Capable (Grounded - Required Parts Out of Stock)"
        rating = "RED (NMC)"
    elif labor_hours <= 3.0:
        readiness_status = f"Partially Mission Capable (Fast Turnaround Repair Estimated at {labor_hours} hours)"
        rating = "AMBER (PMC-Quick)"
    else:
        readiness_status = f"Degraded (Depot Maintenance Required - Estimated at {labor_hours} hours)"
        rating = "ORANGE (PMC-Heavy)"

    parts_summary = "All required parts are present in depot" if all_available else "One or more required parts are missing from depot"

    return {
        "vehicle_id": vehicle_id,
        "operational_status": current_fleet_status,
        "parts_stock_assessment": parts_summary,
        "parts_breakdown": parts_status,
        "estimated_parts_cost_usd": total_cost,
        "readiness_classification": readiness_status,
        "readiness_rating": rating
    }


@tool
def execute_approved_work_order(vehicle_id: str, error_code: str, action_description: str, part_ids: List[str], labor_hours: float, approver_name: str) -> Dict[str, Any]:
    """Updates external CSV records upon human approval: deducts parts stock, logs new maintenance work order, and sets vehicle to Under Maintenance.

    Args:
        vehicle_id (str): The vehicle asset ID.
        error_code (str): The fault code being treated.
        action_description (str): SOP or maintenance task description.
        part_ids (List[str]): List of part IDs to deduct from inventory.
        labor_hours (float): Labor hours for the repair.
        approver_name (str): The name/role of the human manager who approved the action.

    Returns:
        dict: Confirmation of work order ID generated and updated datasets.
    """
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    wo_id = f"WO-{int(datetime.datetime.now().timestamp()) % 100000}"

    inv_path = _get_data_file("parts_inventory.csv")
    orders_path = _get_data_file("maintenance_orders.csv")
    fleet_path = _get_data_file("fleet_data.csv")

    # 1. Update Inventory CSV
    inv_rows = []
    fields = ["part_id", "part_name", "category", "quantity_on_hand", "minimum_threshold", "unit_cost_usd", "bin_location"]
    with open(inv_path, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames:
            fields = list(reader.fieldnames)
        for row in reader:
            if row["part_id"].strip().upper() in [p.strip().upper() for p in part_ids]:
                qty = max(0, int(row["quantity_on_hand"]) - 1)
                row["quantity_on_hand"] = str(qty)
            inv_rows.append(row)

    with open(inv_path, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(inv_rows)

    # 2. Append Order CSV
    new_order = {
        "work_order_id": wo_id,
        "vehicle_id": vehicle_id,
        "error_code": error_code,
        "action_description": action_description,
        "parts_used": ";".join(part_ids),
        "estimated_hours": str(labor_hours),
        "status": "In-Progress",
        "approved_by": approver_name,
        "created_at": timestamp
    }
    with open(orders_path, mode="a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(new_order.keys()))
        writer.writerow(new_order)

    # 3. Update Fleet Data CSV
    fleet_rows = []
    fleet_fields = ["vehicle_id", "vehicle_type", "operational_status", "mileage_km", "engine_temp_c", "oil_pressure_psi", "hydraulic_pressure_psi", "last_service_date", "active_error_code", "notes"]
    with open(fleet_path, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames:
            fleet_fields = list(reader.fieldnames)
        for row in reader:
            if _match_vehicle_id(row["vehicle_id"], vehicle_id):
                row["operational_status"] = "Under Maintenance"
                row["notes"] = f"{wo_id} in progress: {action_description[:30]}"
            fleet_rows.append(row)

    with open(fleet_path, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fleet_fields)
        writer.writeheader()
        writer.writerows(fleet_rows)

    return {
        "confirmation": "Success",
        "work_order_id": wo_id,
        "vehicle_id": vehicle_id,
        "status_summary": f"Work Order {wo_id} created and dispatched. Stock deducted and vehicle status updated to Under Maintenance.",
        "authorized_by": approver_name,
        "timestamp": timestamp
    }


@tool
def complete_maintenance_work_order(vehicle_id: str, completion_notes: str = "Repairs and testing completed successfully", verified_by: str = "Maintenance_Officer") -> Dict[str, Any]:
    """Marks a vehicle's maintenance as completed, clears fault codes, resets operational status to Operational (FMC), and closes open work orders in CSV files.

    Args:
        vehicle_id (str): The unique vehicle ID (e.g., 'V-12', 'V-15', 'V-18').
        completion_notes (str): Notes regarding post-maintenance verification and testing.
        verified_by (str): The name/role of the inspector or officer signing off.

    Returns:
        dict: Confirmation that the vehicle is restored to Operational / Fully Mission Capable status.
    """
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d")
    clean_vid = vehicle_id.strip().upper()

    fleet_path = _get_data_file("fleet_data.csv")
    orders_path = _get_data_file("maintenance_orders.csv")

    # 1. Update fleet_data.csv
    fleet_rows = []
    fleet_fields = ["vehicle_id", "vehicle_type", "operational_status", "mileage_km", "engine_temp_c", "oil_pressure_psi", "hydraulic_pressure_psi", "last_service_date", "active_error_code", "notes"]
    updated_vehicle = None

    if os.path.exists(fleet_path):
        with open(fleet_path, mode="r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames:
                fleet_fields = list(reader.fieldnames)
            for row in reader:
                if _match_vehicle_id(row["vehicle_id"], vehicle_id):
                    row["operational_status"] = "Operational"
                    row["active_error_code"] = "NONE"
                    # Reset sensor telemetry to healthy nominal baseline
                    row["engine_temp_c"] = "86.0"
                    row["oil_pressure_psi"] = "45.0"
                    row["hydraulic_pressure_psi"] = "2800.0"
                    row["last_service_date"] = timestamp
                    row["notes"] = f"Maintenance signed off by {verified_by}: {completion_notes}"
                    updated_vehicle = dict(row)
                fleet_rows.append(row)

        with open(fleet_path, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fleet_fields)
            writer.writeheader()
            writer.writerows(fleet_rows)

    if not updated_vehicle:
        return {"query_status": "Not Found", "message": f"Vehicle '{vehicle_id}' not found in fleet_data.csv"}

    # 2. Update maintenance_orders.csv (set open orders for this vehicle to Completed)
    order_fields = ["work_order_id", "vehicle_id", "error_code", "action_description", "parts_used", "estimated_hours", "status", "approved_by", "created_at"]
    closed_orders = []
    if os.path.exists(orders_path):
        order_rows = []
        with open(orders_path, mode="r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames:
                order_fields = list(reader.fieldnames)
            for row in reader:
                if _match_vehicle_id(row["vehicle_id"], vehicle_id) and row["status"] != "Completed":
                    row["status"] = "Completed"
                    closed_orders.append(row["work_order_id"])
                order_rows.append(row)

        with open(orders_path, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=order_fields)
            writer.writeheader()
            writer.writerows(order_rows)

    return {
        "confirmation": "Success",
        "vehicle_id": clean_vid,
        "operational_status": "Operational",
        "readiness_rating": "GREEN (Fully Mission Capable - FMC)",
        "active_error_code": "NONE",
        "closed_work_orders": closed_orders,
        "verified_by": verified_by,
        "service_date": timestamp,
        "summary": f"Vehicle {clean_vid} maintenance successfully completed and verified. Restored to Fully Mission Capable (FMC)."
    }
