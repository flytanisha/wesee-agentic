"""Deterministic readiness assessment. This tool, not the LLM, decides the status and detects conflicts.

Input is only an asset ID. The tool reads the manual, the maintenance records and the parts
inventory shipped next to it (copies written by scripts/generate_data.py) and applies the rules
that are also written in manual section MAN-<asset>-6.1:

  - flight hours = the METER_READING record
  - a task is OVERDUE when hours since its last closed MAINT_COMPLETED record exceed its interval
  - a task is DUE SOON when 20 FH or fewer remain
  - an OPEN record on a task, at flight hours >= its last completion, is a CONFLICT
  - conflict -> NOT_DETERMINED and escalate
  - else any overdue -> NOT_READY
  - else an overdue/due-soon task whose part is short -> CONDITIONAL
  - else READY
"""
import csv
import json
import os
import re
from typing import List

from pydantic import BaseModel, Field

from ibm_watsonx_orchestrate.agent_builder.tools import tool, ToolPermission

DUE_SOON_FH = 20
HERE = os.path.dirname(os.path.abspath(__file__))


class TaskAssessment(BaseModel):
    task_id: str = Field(description="Manual section ID of the task, for example MAN-A2-4.2")
    title: str = Field(description="Task title from the manual")
    interval_fh: int = Field(description="Interval in flight hours from the manual")
    last_completed_record: str = Field(description="REC ID of the last closed completion, or NONE")
    last_completed_fh: int = Field(description="Flight hours at last completion, -1 if none")
    remaining_fh: int = Field(description="Flight hours left before the task is due. Negative when overdue")
    state: str = Field(description="OK, DUE_SOON, OVERDUE or CONFLICT")
    source_ids: List[str] = Field(description="Source IDs supporting this line")


class Shortage(BaseModel):
    part_id: str = Field(description="Part ID, also the source ID for the stock figure")
    required: int = Field(description="Quantity the task needs")
    on_hand: int = Field(description="Quantity in stock")
    for_task: str = Field(description="Manual section ID of the task that needs the part")


class ReadinessResult(BaseModel):
    asset_id: str = Field(description="Asset ID that was assessed")
    status: str = Field(description="READY, CONDITIONAL, NOT_READY or NOT_DETERMINED")
    escalate: bool = Field(description="True when evidence conflicts and a human must review")
    current_flight_hours: int = Field(description="Airframe flight hours")
    flight_hours_source: str = Field(description="REC ID of the meter reading")
    overdue_items: List[str] = Field(description="Manual section IDs of overdue tasks")
    due_soon_items: List[str] = Field(description="Manual section IDs of due-soon tasks")
    shortages: List[Shortage] = Field(description="Parts short for overdue or due-soon tasks")
    conflicting_sources: List[str] = Field(description="REC IDs and MAN ID that contradict, empty if none")
    conflict_description: str = Field(description="Plain description of the conflict, empty if none")
    tasks: List[TaskAssessment] = Field(description="One line per manual task")
    rules_source: str = Field(description="Manual section that defines the readiness rules")
    inventory_as_of: str = Field(description="Date of the parts inventory snapshot")


def _load_manual(asset_id):
    path = os.path.join(HERE, "manuals", f"MAN-{asset_id}.txt")
    if not os.path.exists(path):
        raise ValueError(f"No manual found for asset {asset_id}")
    tasks, current = {}, None
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = re.match(rf"^(MAN-{asset_id}-(\d+\.\d+)) (.+)$", line.strip())
            if m:
                current = m.group(2)
                tasks[current] = dict(id=m.group(1), title=m.group(3), interval=None, part=None, qty=None)
                continue
            if current is None:
                continue
            m = re.search(r"Interval: every (\d+) FH", line)
            if m:
                tasks[current]["interval"] = int(m.group(1))
            m = re.search(r"Parts required: (PART-[A-Z]+-\d+) .*quantity (\d+)", line)
            if m:
                tasks[current]["part"], tasks[current]["qty"] = m.group(1), int(m.group(2))
    return {k: v for k, v in tasks.items() if v["interval"] is not None}


