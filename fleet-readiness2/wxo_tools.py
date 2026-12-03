"""
Watsonx Orchestrate Native Python Tools for Fleet Readiness
Reads and writes the fleet tables in watsonx.data (fleet_catalog.fleet.*) through Presto,
and reads technical manuals from manuals/*.txt.
Outputs human-friendly, professional operational descriptions without raw code fragments.

Connection: Orchestrate key_value connection `watsonx_data` (host, port, username, api_key, catalog, schema).
For local runs the same values are read from WXD_* environment variables or fleet-readiness2/.env.
"""

import os
import re
import glob
import datetime
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Any, Tuple, Optional

try:
    from ibm_watsonx_orchestrate.agent_builder.tools import tool #type:ignore
    from ibm_watsonx_orchestrate.agent_builder.connections import ConnectionType #type:ignore
    from ibm_watsonx_orchestrate.run import connections #type:ignore
except ImportError:
    connections = None

    class ConnectionType:
        KEY_VALUE = "key_value"

    def tool(func=None, *args, **kwargs):
        if func is not None and callable(func):
            return func
        def decorator(f):
            return f
        return decorator

def local_tool(t):
    """Returns the plain Python function behind an @tool.

    When the IBM ADK is installed, @tool turns each function into a PythonTool whose call
    returns a ToolResponse wrapper instead of the dict. Local callers (server.py,
    supervisor_orchestrator.py, run_demo.py) use this to get the dict in both cases.
    """
    return getattr(t, "fn", t)


# Paths resolved relative to this tool package
PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
MANUALS_DIR = os.getenv("FLEET_MANUALS_DIR", os.path.join(PACKAGE_DIR, "manuals"))

# -------------------------------------------------------------
# watsonx.data data store (Presto)
# -------------------------------------------------------------

WXD_APP_ID = "watsonx_data"
_WXD_CREDS = [{"app_id": WXD_APP_ID, "type": ConnectionType.KEY_VALUE}]

# Primary key column of each table; used for row-level UPDATEs.
_TABLE_KEYS = {
    "fleet_data": "vehicle_id",
    "parts_inventory": "part_id",
    "maintenance_orders": "work_order_id",
}


_TYPE_CACHE: Dict[str, Dict[str, str]] = {}


class DataStoreError(Exception):
    """Raised when the watsonx.data tables cannot be reached or queried."""


def _local_env() -> Dict[str, str]:
    """WXD_* values from the process environment, falling back to a local .env file next to this module."""
    values: Dict[str, str] = {}
    env_path = os.path.join(PACKAGE_DIR, ".env")
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    values[k.strip()] = v.strip().strip('"').strip("'")
    values.update({k: v for k, v in os.environ.items() if k.startswith("WXD_")})
    return values


def _wxd_config() -> Dict[str, str]:
    """Reads WXD_* variables when set (local runs); otherwise the Orchestrate connection."""
    env = _local_env()
    if connections is not None and not env.get("WXD_HOST"):
        try:
            creds = connections.key_value(WXD_APP_ID)
            if creds:
                return dict(creds)
        except (Exception, SystemExit):  # the SDK calls sys.exit(1) when the connection isn't available
            pass
    return {
        "host": env.get("WXD_HOST", ""),
        "port": env.get("WXD_PORT", "443"),
        "username": env.get("WXD_USERNAME", ""),
        "api_key": env.get("WXD_API_KEY", ""),
        "catalog": env.get("WXD_CATALOG", "fleet_catalog"),
        "schema": env.get("WXD_SCHEMA", "fleet"),
    }


def _ident(value: str) -> str:
    """Catalog/schema/table/column names are interpolated into SQL, so allow identifiers only."""
    if not re.fullmatch(r"[A-Za-z0-9_]+", value or ""):
        raise DataStoreError(f"Invalid SQL identifier: {value!r}")
    return value


