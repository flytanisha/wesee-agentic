"""
Agent 3 Tool: Logistics, Fleet Readiness & Maintenance Execution
Checks parts inventory in CSV, assesses fleet readiness level, and updates records on approval.
"""

import csv
import os
import datetime
from typing import Dict, List, Any, Optional

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")

FLEET_FILE = os.path.join(DATA_DIR, "fleet_data.csv")
INVENTORY_FILE = os.path.join(DATA_DIR, "parts_inventory.csv")
ORDERS_FILE = os.path.join(DATA_DIR, "maintenance_orders.csv")


def _read_inventory(file_path: Optional[str] = None) -> List[Dict[str, Any]]:
    path = file_path or INVENTORY_FILE
    if not os.path.exists(path):
        raise FileNotFoundError(f"Parts inventory not found at: {path}")
    items = []
    with open(path, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            items.append({
                "part_id": r["part_id"].strip(),
                "part_name": r["part_name"].strip(),
                "category": r["category"].strip(),
                "quantity_on_hand": int(r["quantity_on_hand"]),
                "minimum_threshold": int(r["minimum_threshold"]),
                "unit_cost_usd": float(r["unit_cost_usd"]),
                "bin_location": r["bin_location"].strip()
            })
    return items


def check_parts_availability(required_parts: List[Dict[str, Any]], inventory_path: Optional[str] = None) -> Dict[str, Any]:
    """
    Checks if all required spare parts are available in the local inventory.
    
    Args:
        required_parts: List of dicts with 'part_id' and 'quantity_required' (e.g. [{'part_id': 'CP-90', 'quantity_required': 1}])
        inventory_path: Optional path to parts_inventory.csv
        
    Returns:
        Summary detailing availability, stock levels, location, and total parts cost.
    """
    inventory = _read_inventory(inventory_path)
    inv_map = {item["part_id"].upper(): item for item in inventory}
    
    all_available = True
    parts_status = []
    total_cost = 0.0
    
    for req in required_parts:
        pid = req.get("part_id", "").strip().upper()
        needed_qty = req.get("quantity_required", 1)
        
        if pid in inv_map:
            stock_item = inv_map[pid]
            available_qty = stock_item["quantity_on_hand"]
            is_in_stock = available_qty >= needed_qty
            if not is_in_stock:
                all_available = False
                
            cost = needed_qty * stock_item["unit_cost_usd"]
            total_cost += cost
            
            parts_status.append({
                "part_id": pid,
                "part_name": stock_item["part_name"],
                "quantity_needed": needed_qty,
                "quantity_on_hand": available_qty,
                "in_stock": is_in_stock,
                "bin_location": stock_item["bin_location"],
                "total_cost_usd": cost
            })
        else:
            all_available = False
            parts_status.append({
                "part_id": pid,
                "part_name": req.get("part_description", "Unknown Part"),
                "quantity_needed": needed_qty,
                "quantity_on_hand": 0,
                "in_stock": False,
                "bin_location": "Not Stocked / External Order Required",
                "total_cost_usd": 0.0
            })
            
    return {
        "all_parts_available": all_available,
        "parts_breakdown": parts_status,
        "estimated_total_parts_cost_usd": total_cost
    }


def calculate_fleet_readiness(
    vehicle_id: str,
    has_active_fault: bool,
    error_code: str,
    parts_available: bool,
    labor_hours: float
) -> Dict[str, Any]:
    """
    Computes standard military/fleet operational readiness classification.
    """
    if not has_active_fault or error_code == "NONE":
        return {
            "vehicle_id": vehicle_id,
            "readiness_code": "FMC",
            "readiness_status": "Fully Mission Capable",
            "operational_rating": "GREEN",
            "recommendation": "Vehicle is fully operational and cleared for deployment."
        }
        
    if not parts_available:
        return {
            "vehicle_id": vehicle_id,
            "readiness_code": "NMC",
            "readiness_status": "Non-Mission Capable (Grounded)",
            "operational_rating": "RED",
            "recommendation": "Required spare parts are out of stock. Ground vehicle and initiate emergency procurement."
        }
        
    if labor_hours <= 3.0:
        return {
            "vehicle_id": vehicle_id,
            "readiness_code": "PMC-QUICK",
            "readiness_status": "Partially Mission Capable (Fast Turnaround)",
            "operational_rating": "AMBER",
            "recommendation": f"Parts available in depot. Authorize quick repair ({labor_hours} hrs) to restore to FMC."
        }
    else:
        return {
            "vehicle_id": vehicle_id,
            "readiness_code": "PMC-HEAVY",
            "readiness_status": "Degraded (Requires Depot Service)",
            "operational_rating": "ORANGE",
            "recommendation": f"Heavy maintenance required ({labor_hours} hrs). Schedule shop bay."
        }


def execute_maintenance_action(
    vehicle_id: str,
    error_code: str,
    action_description: str,
    parts_to_use: List[Dict[str, Any]],
    labor_hours: float,
    approved_by: str = "Commanding_Officer"
) -> Dict[str, Any]:
    """
    PERSISTENT FILE UPDATE: Executes the approved maintenance action by updating:
    1. parts_inventory.csv (deducts reserved quantities)
    2. maintenance_orders.csv (creates new work order record)
    3. fleet_data.csv (updates vehicle operational status)
    """
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    work_order_id = f"WO-{int(datetime.datetime.now().timestamp()) % 100000}"
    
    # 1. Deduct Inventory
    inventory = _read_inventory(INVENTORY_FILE)
    parts_deducted = []
    
    for req in parts_to_use:
        pid = req.get("part_id", "").strip().upper()
        needed_qty = req.get("quantity_required", req.get("quantity_needed", 1))
        for item in inventory:
            if item["part_id"].upper() == pid:
                item["quantity_on_hand"] = max(0, item["quantity_on_hand"] - needed_qty)
                parts_deducted.append(f"{pid} (x{needed_qty})")
                
    # Write back inventory
    with open(INVENTORY_FILE, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["part_id", "part_name", "category", "quantity_on_hand", "minimum_threshold", "unit_cost_usd", "bin_location"])
        writer.writeheader()
        writer.writerows(inventory)
        
    # 2. Append Maintenance Order
    parts_str = ";".join([p.get("part_id", "") for p in parts_to_use])
    new_order = {
        "work_order_id": work_order_id,
        "vehicle_id": vehicle_id,
        "error_code": error_code,
        "action_description": action_description,
        "parts_used": parts_str,
        "estimated_hours": str(labor_hours),
        "status": "In-Progress",
        "approved_by": approved_by,
        "created_at": timestamp
    }
    
    with open(ORDERS_FILE, mode="a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(new_order.keys()))
        writer.writerow(new_order)
        
    # 3. Update Fleet Data Status
    fleet_rows = []
    with open(FLEET_FILE, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        for row in reader:
            if row["vehicle_id"].upper() == vehicle_id.upper():
                row["operational_status"] = "Under Maintenance"
                row["notes"] = f"{work_order_id} active: {action_description[:30]}"
            fleet_rows.append(row)
            
    with open(FLEET_FILE, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(fleet_rows)
        
    return {
        "success": True,
        "work_order_id": work_order_id,
        "vehicle_id": vehicle_id,
        "status": "Work Order Dispatched & Records Updated",
        "parts_allocated": parts_deducted,
        "approved_by": approved_by,
        "timestamp": timestamp,
        "files_updated": [
            "parts_inventory.csv",
            "maintenance_orders.csv",
            "fleet_data.csv"
        ]
    }


if __name__ == "__main__":
    print("Testing Agent 3 Tool:")
    avail = check_parts_availability([{"part_id": "CP-90", "quantity_required": 1}])
    print("Parts Check:", avail)
