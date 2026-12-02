"""
Agent 1 Tool: Fleet Telemetry & Diagnostic Reader
Reads fleet data from CSV, evaluates sensor thresholds, and extracts error codes.
"""

import csv
import os
from typing import Dict, List, Any, Optional

DATA_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "fleet_data.csv")

def _load_fleet_data(file_path: Optional[str] = None) -> List[Dict[str, Any]]:
    path = file_path or DATA_PATH
    if not os.path.exists(path):
        raise FileNotFoundError(f"Fleet data file not found at: {path}")
    
    vehicles = []
    with open(path, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            vehicles.append({
                "vehicle_id": row["vehicle_id"].strip(),
                "vehicle_type": row["vehicle_type"].strip(),
                "operational_status": row["operational_status"].strip(),
                "mileage_km": int(row["mileage_km"]),
                "engine_temp_c": float(row["engine_temp_c"]),
                "oil_pressure_psi": float(row["oil_pressure_psi"]),
                "hydraulic_pressure_psi": float(row["hydraulic_pressure_psi"]),
                "last_service_date": row["last_service_date"].strip(),
                "active_error_code": row["active_error_code"].strip(),
                "notes": row["notes"].strip(),
            })
    return vehicles


def get_vehicle_telemetry(vehicle_id: str, file_path: Optional[str] = None) -> Dict[str, Any]:
    """
    Retrieves real-time telemetry, diagnostic readings, and active fault codes for a specific vehicle.
    
    Args:
        vehicle_id: The unique asset identifier (e.g., 'V-10', 'V-12', 'V-15', 'V-18').
        file_path: Optional override path to the fleet_data.csv file.
        
    Returns:
        Dictionary containing vehicle metadata, sensor telemetry, threshold breaches, and error codes.
    """
    vehicles = _load_fleet_data(file_path)
    vehicle = next((v for v in vehicles if v["vehicle_id"].upper() == vehicle_id.strip().upper()), None)
    
    if not vehicle:
        return {
            "found": False,
            "error": f"Vehicle '{vehicle_id}' not found in fleet records.",
            "available_vehicles": [v["vehicle_id"] for v in vehicles]
        }
    
    # Analyze thresholds
    anomalies = []
    if vehicle["engine_temp_c"] > 100.0:
        anomalies.append(f"CRITICAL: Engine temperature high ({vehicle['engine_temp_c']}°C > 100°C)")
    elif vehicle["engine_temp_c"] > 90.0:
        anomalies.append(f"WARNING: Engine temperature elevated ({vehicle['engine_temp_c']}°C)")
        
    if vehicle["oil_pressure_psi"] < 25.0:
        anomalies.append(f"CRITICAL: Low oil pressure ({vehicle['oil_pressure_psi']} PSI < 25 PSI)")
        
    if vehicle["hydraulic_pressure_psi"] < 2000.0:
        anomalies.append(f"WARNING: Low hydraulic pressure ({vehicle['hydraulic_pressure_psi']} PSI < 2000 PSI)")
    
    has_fault = vehicle["active_error_code"] != "NONE" or len(anomalies) > 0
    
    return {
        "found": True,
        "vehicle_id": vehicle["vehicle_id"],
        "vehicle_type": vehicle["vehicle_type"],
        "operational_status": vehicle["operational_status"],
        "telemetry": {
            "engine_temp_c": vehicle["engine_temp_c"],
            "oil_pressure_psi": vehicle["oil_pressure_psi"],
            "hydraulic_pressure_psi": vehicle["hydraulic_pressure_psi"],
            "mileage_km": vehicle["mileage_km"],
        },
        "last_service_date": vehicle["last_service_date"],
        "active_error_code": vehicle["active_error_code"],
        "has_active_fault": has_fault,
        "anomalies_detected": anomalies,
        "notes": vehicle["notes"]
    }


def list_faulted_vehicles(file_path: Optional[str] = None) -> Dict[str, Any]:
    """
    Scans the entire fleet and returns all vehicles with active error codes or anomalous sensor readings.
    """
    vehicles = _load_fleet_data(file_path)
    faulted = []
    for v in vehicles:
        diag = get_vehicle_telemetry(v["vehicle_id"], file_path)
        if diag["has_active_fault"]:
            faulted.append({
                "vehicle_id": v["vehicle_id"],
                "vehicle_type": v["vehicle_type"],
                "operational_status": v["operational_status"],
                "active_error_code": v["active_error_code"],
                "anomalies": diag["anomalies_detected"]
            })
            
    return {
        "total_fleet_size": len(vehicles),
        "faulted_count": len(faulted),
        "faulted_vehicles": faulted
    }


if __name__ == "__main__":
    print("Testing Agent 1 Tool:")
    print("Faulted Vehicles:", list_faulted_vehicles())
    print("Telemetry for V-12:", get_vehicle_telemetry("V-12"))
