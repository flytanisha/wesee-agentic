"""Generate synthetic fleet-readiness data for assets A1-A5.

Run from the fleet-readiness folder:  python scripts/generate_data.py

Writes into data/:
  manuals/MAN-<asset>.txt          one manual per asset, every section has a citable ID
  records/maintenance_records.csv  maintenance records for all assets
  parts/parts_inventory.json       spare-parts stock
  ground_truth.json                expected result per asset (computed, then checked against EXPECTED)

All IDs are plain ASCII so they survive chunking, CSV and JSON unchanged:
  manual section  MAN-A1-4.2      record  REC-A1-003      part  PART-HYD-0042
"""
import csv
import json
import shutil
from datetime import date, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
AS_OF = date(2025, 6, 30)
DUE_SOON_FH = 20  # a task is DUE SOON when this many flight hours or fewer remain
DAYS_PER_FH = 0.8  # only used to give records plausible dates

# section -> (title, interval in flight hours, part id, quantity needed)
TASKS = {
    "4.1": ("Engine oil filter replacement", 100, "PART-ENG-0101", 1),
    "4.2": ("Hydraulic pump inspection", 200, "PART-HYD-0042", 1),
    "4.3": ("Main rotor gearbox oil change", 300, "PART-MRG-0210", 2),
    "4.4": ("Fuel filter replacement", 150, "PART-FUE-0330", 1),
    "5.1": ("Tail rotor gearbox inspection", 100, "PART-TRG-0415", 1),
}

# part id -> (description, on hand)
PARTS = {
    "PART-ENG-0101": ("Engine oil filter element", 0),
    "PART-HYD-0042": ("Hydraulic pump seal kit", 4),
    "PART-MRG-0210": ("Main rotor gearbox oil, 5 L can", 1),
    "PART-FUE-0330": ("Fuel filter element", 6),
    "PART-TRG-0415": ("Tail rotor gearbox gasket kit", 3),
}

# Per asset: tail number, current flight hours, flight hours at last completion of each task,
# and extra records (defects, and for A5 the two conflicting records).
ASSETS = {
    "A1": dict(tail="HX-101", hours=1480,
               last={"4.1": 1420, "4.2": 1350, "4.3": 1250, "4.4": 1380, "5.1": 1430},
               extra=[dict(type="DEFECT", task="", hours=1300, status="CLOSED", tech="M. Okoye",
                           desc="Cabin reading light inoperative (severity MINOR). Replaced, closed.")]),
    "A2": dict(tail="HX-102", hours=2310,
               last={"4.1": 2250, "4.2": 2050, "4.3": 2100, "4.4": 2200, "5.1": 2260},
               extra=[dict(type="DEFECT", task="", hours=2290, status="OPEN", tech="M. Okoye",
                           desc="Cargo door latch stiff (severity MINOR). Not affecting airworthiness.")]),
    "A3": dict(tail="HX-103", hours=1875,
               last={"4.1": 1800, "4.2": 1750, "4.3": 1500, "4.4": 1760, "5.1": 1810},
               extra=[dict(type="DEFECT", task="", hours=1860, status="OPEN", tech="S. Patel",
                           desc="Pitot cover torn (severity MINOR). Replacement requested.")]),
    "A4": dict(tail="HX-104", hours=960,
               last={"4.1": 870, "4.2": 800, "4.3": 700, "4.4": 850, "5.1": 890},
               extra=[]),
    # A5: task 5.1 has an earlier completion at 1100 FH, then two records one day apart that disagree.
    "A5": dict(tail="HX-105", hours=1285,
               last={"4.1": 1230, "4.2": 1150, "4.3": 1100, "4.4": 1200, "5.1": 1100},
               extra=[
                   dict(type="MAINT_COMPLETED", task="5.1", hours=1240, status="CLOSED", tech="T. Alvarez",
                        key="claim", date_offset=0,
                        desc="Tail rotor gearbox inspection completed per MAN-A5-5.1. Result: SERVICEABLE. Signed off."),
                   dict(type="MAINT_EVENT", task="5.1", hours=1242, status="OPEN", tech="R. Chen",
                        key="hold", date_offset=1,
                        desc="Tail rotor gearbox inspection NOT completed. Metal particles found on chip detector; "
                             "inspection incomplete, asset held. No reference to any earlier sign-off."),
               ]),
}