def _connect():
    """Opens a Presto connection. Returns (connection, cfg)."""
    try:
        import prestodb  # imported here so the tool package loads even if the driver is missing
    except ImportError as e:
        raise DataStoreError("The 'presto-python-client' package is not installed.") from e

    cfg = _wxd_config()
    missing = [k for k in ("host", "username", "api_key") if not cfg.get(k)]
    if missing:
        raise DataStoreError(f"Missing watsonx.data connection keys: {', '.join(missing)}")
    try:
        conn = prestodb.dbapi.connect(
            host=cfg["host"],
            port=int(cfg.get("port") or 443),
            user=cfg["username"],
            catalog=_ident(cfg.get("catalog") or "fleet_catalog"),
            schema=_ident(cfg.get("schema") or "fleet"),
            http_scheme="https",
            auth=prestodb.auth.BasicAuthentication(cfg["username"], cfg["api_key"]),
            request_timeout=60,
        )
    except Exception as e:
        raise DataStoreError(f"Could not connect to watsonx.data: {type(e).__name__}: {e}") from e
    return conn, cfg


def _exec(cur, sql: str) -> List[Any]:
    """Runs a statement to completion (Presto DML only executes once the results are fetched).

    The watsonx.data auth service (AMS) sometimes times out on the first call after a quiet period
    (HTTP 401 'AMS authenticate failed ... timeout'). That failure happens before the statement runs,
    so it is retried; the retry lands on a warm service.
    """
    for attempt in (1, 2, 3):
        try:
            cur.execute(sql)
            return cur.fetchall()
        except Exception as e:
            if attempt < 3 and "AMS authenticate failed" in str(e) and "timeout" in str(e):
                continue
            raise DataStoreError(f"watsonx.data query failed: {type(e).__name__}: {e}") from e
    return []


def _fqn(cfg: Dict[str, str], table: str) -> str:
    if table not in _TABLE_KEYS:
        raise DataStoreError(f"Unknown table '{table}'.")
    return f"{_ident(cfg.get('catalog') or 'fleet_catalog')}.{_ident(cfg.get('schema') or 'fleet')}.{table}"


def _lit(value: Any, col_type: str) -> str:
    """Renders a Python/string value as a SQL literal for the given Presto column type."""
    text = "" if value is None else str(value)
    quoted = "'" + text.replace("'", "''") + "'"
    t = col_type.lower()
    try:
        if t in ("integer", "bigint", "smallint", "tinyint"):
            return str(int(float(text)))
        if t in ("double", "real") or t.startswith("decimal"):
            return repr(float(text))
    except ValueError as e:
        raise DataStoreError(f"Invalid numeric value {text!r} for a {col_type} column.") from e
    if t == "date":
        return f"DATE '{text[:10].replace(chr(39), '')}'"
    if t.startswith("timestamp"):
        # Accept ISO ('2026-01-15T09:00:00Z') and plain ('2026-01-15 09:00:00') input; Presto wants '... UTC'.
        ts = text.strip().replace("T", " ")
        ts = re.sub(r"(Z|\s*UTC)$", "", ts).strip()
        if t.endswith("time zone"):
            ts += " UTC"
        return f"CAST('{ts.replace(chr(39), '')}' AS {col_type.upper()})"
    return quoted


def _column_types(cur, cfg: Dict[str, str], table: str) -> Dict[str, str]:
    key = _fqn(cfg, table)
    if key not in _TYPE_CACHE:  # column types never change at runtime, so DESCRIBE once per process
        _TYPE_CACHE[key] = {r[0]: r[1] for r in _exec(cur, f"DESCRIBE {key}")}
    return _TYPE_CACHE[key]


class _Rows(list):
    """Rows as read from a table, plus an untouched snapshot so a later write only sends what changed."""
    snapshot: List[Dict[str, str]]


def _fetch(cur, cfg: Dict[str, str], table: str) -> Tuple[List[str], List[Dict[str, str]]]:
    raw = _exec(cur, f"SELECT * FROM {_fqn(cfg, table)}")
    fields = [d[0] for d in cur.description]
    rows = _Rows({f: ("" if v is None else str(v)) for f, v in zip(fields, r)} for r in raw)
    rows.snapshot = [dict(r) for r in rows]
    return fields, rows


