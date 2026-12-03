"""
Sample Orchestrate tool that reads fleet data from a watsonx.data table through Presto.
Connectivity check only: it does not touch wxo_tools.py or the CSV files.

Credentials come from an Orchestrate key_value connection (app_id: watsonx_data) with keys:
  host, port, username, api_key, catalog, schema
For watsonx.data the username is `ibmlhapikey_<your user id>` and the password is your API key.
"""

import os
import re
from typing import Any, Dict

from ibm_watsonx_orchestrate.agent_builder.tools import tool
from ibm_watsonx_orchestrate.agent_builder.connections import ConnectionType
from ibm_watsonx_orchestrate.run import connections

WXD_APP_ID = "watsonx_data"
TABLE = "fleet_data"


def _wxd_config() -> Dict[str, str]:
    """Reads the connection inside Orchestrate; falls back to WXD_* env vars for local runs."""
    try:
        creds = connections.key_value(WXD_APP_ID)
        if creds:
            return dict(creds)
    except (Exception, SystemExit):  # the SDK calls sys.exit(1) when the connection isn't available
        pass
    return {
        "host": os.getenv("WXD_HOST", ""),
        "port": os.getenv("WXD_PORT", "443"),
        "username": os.getenv("WXD_USERNAME", ""),
        "api_key": os.getenv("WXD_API_KEY", ""),
        "catalog": os.getenv("WXD_CATALOG", "iceberg_data"),
        "schema": os.getenv("WXD_SCHEMA", "fleet"),
    }


def _ident(value: str) -> str:
    """Catalog/schema names are interpolated into SQL, so allow identifiers only."""
    if not re.fullmatch(r"[A-Za-z0-9_]+", value or ""):
        raise ValueError(f"Invalid SQL identifier: {value!r}")
    return value


@tool(expected_credentials=[{"app_id": WXD_APP_ID, "type": ConnectionType.KEY_VALUE}])
def get_vehicle_telemetry_wxd(vehicle_id: str) -> Dict[str, Any]:
    """Retrieves a vehicle's status, sensor readings and active fault code from the watsonx.data fleet_data table (sample connectivity check).

    Args:
        vehicle_id (str): The vehicle asset identifier (e.g. 'V-12').

    Returns:
        dict: Vehicle row from watsonx.data, or an error message if the connection or query fails.
    """
    import prestodb  # imported here so the tool package loads even if the driver is missing

    cfg = _wxd_config()
    missing = [k for k in ("host", "username", "api_key") if not cfg.get(k)]
    if missing:
        return {"query_status": "Config Error", "message": f"Missing watsonx.data connection keys: {', '.join(missing)}"}

    catalog = _ident(cfg.get("catalog", "iceberg_data"))
    schema = _ident(cfg.get("schema", "fleet"))
    vid = re.sub(r"[^A-Za-z0-9]", "", str(vehicle_id)).upper()
    if vid.isdigit():
        vid = f"V{vid}"
    vid = f"{vid[0]}-{vid[1:]}" if len(vid) > 1 and vid[0].isalpha() else vid

    try:
        with prestodb.dbapi.connect(
            host=cfg["host"],
            port=int(cfg.get("port", 443)),
            user=cfg["username"],
            catalog=catalog,
            schema=schema,
            http_scheme="https",
            auth=prestodb.auth.BasicAuthentication(cfg["username"], cfg["api_key"]),
        ) as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT vehicle_id, vehicle_type, operational_status, mileage_km, engine_temp_c, "
                "oil_pressure_psi, hydraulic_pressure_psi, active_error_code, notes "
                f"FROM {catalog}.{schema}.{TABLE} WHERE vehicle_id = ?",
                [vid],
            )
            row = cur.fetchone()
    except Exception as e:
        return {"query_status": "Connection Error", "message": f"{type(e).__name__}: {e}"}

    if not row:
        return {"query_status": "Not Found", "message": f"Vehicle '{vehicle_id}' not found in {catalog}.{schema}.{TABLE}."}

    keys = ["vehicle_id", "vehicle_type", "operational_status", "mileage_km", "engine_temp_c",
            "oil_pressure_psi", "hydraulic_pressure_psi", "active_error_code", "notes"]
    return {"source": f"watsonx.data ({catalog}.{schema}.{TABLE})", **dict(zip(keys, row))}