# Expected result per asset: status, overdue sections, due-soon sections, shortage parts, escalate.
# The computed result below must match this, otherwise the script stops.
EXPECTED = {
    "A1": ("READY", [], [], [], False),
    "A2": ("NOT_READY", ["4.2"], [], [], False),
    "A3": ("NOT_READY", ["4.3"], [], ["PART-MRG-0210"], False),
    "A4": ("CONDITIONAL", [], ["4.1"], ["PART-ENG-0101"], False),
    "A5": ("NOT_DETERMINED", [], [], [], True),
}


def rec_date(asset, hours):
    return AS_OF - timedelta(days=round((asset["hours"] - hours) * DAYS_PER_FH))


def build_records(asset_id, asset):
    rows = []
    for sec, (title, _interval, _part, _qty) in TASKS.items():
        h = asset["last"][sec]
        rows.append(dict(type="MAINT_COMPLETED", task=sec, hours=h, status="CLOSED", tech="Line crew",
                         desc=f"{title} completed per MAN-{asset_id}-{sec}. Result: serviceable.",
                         date=rec_date(asset, h)))
    for e in asset["extra"]:
        d = rec_date(asset, e["hours"])
        if e.get("key") == "hold":  # one day after the claim
            d = rec_date(asset, 1240) + timedelta(days=e["date_offset"])
        rows.append(dict(type=e["type"], task=e["task"], hours=e["hours"], status=e["status"],
                         tech=e["tech"], desc=e["desc"], date=d, key=e.get("key")))
    rows.append(dict(type="METER_READING", task="", hours=asset["hours"], status="CLOSED", tech="Line crew",
                     desc=f"Total airframe hours for {asset_id} ({asset['tail']}) as of {AS_OF}: {asset['hours']} FH.",
                     date=AS_OF))
    rows.sort(key=lambda r: (r["date"], r["hours"]))
    keys = {}
    for i, r in enumerate(rows, 1):
        r["record_id"] = f"REC-{asset_id}-{i:03d}"
        r["asset_id"] = asset_id
        r["task_ref"] = f"MAN-{asset_id}-{r['task']}" if r["task"] else ""
        if r.get("key"):
            keys[r["key"]] = r["record_id"]
    return rows, keys


def evaluate(asset_id, asset, rows, keys):
    """Readiness rules. These are the rules the assess_readiness tool must implement later."""
    overdue, due_soon, conflicts = [], [], []
    for sec, (_t, interval, part, qty) in TASKS.items():
        task_rows = [r for r in rows if r["task"] == sec]
        closed = [r for r in task_rows if r["type"] == "MAINT_COMPLETED" and r["status"] == "CLOSED"]
        last = max(r["hours"] for r in closed)
        opens = [r for r in task_rows if r["status"] == "OPEN" and r["hours"] >= last]
        if opens:
            latest_closed = max(closed, key=lambda r: r["hours"])
            conflicts.append([latest_closed["record_id"], opens[0]["record_id"], f"MAN-{asset_id}-{sec}"])
            continue
        remaining = interval - (asset["hours"] - last)
        if remaining < 0:
            overdue.append(sec)
        elif remaining <= DUE_SOON_FH:
            due_soon.append(sec)
    shortages = []
    if not conflicts:
        for sec in overdue + due_soon:
            _t, _i, part, qty = TASKS[sec]
            on_hand = PARTS[part][1]
            if on_hand < qty:
                shortages.append(dict(part_id=part, required=qty, on_hand=on_hand, for_task=f"MAN-{asset_id}-{sec}"))
    if conflicts:
        status = "NOT_DETERMINED"
    elif overdue:
        status = "NOT_READY"
    elif shortages:
        status = "CONDITIONAL"
    else:
        status = "READY"
    return dict(expected_status=status,
                overdue_items=[f"MAN-{asset_id}-{s}" for s in overdue],
                due_soon_items=[f"MAN-{asset_id}-{s}" for s in due_soon],
                shortages=shortages,
                escalate=bool(conflicts),
                conflicting_sources=conflicts[0] if conflicts else [])


