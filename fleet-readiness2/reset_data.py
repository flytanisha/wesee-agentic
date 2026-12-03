"""
Restore the fleet data to the pristine demo state from data/seed/.
Run before each demo: approved work orders mutate the fleet, inventory and orders tables.

Resets the watsonx.data tables (fleet_catalog.fleet.*) and, for the local CSV copies, data/*.csv.
"""

import csv
import os
import shutil

import wxo_tools

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SEED_DIR = os.path.join(BASE_DIR, "data", "seed")
DATA_DIR = os.path.join(BASE_DIR, "data")

SEED_FILES = ["fleet_data.csv", "parts_inventory.csv", "maintenance_orders.csv"]


def reset_data() -> None:
    for name in SEED_FILES:
        shutil.copyfile(os.path.join(SEED_DIR, name), os.path.join(DATA_DIR, name))
        print(f"Restored data/{name}")

    conn, cfg = wxo_tools._connect()
    with conn:
        cur = conn.cursor()
        for name in SEED_FILES:
            table = name[:-4]
            types = wxo_tools._column_types(cur, cfg, table)
            with open(os.path.join(SEED_DIR, name), newline="", encoding="utf-8") as f:
                seed_rows = list(csv.DictReader(f))
            cols = list(types.keys())
            values = ", ".join(
                "(" + ", ".join(wxo_tools._lit(r.get(c, ""), types[c]) for c in cols) + ")" for r in seed_rows
            )
            wxo_tools._exec(cur, f"DELETE FROM {wxo_tools._fqn(cfg, table)}")
            wxo_tools._exec(cur, f"INSERT INTO {wxo_tools._fqn(cfg, table)} ({', '.join(cols)}) VALUES {values}")
            print(f"Restored watsonx.data table {table} ({len(seed_rows)} rows)", flush=True)


if __name__ == "__main__":
    reset_data()