def _read_table(table: str) -> Tuple[List[str], List[Dict[str, str]]]:
    """Returns (column names, rows as dicts of strings) for a fleet table."""
    conn, cfg = _connect()
    with conn:
        return _fetch(conn.cursor(), cfg, table)


def _parallel(*calls):
    """Runs independent callables concurrently (each Presto round trip takes seconds) and returns their results in order."""
    with ThreadPoolExecutor(max_workers=len(calls)) as pool:
        futures = [pool.submit(c) for c in calls]
        return [f.result() for f in futures]


def _read_tables(*tables: str):
    """Reads several tables at the same time. Returns one (fields, rows) pair per table, in order."""
    return _parallel(*[(lambda t=t: _read_table(t)) for t in tables])


def _insert_rows(cur, cfg: Dict[str, str], table: str, types: Dict[str, str], rows: List[Dict[str, Any]]) -> None:
    """Inserts all rows with a single INSERT statement."""
    cols = list(types.keys())
    values = ", ".join("(" + ", ".join(_lit(r.get(c, ""), types[c]) for c in cols) + ")" for r in rows)
    _exec(cur, f"INSERT INTO {_fqn(cfg, table)} ({', '.join(_ident(c) for c in cols)}) VALUES {values}")


def _write_table(table: str, fields: List[str], rows: List[Dict[str, str]]) -> None:
    """Saves edited rows with one UPDATE (and at most one INSERT): only the rows and columns that differ from
    what was read are sent, matched on the primary key, so rows edited in the watsonx.data console are left alone."""
    key = _TABLE_KEYS.get(table)
    if not key:
        raise DataStoreError(f"Unknown table '{table}'.")
    conn, cfg = _connect()
    with conn:
        cur = conn.cursor()
        types = _column_types(cur, cfg, table)
        snapshot = getattr(rows, "snapshot", None)
        if snapshot is None:  # rows were not read through _read_table; compare with the current table contents
            _, snapshot = _fetch(cur, cfg, table)
        current = {r[key]: r for r in snapshot}

        new_rows, changed = [], []
        for row in rows:
            old = current.get(row[key])
            if old is None:
                new_rows.append(row)
                continue
            cols = [f for f in fields if f != key and _lit(row[f], types[f]) != _lit(old.get(f, ""), types[f])]
            if cols:
                changed.append((row, cols))

        if changed:
            sets = []
            for col in [f for f in fields if any(f in cs for _, cs in changed)]:
                whens = " ".join(
                    f"WHEN {_lit(r[key], types[key])} THEN {_lit(r[col], types[col])}" for r, cs in changed if col in cs
                )
                sets.append(f"{_ident(col)} = CASE {_ident(key)} {whens} ELSE {_ident(col)} END")
            keys = ", ".join(_lit(r[key], types[key]) for r, _ in changed)
            _exec(cur, f"UPDATE {_fqn(cfg, table)} SET {', '.join(sets)} WHERE {_ident(key)} IN ({keys})")
        if new_rows:
            _insert_rows(cur, cfg, table, types, new_rows)

    if isinstance(rows, _Rows):
        rows.snapshot = [dict(r) for r in rows]


def _append_row(table: str, fields: List[str], row: Dict[str, Any]) -> None:
    """Inserts one new row into a fleet table."""
    conn, cfg = _connect()
    with conn:
        cur = conn.cursor()
        _insert_rows(cur, cfg, table, _column_types(cur, cfg, table), [row])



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
        q = q[len("VEHICLE"):]
    if q.isdigit():
        q = f"V{q}"
    return r == q


def _normalize_fault_code(code: str) -> str:
    """Normalizes 'E201', 'e 201', 'E_201' to the manual format 'E-201'."""
    c = str(code).strip().upper()
    m = re.match(r"^([A-Z]+)[\s\-_]*(\d+)$", c)
    return f"{m.group(1)}-{m.group(2)}" if m else c