def write_manual(asset_id, asset):
    lines = [f"MAINTENANCE MANUAL - HX-12 UTILITY HELICOPTER - ASSET {asset_id} ({asset['tail']})",
             "Synthetic document for demonstration only.", "",
             f"MAN-{asset_id}-1.1 Scope",
             f"This manual applies to asset {asset_id}, tail number {asset['tail']}. Intervals are in flight hours (FH) "
             "counted from the last completed instance of the task.", ""]
    for sec, (title, interval, part, qty) in TASKS.items():
        lines += [f"MAN-{asset_id}-{sec} {title}",
                  f"Applies to asset {asset_id}. Interval: every {interval} FH.",
                  f"Parts required: {part} ({PARTS[part][0]}), quantity {qty}.", ""]
    lines += [f"MAN-{asset_id}-6.1 Readiness criteria",
              f"Applies to asset {asset_id}. A task is OVERDUE when the flight hours since its last completion exceed "
              f"its interval. A task is DUE SOON when {DUE_SOON_FH} FH or fewer remain. The asset is NOT READY if any "
              "task is overdue. It is CONDITIONAL if no task is overdue but a due-soon task lacks the required "
              "parts in stock. Otherwise it is READY. If maintenance records contradict each other about a task, "
              "readiness cannot be determined and the case must go to human review.", ""]
    (DATA / "manuals").mkdir(parents=True, exist_ok=True)
    (DATA / "manuals" / f"MAN-{asset_id}.txt").write_text("\n".join(lines), encoding="utf-8")


def main():
    all_rows, truth = [], {}
    for asset_id, asset in ASSETS.items():
        write_manual(asset_id, asset)
        rows, keys = build_records(asset_id, asset)
        result = evaluate(asset_id, asset, rows, keys)
        status, overdue, due_soon, short_parts, escalate = EXPECTED[asset_id]
        assert result["expected_status"] == status, (asset_id, result)
        assert result["overdue_items"] == [f"MAN-{asset_id}-{s}" for s in overdue], (asset_id, result)
        assert result["due_soon_items"] == [f"MAN-{asset_id}-{s}" for s in due_soon], (asset_id, result)
        assert [s["part_id"] for s in result["shortages"]] == short_parts, (asset_id, result)
        assert result["escalate"] == escalate, (asset_id, result)
        result["valid_source_ids"] = (
            [f"MAN-{asset_id}-1.1", f"MAN-{asset_id}-6.1"] + [f"MAN-{asset_id}-{s}" for s in TASKS]
            + [r["record_id"] for r in rows] + list(PARTS))
        truth[asset_id] = result
        all_rows += rows

    (DATA / "records").mkdir(parents=True, exist_ok=True)
    with open(DATA / "records" / "maintenance_records.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["record_id", "asset_id", "date", "record_type", "task_ref", "flight_hours", "status",
                    "technician", "description"])
        for r in all_rows:
            w.writerow([r["record_id"], r["asset_id"], r["date"].isoformat(), r["type"], r["task_ref"],
                        r["hours"], r["status"], r["tech"], r["desc"]])

    (DATA / "parts").mkdir(parents=True, exist_ok=True)
    inventory_json = json.dumps(
        {"as_of": AS_OF.isoformat(),
         "parts": [dict(part_id=p, description=d, on_hand=n) for p, (d, n) in PARTS.items()]}, indent=2)
    (DATA / "parts" / "parts_inventory.json").write_text(inventory_json, encoding="utf-8")
    # Tools are uploaded as packages and read these copies next to their code.
    tools = DATA.parent / "tools"
    (tools / "check_spare_parts").mkdir(parents=True, exist_ok=True)
    (tools / "check_spare_parts" / "parts_inventory.json").write_text(inventory_json, encoding="utf-8")
    ar = tools / "assess_readiness"
    for sub in ("manuals", "records", "parts"):
        (ar / sub).mkdir(parents=True, exist_ok=True)
    (ar / "parts" / "parts_inventory.json").write_text(inventory_json, encoding="utf-8")
    shutil.copy(DATA / "records" / "maintenance_records.csv", ar / "records" / "maintenance_records.csv")
    for m in (DATA / "manuals").glob("MAN-*.txt"):
        shutil.copy(m, ar / "manuals" / m.name)

    (DATA / "ground_truth.json").write_text(json.dumps(
        {"as_of": AS_OF.isoformat(), "assets": truth}, indent=2), encoding="utf-8")
    print("Generated data for", ", ".join(ASSETS), "- ground truth matches the readiness rules.")


if __name__ == "__main__":
    main()
