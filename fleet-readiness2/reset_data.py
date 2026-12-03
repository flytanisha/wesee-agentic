"""
Restore data/*.csv to the pristine demo state from data/seed/.
Run before each demo: approved work orders mutate fleet, inventory and orders CSVs.
"""

import os
import shutil

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SEED_DIR = os.path.join(BASE_DIR, "data", "seed")
DATA_DIR = os.path.join(BASE_DIR, "data")

SEED_FILES = ["fleet_data.csv", "parts_inventory.csv", "maintenance_orders.csv"]


def reset_data() -> None:
    for name in SEED_FILES:
        shutil.copyfile(os.path.join(SEED_DIR, name), os.path.join(DATA_DIR, name))
        print(f"Restored data/{name}")


if __name__ == "__main__":
    reset_data()