def _parse_part_requirements(part_specs: Any) -> Tuple[Dict[str, int], List[str]]:
    """Parses part specifications into {part_id: quantity}.
    Handles:
    - Lists of strings: ['CP-90:1', 'GK-14:2'], ['CP-90', 'GK-14'], ['CP-90 (Coolant Pump Assembly)']
    - Single strings: 'CP-90:1, GK-14:1' or 'CP-90, GK-14'
    - Dicts: [{'part_id': 'CP-90', 'quantity': 1}]
    - Parenthetical quantities: 'CP-90 (x2)', 'CP-90 (Qty: 2)', 'CP-90: 2'
    """
    required: Dict[str, int] = {}
    invalid: List[str] = []

    if isinstance(part_specs, str):
        specs = [s.strip() for s in re.split(r'[,;\n]+', part_specs) if s.strip()]
    elif isinstance(part_specs, (list, tuple)):
        specs = list(part_specs)
    else:
        specs = [part_specs] if part_specs else []

    for item in specs:
        if not item:
            continue
        if isinstance(item, dict):
            pid = str(item.get("part_id") or item.get("id") or item.get("part") or "").strip().upper()
            qty = int(item.get("quantity") or item.get("quantity_required") or item.get("qty") or 1)
            if pid:
                required[pid] = required.get(pid, 0) + max(1, qty)
            continue

        text = str(item).strip()
        part_match = re.search(r'\b([A-Za-z]{1,4}-\d{1,4})\b', text)
        if not part_match:
            part_match = re.search(r'^\s*([A-Za-z0-9\-]+)', text)

        if not part_match:
            invalid.append(text)
            continue

        pid = part_match.group(1).upper()
        qty = 1
        qty_match = re.search(r'(?:[:xX*]|qty[:\s]*|quantity[:\s]*|need[:\s]*)\s*(\d+)', text, re.IGNORECASE)
        if qty_match:
            try:
                qty = int(qty_match.group(1))
            except ValueError:
                qty = 1
        else:
            tail_match = re.search(r'\b' + re.escape(pid) + r'\b\s+(\d+)\b', text, re.IGNORECASE)
            if tail_match:
                try:
                    qty = int(tail_match.group(1))
                except ValueError:
                    qty = 1

        required[pid] = required.get(pid, 0) + max(1, qty)

    return required, invalid


# -------------------------------------------------------------
# Agent 1 Tools: Telemetry & Diagnostics
# -------------------------------------------------------------

@tool(expected_credentials=_WXD_CREDS)
def list_fleet_vehicles() -> Dict[str, Any]:
    """Retrieves the complete list of all vehicles in the fleet and their operational status from fleet_data table.

    Returns:
        dict: Total vehicle count and list of all fleet assets with current operational statuses.
    """
    try:
        _, rows = _read_table("fleet_data")
    except DataStoreError as e:
        return {"query_status": "Data Store Error", "message": str(e)}

    fleet = []
    for row in rows:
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


@tool(expected_credentials=_WXD_CREDS)
def get_vehicle_telemetry(vehicle_id: str) -> Dict[str, Any]:
    """Retrieves real-time sensor telemetry, threshold breaches, and active fault codes for any vehicle from fleet_data table.

    Args:
        vehicle_id (str): The vehicle asset identifier (e.g. 'V-12', 'V12' or '12').

    Returns:
        dict: Sensor readings (engine temp, oil pressure, hydraulic pressure), operational status, and active error code.
    """
    try:
        _, rows = _read_table("fleet_data")
    except DataStoreError as e:
        return {"query_status": "Data Store Error", "message": str(e)}

    all_ids = []
    for row in rows:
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

def _retrieve_repair_sop_impl(error_code: str) -> Dict[str, Any]:
    """Internal plain-dict implementation to avoid IBM ADK ToolResponse wrapper issues during internal tool calls."""
    clean_code = _normalize_fault_code(error_code)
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