def _load_records(asset_id):
    with open(os.path.join(HERE, "records", "maintenance_records.csv"), encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f) if r["asset_id"] == asset_id]


@tool(permission=ToolPermission.READ_ONLY)
def assess_readiness(asset_id: str) -> ReadinessResult:
    """Decides the readiness status of one asset by applying the readiness rules to the manual,
    the maintenance records and the spare-parts inventory. Detects conflicting maintenance evidence.

    Args:
        asset_id (str): The asset ID, one of A1, A2, A3, A4, A5.

    Returns:
        ReadinessResult: Status, overdue and due-soon tasks, parts shortages, escalation flag and the
        conflicting source IDs, with a source ID for every line.
    """
    asset_id = asset_id.strip().upper()
    manual = _load_manual(asset_id)
    records = _load_records(asset_id)
    with open(os.path.join(HERE, "parts", "parts_inventory.json"), encoding="utf-8") as f:
        inventory = json.load(f)
    stock = {p["part_id"]: p["on_hand"] for p in inventory["parts"]}

    meter = max((r for r in records if r["record_type"] == "METER_READING"), key=lambda r: r["date"])
    hours = int(meter["flight_hours"])

    tasks, overdue, due_soon, conflicts = [], [], [], []
    for sec, t in manual.items():
        ref = t["id"]
        closed = [r for r in records if r["task_ref"] == ref and r["record_type"] == "MAINT_COMPLETED"
                  and r["status"] == "CLOSED"]
        last = max(closed, key=lambda r: int(r["flight_hours"])) if closed else None
        last_fh = int(last["flight_hours"]) if last else -1
        opens = [r for r in records if r["task_ref"] == ref and r["status"] == "OPEN"
                 and int(r["flight_hours"]) >= last_fh]
        remaining = t["interval"] - (hours - last_fh) if last else -t["interval"]
        if opens and last:
            state = "CONFLICT"
            conflicts.append((last, opens[0], ref))
        elif remaining < 0:
            state = "OVERDUE"
            overdue.append(sec)
        elif remaining <= DUE_SOON_FH:
            state = "DUE_SOON"
            due_soon.append(sec)
        else:
            state = "OK"
        src = [ref] + ([last["record_id"]] if last else []) + [o["record_id"] for o in opens]
        tasks.append(TaskAssessment(task_id=ref, title=t["title"], interval_fh=t["interval"],
                                    last_completed_record=last["record_id"] if last else "NONE",
                                    last_completed_fh=last_fh, remaining_fh=remaining, state=state,
                                    source_ids=src))

    shortages = []
    if not conflicts:
        for sec in overdue + due_soon:
            t = manual[sec]
            on_hand = stock.get(t["part"], 0)
            if on_hand < t["qty"]:
                shortages.append(Shortage(part_id=t["part"], required=t["qty"], on_hand=on_hand, for_task=t["id"]))

    if conflicts:
        status = "NOT_DETERMINED"
    elif overdue:
        status = "NOT_READY"
    elif shortages:
        status = "CONDITIONAL"
    else:
        status = "READY"

    conflicting, description = [], ""
    if conflicts:
        done, opened, ref = conflicts[0]
        conflicting = [done["record_id"], opened["record_id"], ref]
        description = (f"{done['record_id']} says: {done['description']} "
                       f"{opened['record_id']} says: {opened['description']}")

    return ReadinessResult(
        asset_id=asset_id, status=status, escalate=bool(conflicts), current_flight_hours=hours,
        flight_hours_source=meter["record_id"],
        overdue_items=[manual[s]["id"] for s in overdue], due_soon_items=[manual[s]["id"] for s in due_soon],
        shortages=shortages, conflicting_sources=conflicting, conflict_description=description,
        tasks=tasks, rules_source=f"MAN-{asset_id}-6.1", inventory_as_of=inventory["as_of"])
