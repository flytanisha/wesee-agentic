"""
One-off loader: creates <catalog>.<schema>.fleet_data in watsonx.data and loads data/seed/fleet_data.csv.
Reads WXD_HOST, WXD_PORT, WXD_USERNAME, WXD_API_KEY, WXD_CATALOG, WXD_SCHEMA from the environment.

    WXD_HOST=... WXD_USERNAME=ibmlhapikey_you@ibm.com WXD_API_KEY=... python load_seed_to_wxd.py
"""

import csv
import os
import re

import prestodb

HERE = os.path.dirname(os.path.abspath(__file__))
SEED = os.path.join(HERE, "..", "data", "seed", "fleet_data.csv")

catalog = os.getenv("WXD_CATALOG", "iceberg_data")
schema = os.getenv("WXD_SCHEMA", "fleet")
for ident in (catalog, schema):
    assert re.fullmatch(r"[A-Za-z0-9_]+", ident), f"bad identifier {ident!r}"

conn = prestodb.dbapi.connect(
    host=os.environ["WXD_HOST"],
    port=int(os.getenv("WXD_PORT", "443")),
    user=os.environ["WXD_USERNAME"],
    catalog=catalog,
    schema=schema,
    http_scheme="https",
    auth=prestodb.auth.BasicAuthentication(os.environ["WXD_USERNAME"], os.environ["WXD_API_KEY"]),
)
cur = conn.cursor()


def run(sql, params=None):
    cur.execute(sql, params)
    return cur.fetchall()


run(f"CREATE SCHEMA IF NOT EXISTS {catalog}.{schema}")
run(f"DROP TABLE IF EXISTS {catalog}.{schema}.fleet_data")
run(
    f"CREATE TABLE {catalog}.{schema}.fleet_data ("
    "vehicle_id VARCHAR, vehicle_type VARCHAR, operational_status VARCHAR, mileage_km INTEGER, "
    "engine_temp_c DOUBLE, oil_pressure_psi DOUBLE, hydraulic_pressure_psi DOUBLE, "
    "last_service_date VARCHAR, active_error_code VARCHAR, notes VARCHAR)"
)

with open(SEED, newline="", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        run(
            f"INSERT INTO {catalog}.{schema}.fleet_data VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [r["vehicle_id"], r["vehicle_type"], r["operational_status"], int(r["mileage_km"]),
             float(r["engine_temp_c"]), float(r["oil_pressure_psi"]), float(r["hydraulic_pressure_psi"]),
             r["last_service_date"], r["active_error_code"], r["notes"]],
        )

print(run(f"SELECT count(*) FROM {catalog}.{schema}.fleet_data"), "rows loaded")