@tool
def retrieve_repair_sop(error_code: str) -> Dict[str, Any]:
    """Retrieves standard operating procedures, required spare parts, and labor hours from external technical manuals in manuals/ directory.

    Args:
        error_code (str): The diagnostic fault code (e.g., 'E-201', 'H-401', 'T-305', 'E-105'). 'E201' is also accepted.

    Returns:
        dict: Standard operating procedure name, root cause, required spare parts list, and estimated labor time.
    """
    return _retrieve_repair_sop_impl(error_code)


# -------------------------------------------------------------
# Agent 3 Tools: Logistics, Readiness & Record Updates
# -------------------------------------------------------------

def _stock_status(quantity: int) -> str:
    """Stock label from quantity on hand: 0 = Out of Stock, 1-4 = Low Stock, 5 or more = In Stock."""
    if quantity <= 0:
        return "Out of Stock"
    if quantity < 5:
        return "Low Stock"
    return "In Stock"


@tool(expected_credentials=_WXD_CREDS)
def get_part_inventory_stock(part_id: str) -> Dict[str, Any]:
    """Queries parts_inventory table for the live on-hand quantity, unit cost, and shelf location of a spare part.

    Args:
        part_id (str): The part ID (e.g., 'CP-90', 'GK-14', 'TM-88', 'OF-01', 'ALL').

    Returns:
        dict: Live stock quantity on hand, stock status (Out of Stock / Low Stock / In Stock), unit cost and bin location.
    """
    try:
        _, rows = _read_table("parts_inventory")
    except DataStoreError as e:
        return {"query_status": "Data Store Error", "message": str(e)}

    items = []
    for r in rows:
        items.append({
            "part_id": r["part_id"].strip().upper(),
            "part_name": r["part_name"].strip(),
            "category": r["category"].strip(),
            "quantity_on_hand": int(r["quantity_on_hand"]),
            "stock_status": _stock_status(int(r["quantity_on_hand"])),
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

    return {
        "part_id": item["part_id"],
        "part_name": item["part_name"],
        "category": item["category"],
        "stock_status": item["stock_status"],
        "quantity_on_hand": item["quantity_on_hand"],
        "unit_cost_usd": item["unit_cost_usd"],
        "depot_storage_location": item["bin_location"]
    }


@tool(expected_credentials=_WXD_CREDS)
def adjust_part_inventory_stock(part_id: str, quantity_delta: int = -1, reason: str = "Manual Inventory Adjustment") -> Dict[str, Any]:
    """Adjusts (reduces or increases) the on-hand stock quantity of a spare part in parts_inventory table.
    Use this when requested to reduce, deduct, add, restock, or adjust the inventory of a part directly.

    Args:
        part_id (str): The part ID (e.g., 'CP-90', 'GK-14', 'TM-88', 'OF-01').
        quantity_delta (int): The change in quantity (e.g., -1 to reduce by 1, or 5 to add 5). Defaults to -1.
        reason (str): Reason for the stock adjustment.

    Returns:
        dict: Confirmation of updated part stock, previous stock, new stock quantity, and stock status.
    """
    try:
        inv_fields, inv_rows = _read_table("parts_inventory")
    except DataStoreError as e:
        return {"query_status": "Data Store Error", "message": str(e)}

    clean_id = part_id.strip().upper()
    part_match = re.search(r'\b([A-Za-z]{1,4}-\d{1,4})\b', clean_id)
    if part_match:
        clean_id = part_match.group(1).upper()
    else:
        m = re.match(r'^([A-Za-z]+)(\d+)$', clean_id)
        if m:
            clean_id = f"{m.group(1)}-{m.group(2)}"

    target_part = None
    prev_qty = 0
    new_qty = 0

    for r in inv_rows:
        pid_row = r["part_id"].strip().upper()
        if pid_row == clean_id or _normalize_id(pid_row) == _normalize_id(clean_id):
            target_part = r
            prev_qty = int(r["quantity_on_hand"])
            new_qty = max(0, prev_qty + quantity_delta)
            r["quantity_on_hand"] = str(new_qty)
            break

    if not target_part:
        return {"query_status": "Not Found", "message": f"Part '{part_id}' not found in inventory catalog."}

    _write_table("parts_inventory", inv_fields, inv_rows)

    return {
        "confirmation": "Success",
        "part_id": target_part["part_id"],
        "part_name": target_part["part_name"],
        "previous_quantity": prev_qty,
        "quantity_delta": quantity_delta,
        "new_quantity_on_hand": new_qty,
        "stock_status": _stock_status(new_qty),
        "reason": reason,
        "summary": f"Successfully updated stock for {target_part['part_id']} ({target_part['part_name']}): changed from {prev_qty} to {new_qty} units (status: {_stock_status(new_qty)})."
    }


@tool(expected_credentials=_WXD_CREDS)
def assess_parts_and_readiness(vehicle_id: str, required_part_ids: Optional[Any] = None, labor_hours: float = 2.0) -> Dict[str, Any]:
    """Checks stock availability in parts_inventory table, cross-references fleet_data table live status, and calculates military fleet readiness rating.

    Args:
        vehicle_id (str): The vehicle asset ID.
        required_part_ids (List[str]): Parts needed, each as 'PART_ID:QUANTITY' (e.g. ['CP-90:1', 'GK-14:2']). Optional; auto-retrieved from technical manual if omitted.
        labor_hours (float): Estimated repair labor hours.

    Returns:
        dict: Parts stock availability, total estimated cost, current operational state, and fleet readiness rating.
    """
    try:
        (_, inv_raw), (_, fleet_raw) = _read_tables("parts_inventory", "fleet_data")
    except DataStoreError as e:
        return {"query_status": "Data Store Error", "message": str(e)}

    # 1. Check live vehicle status in fleet_data
    current_fleet_status = "Unknown"
    active_error_code = "NONE"
    for row in fleet_raw:
        if _match_vehicle_id(row["vehicle_id"], vehicle_id):
            current_fleet_status = row["operational_status"].strip()
            active_error_code = row["active_error_code"].strip()
            break

    # If required_part_ids was not provided or empty, auto-lookup from SOP
    if not required_part_ids and active_error_code != "NONE":
        sop_data = _retrieve_repair_sop_impl(active_error_code)
        if "required_parts_list" in sop_data and sop_data["required_parts_list"]:
            required_part_ids = [f"{p['part_id']}:{p['quantity_required']}" for p in sop_data["required_parts_list"]]
            if labor_hours == 2.0 and "estimated_labor_hours" in sop_data:
                labor_hours = float(sop_data["estimated_labor_hours"])

    # 2. Check parts stock
    inventory = []
    for r in inv_raw:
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

    required_qty, invalid_specs = _parse_part_requirements(required_part_ids or [])

    for spec in invalid_specs:
        all_available = False
        parts_status.append({
            "part_id": spec,
            "part_name": "Unrecognized Part Entry",
            "stock_availability": "Invalid Part Entry",
            "quantity_required": 0,
            "quantity_on_hand": 0,
            "storage_location": "N/A"
        })

    for pid_clean, needed_qty in required_qty.items():
        if pid_clean in inv_map:
            item = inv_map[pid_clean]
            in_stock = item["quantity_on_hand"] >= needed_qty
            if not in_stock:
                all_available = False
            total_cost += item["unit_cost_usd"] * needed_qty
            parts_status.append({
                "part_id": pid_clean,
                "part_name": item["part_name"],
                "stock_availability": "Enough for this repair" if in_stock else "Not enough for this repair",
                "stock_status": _stock_status(item["quantity_on_hand"]),
                "quantity_required": needed_qty,
                "quantity_on_hand": item["quantity_on_hand"],
                "storage_location": item["bin_location"]
            })
        else:
            all_available = False
            parts_status.append({
                "part_id": pid_clean,
                "part_name": "External Part",
                "stock_availability": "Not Stocked / External Order Required",
                "quantity_required": needed_qty,
                "quantity_on_hand": 0,
                "storage_location": "External Order Required"
            })

    # 3. Determine Readiness with live status awareness
    if current_fleet_status == "Operational" and active_error_code == "NONE":
        readiness_status = "Fully Mission Capable (Operational)"
        rating = "GREEN (FMC)"
    elif not all_available and len(required_qty) > 0:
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


def _next_work_order_id(rows: List[Dict[str, str]]) -> str:
    """Returns the next sequential work order ID (WO-099 -> WO-100) from the maintenance_orders rows."""
    highest = 0
    for row in rows:
        m = re.match(r"^WO-(\d+)$", (row.get("work_order_id") or "").strip(), re.IGNORECASE)
        if m:
            highest = max(highest, int(m.group(1)))
    return f"WO-{highest + 1:03d}"


def _blocked(vehicle_id: str, reason: str) -> Dict[str, Any]:
    return {
        "confirmation": "Blocked",
        "query_status": "Blocked",
        "vehicle_id": vehicle_id,
        "message": f"Work order NOT executed. {reason} No records were changed.",
        "operational_status": "Unchanged"
    }


@tool(expected_credentials=_WXD_CREDS)
def execute_approved_work_order(
    vehicle_id: str,
    error_code: str = "",
    action_description: str = "",
    part_ids: Optional[Any] = None,
    labor_hours: float = 2.0,
    approver_name: str = "Commanding_Officer"
) -> Dict[str, Any]:
    """Performs the approved repair in one step: deducts parts stock, logs the work order as Completed, and restores the vehicle to Operational with its fault code cleared.
    Refuses (and changes nothing) if the vehicle is unknown or any part is short in stock.

    Args:
        vehicle_id (str): The vehicle asset ID (e.g. 'V-12').
        error_code (str): The fault code being treated (e.g. 'E-201'). Optional; auto-detected if omitted.
        action_description (str): SOP or maintenance task description. Optional.
        part_ids (List[str]): Parts to deduct from inventory, each as 'PART_ID:QUANTITY' (e.g. ['CP-90:1', 'GK-14:1']). Optional; auto-retrieved from technical manual if omitted.
        labor_hours (float): Labor hours for the repair. Optional.
        approver_name (str): The name/role of the human manager who approved the action. Optional.

    Returns:
        dict: Confirmation of the work order ID, parts used, and the vehicle's new Operational status, or a Blocked result with the reason.
    """
    # 1. Look up vehicle in fleet records (all three tables are read at the same time)
    try:
        (fleet_fields, fleet_rows), (inv_fields, inv_rows), (order_fields, order_rows) = _read_tables(
            "fleet_data", "parts_inventory", "maintenance_orders"
        )
    except DataStoreError as e:
        return {"query_status": "Data Store Error", "message": str(e)}
    target = next((r for r in fleet_rows if _match_vehicle_id(r["vehicle_id"], vehicle_id)), None)
    if target is None:
        return _blocked(vehicle_id, f"Vehicle '{vehicle_id}' not found in fleet records.")
    vehicle_id = target["vehicle_id"].strip()

    # 2. Auto-detect error_code and SOP parts if omitted
    current_fault = target["active_error_code"].strip().upper()

    if not error_code or error_code.strip().upper() in ["", "NONE", "AUTO"]:
        error_code = current_fault

    required_qty, invalid_specs = _parse_part_requirements(part_ids or [])

    # If vehicle has no active fault and no parts were specified, it is already operational
    if (error_code == "NONE" or current_fault == "NONE") and not required_qty and not part_ids:
        return {
            "confirmation": "No Action Needed",
            "query_status": "Operational",
            "vehicle_id": vehicle_id,
            "operational_status": "Operational",
            "active_fault_code": "NONE",
            "parts_used": [],
            "remaining_inventory": [],
            "remaining_stock_summary": "N/A - Vehicle is already operational with no active faults",
            "status_summary": f"Vehicle {vehicle_id} is already Fully Mission Capable (Operational) with no active fault codes. No repair work order was needed or dispatched."
        }

    # If part_ids were not provided or couldn't be parsed, auto-fetch from technical manual SOP
    if not required_qty and error_code != "NONE":
        sop_data = _retrieve_repair_sop_impl(error_code)
        if "required_parts_list" in sop_data and sop_data["required_parts_list"]:
            for p in sop_data["required_parts_list"]:
                required_qty[p["part_id"].upper()] = p["quantity_required"]
            if not action_description:
                action_description = sop_data.get("procedure_title", f"Repair Procedure for {error_code}")
            if not labor_hours or labor_hours <= 0:
                labor_hours = float(sop_data.get("estimated_labor_hours", 2.0))

    if not action_description:
        action_description = f"Corrective Maintenance for Fault {error_code}"

    if not required_qty:
        return _blocked(vehicle_id, f"No repair parts found or specified for fault code '{error_code}'.")

    # 3. Check stock availability
    on_hand = {r["part_id"].strip().upper(): int(r["quantity_on_hand"]) for r in inv_rows}
    shortages = []
    for pid, qty in required_qty.items():
        if pid not in on_hand:
            shortages.append(f"{pid} (not stocked in depot)")
        elif on_hand[pid] < qty:
            shortages.append(f"{pid} (need {qty}, on hand {on_hand[pid]})")
    if shortages:
        return _blocked(vehicle_id, f"Insufficient stock: {'; '.join(shortages)}. Emergency procurement is required.")

    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    wo_id = _next_work_order_id(order_rows)

    # 4. Deduct Inventory and compute remaining stock
    remaining_inventory = []
    for row in inv_rows:
        pid_row = row["part_id"].strip().upper()
        if pid_row in required_qty:
            new_qty = int(row["quantity_on_hand"]) - required_qty[pid_row]
            row["quantity_on_hand"] = str(new_qty)
            status_lbl = _stock_status(new_qty)
            remaining_inventory.append(f"{pid_row} ({row['part_name']}): {new_qty} remaining ({status_lbl})")

    # 5. Maintenance Work Order to append
    new_order = {
        "work_order_id": wo_id,
        "vehicle_id": vehicle_id,
        "error_code": error_code,
        "action_description": action_description,
        "parts_used": ";".join(f"{pid}:{q}" for pid, q in required_qty.items()),
        "estimated_hours": str(labor_hours),
        "status": "Completed",
        "approved_by": approver_name or "Commanding_Officer",
        "created_at": timestamp
    }

    # 6. Restore vehicle and reset sensors
    target["operational_status"] = "Operational"
    target["active_error_code"] = "NONE"
    target["engine_temp_c"] = "86.0"
    target["oil_pressure_psi"] = "45.0"
    target["hydraulic_pressure_psi"] = "2800.0"
    target["last_service_date"] = timestamp[:10]
    target["notes"] = f"{wo_id} repair completed: {action_description[:30]}"

    # 7. Save inventory, work order and vehicle at the same time (one batched statement per table)
    try:
        _parallel(
            lambda: _write_table("parts_inventory", inv_fields, inv_rows),
            lambda: _append_row("maintenance_orders", order_fields, new_order),
            lambda: _write_table("fleet_data", fleet_fields, fleet_rows),
        )
    except DataStoreError as e:
        return {"query_status": "Data Store Error", "message": f"Work order {wo_id} may be only partly saved: {e}"}

    remaining_summary_str = "; ".join(remaining_inventory)

    return {
        "confirmation": "Success",
        "work_order_id": wo_id,
        "vehicle_id": vehicle_id,
        "status_summary": f"Work Order {wo_id} completed. Parts deducted and vehicle {vehicle_id} restored to Operational (fault {error_code} cleared). Remaining stock of items used: {remaining_summary_str}.",
        "parts_used": [f"{pid} (x{q})" for pid, q in required_qty.items()],
        "remaining_inventory": remaining_inventory,
        "remaining_stock_summary": remaining_summary_str,
        "operational_status": "Operational",
        "authorized_by": approver_name or "Commanding_Officer",
        "timestamp": timestamp
    }
