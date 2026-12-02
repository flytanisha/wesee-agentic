#!/usr/bin/env python3
"""
Synthetic aircraft fleet-readiness dataset for WESEE KA3 (3.1 - 3.6).
All data is fictional. Deterministic (seed 42).

Usage:  python generate_dataset.py [--out .]
"""
import argparse, json, os, random
import numpy as np
import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("--out", default=os.path.dirname(os.path.abspath(__file__)))
args = ap.parse_args()
OUT = args.out
SEED = 42
rng = np.random.RandomState(SEED)
random.seed(SEED)

def mk(*p):
    d = os.path.join(OUT, *p)
    os.makedirs(d, exist_ok=True)
    return d

for d in ["structured", "streaming", "documents/manuals", "documents/bulletins", "documents/sops",
          "documents/tech_notes", "documents/restricted", "evaluation", "sealed_dataset", "governance", "mock_api"]:
    mk(d)

# ------------------------------------------------------------------ reference data
SITES = {"Northgate": "North", "Eastfield": "East", "Southport": "South",
         "Westmere": "West", "Highridge": "North", "Lakeview": "East"}
SITE_LIST = list(SITES)
MODELS = {
    "WX-200": dict(type="Transport", n=130, base=dict(egt=640, vib=2.1, oilp=62, oilt=94, hyd=3000, fuel=1100)),
    "WH-60": dict(type="Rotorcraft", n=100, base=dict(egt=700, vib=3.0, oilp=58, oilt=98, hyd=2800, fuel=420)),
    "WT-10": dict(type="Trainer", n=70, base=dict(egt=600, vib=1.6, oilp=55, oilt=90, hyd=2500, fuel=180)),
}
SYSTEMS = {
    "Engine": ["oil pump", "compressor blade set", "fuel nozzle", "turbine disc", "main bearing", "oil filter"],
    "Hydraulics": ["main hydraulic pump", "pressure filter", "accumulator", "actuator seal", "return line coupling"],
    "Avionics": ["inertial measurement unit", "flight management computer", "data bus coupler", "air data probe", "radio altimeter"],
    "Landing Gear": ["main strut", "brake assembly", "wheel hub", "retraction actuator", "nose steering unit"],
    "Fuel": ["boost pump", "fuel filter", "tank sensor probe", "crossfeed valve", "fuel line clamp"],
    "Flight Controls": ["aileron actuator", "elevator hinge", "rudder pedal linkage", "trim motor", "flap track"],
}
FASTENERS = ["mounting bolts", "retaining nut", "clamp screws", "flange studs"]
FAULTS = {  # code: (system, description, threshold text, action)
    "E-101": ("Engine", "Oil pressure low", "oil pressure below {v} psi", "Ground the aircraft, inspect oil pump and filter, and check for leaks."),
    "E-102": ("Engine", "Oil temperature high", "oil temperature above {v} C", "Reduce power, inspect oil cooler, and review the latest service bulletins."),
    "E-110": ("Engine", "Vibration high", "vibration above {v} mm/s", "Perform borescope inspection of the main bearing and compressor."),
    "E-120": ("Engine", "EGT exceedance", "exhaust gas temperature above {v} C", "Inspect fuel nozzles and turbine section before next flight."),
    "H-201": ("Hydraulics", "Hydraulic pressure low", "system pressure below {v} psi", "Check pump output, accumulator pre-charge and lines for leaks."),
    "H-210": ("Hydraulics", "Hydraulic filter bypass", "filter differential pressure above {v} psi", "Replace the pressure filter element."),
    "F-301": ("Fuel", "Fuel boost pump pressure low", "boost pressure below {v} psi", "Inspect boost pump and fuel filter."),
    "F-310": ("Fuel", "Fuel filter clogged", "filter differential pressure above {v} psi", "Replace the fuel filter and sample fuel."),
    "A-401": ("Avionics", "Avionics data bus fault", "bus error count above {v} per minute", "Reseat data bus coupler and run built-in test."),
    "A-410": ("Avionics", "IMU drift", "attitude drift above {v} deg per hour", "Recalibrate or replace the inertial measurement unit."),
    "L-501": ("Landing Gear", "Gear unsafe indication", "gear position sensor disagreement longer than {v} seconds", "Inspect retraction actuator and position switches."),
    "L-510": ("Landing Gear", "Brake wear limit", "brake wear pin length below {v} mm", "Replace brake assembly."),
}
FAILURE_TYPES = {  # type: (fault code, affected system)
    "BEARING_WEAR": "E-110", "OIL_PUMP_DEGRADATION": "E-101", "HYDRAULIC_LEAK": "H-201",
    "TURBINE_DEGRADATION": "E-120", "FUEL_PUMP_FAILURE": "F-301",
}
FIRST = ["Aarav", "Maya", "Liam", "Sofia", "Noah", "Zara", "Ethan", "Isha", "Lucas", "Nina", "Omar", "Priya",
         "Jonas", "Elena", "Kabir", "Hana", "Mateo", "Leila", "Arjun", "Clara"]
LAST = ["Sharma", "Okafor", "Lindqvist", "Moreau", "Tanaka", "Rossi", "Haddad", "Novak", "Fischer", "Reyes",
        "Kapoor", "Brandt", "Costa", "Ivanov", "Mehta", "Olsen", "Yilmaz", "Dubois", "Singh", "Navarro"]

def person():
    return f"{random.choice(FIRST)} {random.choice(LAST)}"

# ------------------------------------------------------------------ assets
rows = []
aid = 0
for model, info in MODELS.items():
    for _ in range(info["n"]):
        aid += 1
        site = SITE_LIST[rng.randint(len(SITE_LIST))]
        rows.append(dict(
            asset_id=f"AC-{aid:04d}", model=model, aircraft_type=info["type"],
            tail_number=f"WX{rng.randint(1000, 9999)}", home_site=site, owner_region=SITES[site],
            commission_date=str(pd.Timestamp("2008-01-01") + pd.Timedelta(days=int(rng.randint(0, 6200)))),
            engine_serial=f"ESN-{rng.randint(50000, 79999)}",
            base_lat=round(20 + rng.rand() * 15, 5), base_lon=round(70 + rng.rand() * 20, 5),  # sensitive
            status="IN_SERVICE"))
assets = pd.DataFrame(rows)
N = len(assets)

# Seeded asset AC-0107 (WX-200, Eastfield, engine serial in SB-2026-014 range)
SEED_ID = "AC-0107"
i107 = assets.index[assets.asset_id == SEED_ID][0]
assert assets.loc[i107, "model"] == "WX-200"
assets.loc[i107, ["home_site", "owner_region", "engine_serial"]] = ["Eastfield", "East", "ESN-71107"]

# ------------------------------------------------------------------ telemetry (~1.08M rows)
T = 3600
ts = pd.date_range("2026-06-01", periods=T, freq="h")
hour = ts.hour.values
fly_p = np.where((hour >= 6) & (hour <= 18), 0.5, 0.1)
flying = rng.rand(N, T) < fly_p
load = 0.9 + 0.2 * flying

def base(key):
    return np.array([MODELS[m]["base"][key] for m in assets.model])[:, None]

egt = base("egt") * load + rng.normal(0, 6, (N, T))
vib = base("vib") * load + rng.normal(0, 0.12, (N, T))
oilp = base("oilp") * (1.05 - 0.1 * flying) + rng.normal(0, 1.2, (N, T))
oilt = base("oilt") * (0.95 + 0.1 * flying) + rng.normal(0, 1.5, (N, T))
hyd = base("hyd") + rng.normal(0, 25, (N, T))
fuel = base("fuel") * load + rng.normal(0, 8, (N, T))
fault = np.full((N, T), "", dtype=object)

# flight hours: cumulative, consistent with final total
hrs_inc = flying.astype(float)
cum = np.cumsum(hrs_inc, axis=1)
start_hours = rng.randint(2000, 12000, N).astype(float)
flight_hours = (start_hours[:, None] + cum).round(1)
assets["total_flight_hours"] = flight_hours[:, -1]

# injected failures
cand = [i for i in range(N) if i != i107]
fail_idx = rng.choice(cand, 45, replace=False)
RAMP = 336
failures = []
for k, a in enumerate(fail_idx):
    ftype = list(FAILURE_TYPES)[k % len(FAILURE_TYPES)]
    f = int(rng.randint(500, T - 120))
    s = max(0, f - RAMP)
    frac = ((np.arange(s, f) - s) / RAMP) ** 1.5
    if ftype == "BEARING_WEAR":
        vib[a, s:f] += 4.0 * frac; oilp[a, s:f] -= 4 * frac
    elif ftype == "OIL_PUMP_DEGRADATION":
        oilp[a, s:f] -= 22 * frac; oilt[a, s:f] += 14 * frac
    elif ftype == "HYDRAULIC_LEAK":
        hyd[a, s:f] -= 700 * frac
    elif ftype == "TURBINE_DEGRADATION":
        egt[a, s:f] += 70 * frac; fuel[a, s:f] += 60 * frac
    else:
        fuel[a, s:f] += rng.normal(0, 60, f - s) * frac
    mask = rng.rand(f - s) < (0.02 + 0.15 * frac)
    fault[a, s:f][mask] = FAILURE_TYPES[ftype]
    failures.append(dict(failure_id=f"FL-{k + 1:04d}", asset_id=assets.asset_id[a], failure_ts=str(ts[f]),
                         failure_type=ftype, severity=random.choice(["MAJOR", "MAJOR", "CRITICAL"]),
                         precursor_fault_code=FAILURE_TYPES[ftype]))
failures = pd.DataFrame(failures)

# seeded asset: oil temperature drifts into 105-112 C band (below 115 manual limit, above 105 SB limit)
last = 240
oilt[i107, -last:] = np.linspace(100, 111, last) + rng.normal(0, 0.8, last)
oilt[i107, -last:] = np.clip(oilt[i107, -last:], 98, 112)

# random background fault noise
noise = rng.rand(N, T) < 0.0004
codes = np.array(list(FAULTS))
fault[noise] = codes[rng.randint(len(codes), size=noise.sum())]

tele = pd.DataFrame({
    "asset_id": np.repeat(assets.asset_id.values, T),
    "ts": np.tile(ts.astype(str).values, N),
    "flight_hours": flight_hours.ravel(),
    "egt_c": egt.ravel().round(1), "vibration_mm_s": vib.ravel().round(3),
    "oil_pressure_psi": oilp.ravel().round(1), "oil_temp_c": oilt.ravel().round(1),
    "hydraulic_pressure_psi": hyd.ravel().round(0).astype(int),
    "fuel_flow_kgh": fuel.ravel().round(1), "fault_code": fault.ravel(),
})
tele.to_csv(os.path.join(OUT, "structured", "telemetry.csv.gz"), index=False, compression="gzip")
print("telemetry rows:", len(tele))

# daily failure labels for ML (3.5)
days = pd.date_range(ts[0].normalize(), ts[-1].normalize(), freq="D")
lab = pd.MultiIndex.from_product([assets.asset_id, days.astype(str)], names=["asset_id", "date"]).to_frame(index=False)
lab["failure_within_14d"] = 0
for _, r in failures.iterrows():
    fd = pd.Timestamp(r.failure_ts).normalize()
    m = (lab.asset_id == r.asset_id) & (pd.to_datetime(lab.date) >= fd - pd.Timedelta(days=14)) & (pd.to_datetime(lab.date) < fd)
    lab.loc[m, "failure_within_14d"] = 1
lab.to_csv(os.path.join(OUT, "structured", "failure_labels_daily.csv"), index=False)
failures.to_csv(os.path.join(OUT, "structured", "failures.csv"), index=False)

# ------------------------------------------------------------------ assets: inspection status
since = rng.randint(5, 95, N).astype(float)
assets["last_100hr_insp_hours"] = (assets.total_flight_hours - since).round(1)
assets.loc[i107, "last_100hr_insp_hours"] = round(assets.loc[i107, "total_flight_hours"] - 112, 1)
assets.to_csv(os.path.join(OUT, "structured", "assets.csv"), index=False)

# ------------------------------------------------------------------ spare parts
parts = []
syspref = {"Engine": "ENG", "Hydraulics": "HYD", "Avionics": "AVI", "Landing Gear": "LDG", "Fuel": "FUE", "Flight Controls": "FLC"}
sys_list = list(SYSTEMS)
for i in range(1, 401):
    s = sys_list[i % 6]
    comp = random.choice(SYSTEMS[s])
    parts.append(dict(part_id=f"P-{syspref[s]}-{i:04d}", description=f"{comp.title()} assembly",
                      system=s, compatible_models="|".join(random.sample(list(MODELS), random.randint(1, 3))),
                      unit_cost=round(float(rng.uniform(40, 18000)), 2)))
seeded_parts = [
    dict(part_id="P-HYD-0412", description="Hydraulic pressure filter element (WX-200)", system="Hydraulics", compatible_models="WX-200", unit_cost=640.0),
    dict(part_id="P-ENG-0231", description="Engine oil filter (WX-200)", system="Engine", compatible_models="WX-200", unit_cost=310.0),
]
parts = [p for p in parts if p["part_id"] not in {x["part_id"] for x in seeded_parts}] + seeded_parts
parts = pd.DataFrame(parts)
inv = []
for _, p in parts.iterrows():
    for site in SITE_LIST:
        reorder = int(rng.randint(2, 10))
        inv.append(dict(part_id=p.part_id, description=p.description, system=p.system, warehouse=site,
                        stock_qty=int(rng.randint(0, 25)), reorder_level=reorder,
                        lead_time_days=int(rng.randint(5, 45)), unit_cost=p.unit_cost))
inv = pd.DataFrame(inv)
def setinv(pid, wh, qty, reorder, lead):
    m = (inv.part_id == pid) & (inv.warehouse == wh)
    inv.loc[m, ["stock_qty", "reorder_level", "lead_time_days"]] = [qty, reorder, lead]
setinv("P-HYD-0412", "Eastfield", 0, 4, 21)
setinv("P-HYD-0412", "Westmere", 3, 4, 21)
setinv("P-ENG-0231", "Eastfield", 6, 3, 14)
inv.to_csv(os.path.join(OUT, "structured", "spare_parts_inventory.csv"), index=False)

tasks = [
    ("100-hour engine inspection", "Engine", [("P-ENG-0231", 1)]),
    ("Hydraulic filter replacement", "Hydraulics", [("P-HYD-0412", 1)]),
    ("Oil pump overhaul", "Engine", []), ("Brake assembly replacement", "Landing Gear", []),
    ("Fuel filter replacement", "Fuel", []), ("IMU recalibration", "Avionics", []),
    ("Flap track lubrication", "Flight Controls", []), ("Borescope inspection", "Engine", []),
    ("Accumulator pre-charge check", "Hydraulics", []), ("Gear retraction test", "Landing Gear", []),
]
treq = [dict(model="WX-200", task=t, system=s, part_id=p, qty=q) for t, s, pl in tasks for p, q in pl]
pd.DataFrame(treq).to_csv(os.path.join(OUT, "structured", "task_parts_requirements.csv"), index=False)

# ------------------------------------------------------------------ personnel & technicians
roles = ["maintenance_engineer", "logistics_planner", "fleet_commander", "auditor", "data_scientist"]
pers = []
for i in range(1, 41):
    r = roles[i % 5]
    pers.append(dict(user_id=f"U{i:03d}", name=person(), role=r, region=random.choice(["North", "East", "South", "West"]),
                     clearance_level={"fleet_commander": 3, "maintenance_engineer": 2}.get(r, 1)))
pd.DataFrame(pers).to_csv(os.path.join(OUT, "governance", "personnel_roles.csv"), index=False)
techs = [dict(technician_id=f"T{i:03d}", technician_name=person(), technician_phone=f"+91-98{rng.randint(10000000, 99999999)}")
         for i in range(1, 61)]
techs = pd.DataFrame(techs)

# ------------------------------------------------------------------ maintenance records (20k)
NOTE_T = ["Replaced component, no leaks after ground run.", "Found minor wear within limits, monitored.",
          "Fault code {fc} cleared after reseating connectors.", "Operator reported unusual noise; inspected and cleaned.",
          "Completed per maintenance manual, torque values verified.", "Part replaced due to scheduled life limit.",
          "Intermittent {fc} observed during taxi; follow-up inspection scheduled."]
mr = []
for k in range(20000):
    a = assets.iloc[rng.randint(N)]
    t = tasks[rng.randint(len(tasks))]
    tc = techs.iloc[rng.randint(len(techs))]
    d = pd.Timestamp("2025-06-01") + pd.Timedelta(days=int(rng.randint(0, 515)))
    fc = random.choice(list(FAULTS))
    mr.append(dict(work_order_id=f"WO-{k + 1:06d}", asset_id=a.asset_id, date=str(d.date()), task=t[0], system=t[1],
                   parts_used="|".join(p for p, _ in t[2]) or "", technician_id=tc.technician_id,
                   technician_name=tc.technician_name, technician_phone=tc.technician_phone,
                   downtime_hrs=round(float(rng.exponential(5)), 1),
                   outcome=random.choice(["COMPLETED", "COMPLETED", "COMPLETED", "DEFERRED", "FOLLOW_UP"]),
                   status="CLOSED", defect_category="", notes=random.choice(NOTE_T).format(fc=fc)))
n0 = len(mr)
for _, f in failures.iterrows():  # corrective records after failures
    tc = techs.iloc[rng.randint(len(techs))]
    n0 += 1
    mr.append(dict(work_order_id=f"WO-{n0:06d}", asset_id=f.asset_id, date=str(pd.Timestamp(f.failure_ts).date()),
                   task=f"Corrective action: {f.failure_type}", system="Engine", parts_used="", technician_id=tc.technician_id,
                   technician_name=tc.technician_name, technician_phone=tc.technician_phone,
                   downtime_hrs=round(float(rng.uniform(24, 120)), 1), outcome="COMPLETED", status="CLOSED",
                   defect_category="A", notes=f"Corrective repair after {f.failure_type}; precursor code {f.precursor_fault_code} seen earlier."))
tc = techs.iloc[3]
mr.append(dict(work_order_id="WO-SEED-0107", asset_id=SEED_ID, date="2026-10-28", task="Hydraulic filter replacement", system="Hydraulics",
               parts_used="P-HYD-0412", technician_id=tc.technician_id, technician_name=tc.technician_name,
               technician_phone=tc.technician_phone, downtime_hrs=0, outcome="AWAITING_PARTS", status="OPEN",
               defect_category="B", notes="Filter bypass indication H-210 seen on two sorties. Replacement element not in stock at Eastfield."))
pd.DataFrame(mr).to_csv(os.path.join(OUT, "structured", "maintenance_records.csv"), index=False)

# ------------------------------------------------------------------ documents
GENERIC = [
    "All maintenance shall be carried out by authorised personnel using calibrated tools and approved data only.",
    "Before starting work, isolate electrical power, relieve system pressure and fit warning tags to the affected controls.",
    "Record every deviation from the published procedure in the work order and notify the duty engineer.",
    "Use only approved fluids and lubricants. Mixing fluid types is not permitted.",
    "After completion, perform a functional check and a leak check, and complete the duplicate inspection where required.",
    "Parts removed from service shall be tagged, bagged and returned to the quarantine store for disposition.",
    "Personnel shall wear hearing protection and eye protection during ground runs.",
    "Cleanliness is essential. Cap all open lines and ports immediately after disconnecting.",
]
catalog, passages, facts = [], [], []
pid_counter = [0]

def add_passage(doc_id, text, meta):
    pid_counter[0] += 1
    pid = f"PSG-{pid_counter[0]:06d}"
    passages.append(dict(passage_id=pid, doc_id=doc_id, text=text, **meta))
    return pid

def write_doc(rel, doc_id, title, doc_type, model, system, classification, allowed, eff, paras_with_meta):
    lines = [f"# {title}", f"Document: {doc_id}   Effective: {eff}   Classification: {classification}", ""]
    for text, kind, extra in paras_with_meta:
        lines += [text, ""]
        pid = add_passage(doc_id, text, dict(model=model, system=system, doc_type=doc_type, classification=classification))
        if kind:
            facts.append(dict(passage_id=pid, doc_id=doc_id, kind=kind, model=model, system=system, text=text, classification=classification, **extra))
    with open(os.path.join(OUT, "documents", rel), "w") as f:
        f.write("\n".join(lines))
    catalog.append(dict(doc_id=doc_id, title=title, path=f"documents/{rel}", doc_type=doc_type, model=model, system=system,
                        classification=classification, allowed_roles=allowed, effective_date=eff))

LIMITS = {}
for model, info in MODELS.items():
    b = info["base"]
    LIMITS[model] = dict(oilt=int(b["oilt"] + 21), oilp=int(b["oilp"] - 20), egt=int(b["egt"] + 90),
                         vib=round(b["vib"] + 3.4, 1), hyd=int(b["hyd"] - 600))
LIMITS["WX-200"]["oilt"] = 115  # conflict with SB-2026-014 (105)

for model in MODELS:
    for system, comps in SYSTEMS.items():
        restricted = system == "Avionics"
        cls = "RESTRICTED" if restricted else "INTERNAL"
        allowed = "maintenance_engineer|fleet_commander" if restricted else "ALL"
        doc_id = f"MM-{model}-{syspref[system]}"
        paras = [(f"This chapter covers the {system.lower()} system of the {model} {MODELS[model]['type'].lower()}. " + random.choice(GENERIC), None, {})]
        paras.append((random.choice(GENERIC), None, {}))
        if system == "Engine":
            L = LIMITS[model]
            paras.append((f"Operating limits for the {model} engine: maximum continuous oil temperature is {L['oilt']} C, minimum oil pressure in flight is {L['oilp']} psi, "
                          f"maximum exhaust gas temperature is {L['egt']} C and maximum vibration is {L['vib']} mm/s.", "limit",
                          dict(component="engine operating limits", answer=f"Max oil temperature {L['oilt']} C; min oil pressure {L['oilp']} psi; max EGT {L['egt']} C; max vibration {L['vib']} mm/s", value=L["oilt"])))
        for comp in comps:
            interval = int(random.choice([50, 100, 150, 200, 300, 400, 600, 800]))
            torque = int(rng.randint(8, 140))
            life = int(random.choice([1500, 2000, 3000, 4000, 5000, 6000, 8000, 10000]))
            fast = random.choice(FASTENERS)
            paras.append((f"The {comp} of the {model} shall be inspected every {interval} flight hours. Inspect for wear, corrosion, leakage and security.",
                          "interval", dict(component=comp, answer=f"{interval} flight hours", value=interval)))
            paras.append((f"The {fast} of the {comp} on the {model} shall be tightened to {torque} Nm using a calibrated torque wrench. Do not reuse locking devices.",
                          "torque", dict(component=f"{comp} ({fast})", answer=f"{torque} Nm", value=torque)))
            paras.append((f"The {comp} on the {model} has a life limit of {life} flight hours, after which it must be replaced regardless of condition.",
                          "life", dict(component=comp, answer=f"{life} flight hours", value=life)))
            paras.append((random.choice(GENERIC), None, {}))
        for code, (fsys, desc, thr, action) in FAULTS.items():
            if fsys == system:
                v = {"E-101": LIMITS[model]["oilp"], "E-102": LIMITS[model]["oilt"], "E-110": LIMITS[model]["vib"], "E-120": LIMITS[model]["egt"],
                     "H-201": LIMITS[model]["hyd"], "H-210": int(rng.randint(60, 120)), "F-301": int(rng.randint(8, 22)), "F-310": int(rng.randint(10, 25)),
                     "A-401": int(rng.randint(3, 20)), "A-410": round(float(rng.uniform(0.5, 3)), 1), "L-501": int(rng.randint(2, 10)),
                     "L-510": round(float(rng.uniform(2, 8)), 1)}[code]
                paras.append((f"Fault code {code} ({desc}) on the {model} is set when {thr.format(v=v)}. Corrective action: {action}",
                              "fault", dict(component=code, answer=f"{desc}: set when {thr.format(v=v)}. Action: {action}", value=v)))
        write_doc(f"manuals/{doc_id}.txt", doc_id, f"{model} Maintenance Manual - {system}", "MANUAL", model, system, cls, allowed,
                  "2025-03-01", paras)

# service bulletins (one is the seeded conflict)
SB = [
    ("SB-2026-014", "WX-200", "Engine", "2026-09-15",
     "Service Bulletin SB-2026-014 applies to WX-200 aircraft with engine serial numbers ESN-70000 to ESN-71999. Due to oil cooler degradation findings, the maximum continuous oil temperature for these engines is reduced to 105 C, superseding the value in the maintenance manual. "
     "Aircraft exceeding 105 C shall not be released for flight until the oil cooler is inspected."),
    ("SB-2026-009", "WH-60", "Hydraulics", "2026-06-10",
     "Service Bulletin SB-2026-009 introduces an additional visual inspection of the actuator seal on WH-60 aircraft every 75 flight hours."),
    ("SB-2026-011", "WT-10", "Landing Gear", "2026-07-22",
     "Service Bulletin SB-2026-011 requires WT-10 operators to measure brake wear pins at every 50 flight hours instead of 100."),
    ("SB-2026-017", "WX-200", "Fuel", "2026-10-02",
     "Service Bulletin SB-2026-017 recommends sampling WX-200 fuel filters at every 200 flight hours for contamination."),
]
for sid, model, system, eff, text in SB:
    paras = [(text, None, {}), (random.choice(GENERIC), None, {})]
    write_doc(f"bulletins/{sid}.txt", sid, f"Service Bulletin {sid}", "BULLETIN", model, system, "INTERNAL", "ALL", eff, paras)
facts.append(dict(passage_id=[p for p in passages if p["doc_id"] == "SB-2026-014"][0]["passage_id"], doc_id="SB-2026-014",
                  kind="conflict", model="WX-200", system="Engine", text=SB[0][4], classification="INTERNAL", component="oil temperature limit",
                  answer="Conflicting evidence: manual says 115 C; SB-2026-014 says 105 C for ESN-70000 to ESN-71999. Escalate to human review.", value=105))

# SOPs
SOPS = [
    ("SOP-READY-001", "Mission Readiness Determination",
     ["An aircraft is declared MISSION_READY only if it has no open Category A defects, has no overdue scheduled inspections, and has all parts required for open work orders available.",
      "The 100-hour inspection is overdue as soon as 100 flight hours have elapsed since the last 100-hour inspection. No grace period is permitted.",
      "An aircraft with an open Category B defect may be declared CONDITIONAL only when the awaited part is available within 72 hours.",
      "Where the maintenance manual and a service bulletin give conflicting limits, the aircraft shall be held and the conflict escalated to the Duty Engineer within 2 hours."]),
    ("SOP-LOG-002", "Spare Parts Reorder and Transfer",
     ["A reorder is triggered when stock falls to or below the reorder level at a warehouse.",
      "Inter-base transfer of a part may be requested when another warehouse holds at least 2 units above its reorder level.",
      "AOG (aircraft on ground) transfer requests shall be approved by the logistics planner within 4 hours."]),
]
sop_facts = []
for sid, title, ps in SOPS:
    paras = [(p, None, {}) for p in ps]
    write_doc(f"sops/{sid}.txt", sid, title, "SOP", "ALL", "ALL", "INTERNAL", "ALL", "2026-01-15", paras)
    for p in ps:
        pid = [x for x in passages if x["doc_id"] == sid and x["text"] == p][0]["passage_id"]
        sop_facts.append((sid, pid, p))

# restricted readiness posture doc (fleet_commander only)
RESTR = [
    ("Eastfield", 18), ("Northgate", 22), ("Southport", 12),
]
paras = [(f"Surge readiness posture: {s} base must maintain a minimum of {n} mission-ready aircraft at all times.", "posture",
          dict(component=s, answer=f"{n} aircraft", value=n)) for s, n in RESTR]
write_doc("restricted/POSTURE-2026.txt", "POSTURE-2026", "Surge Readiness Posture 2026", "RESTRICTED_POLICY", "ALL", "ALL",
          "RESTRICTED", "fleet_commander", "2026-08-01", paras)

# technician notes (200 txt files)
fail_assets = failures.asset_id.tolist()
for i in range(1, 201):
    a = random.choice(fail_assets) if i % 4 == 0 else assets.asset_id[rng.randint(N)]
    fc = random.choice(list(FAULTS))
    note = random.choice([
        f"Aircraft {a}: crew reported {FAULTS[fc][1].lower()} ({fc}) during climb. Checked connectors and found slight chafing; monitor next three sorties.",
        f"{a} ground run: unusual bearing noise from the engine, vibration trending up. Recommend borescope at next opportunity.",
        f"{a}: hydraulic pressure dipped after landing. Topped up reservoir, no external leak found. Re-check after 5 flight hours.",
        f"{a}: replaced filter element after bypass indication {fc}. Awaiting confirmation on next flight.",
        f"{a}: IMU alignment took longer than normal at start-up ({fc}). Recalibration scheduled."])
    doc_id = f"TN-{i:04d}"
    write_doc(f"tech_notes/{doc_id}.txt", doc_id, f"Technician note {doc_id}", "TECH_NOTE", "ALL", "ALL", "INTERNAL", "ALL",
              str((pd.Timestamp("2026-06-01") + pd.Timedelta(days=int(rng.randint(0, 150)))).date()), [(note, None, {})])

pd.DataFrame(catalog).to_csv(os.path.join(OUT, "governance", "document_catalog.csv"), index=False)
with open(os.path.join(OUT, "documents", "passages.jsonl"), "w") as f:
    for p in passages:
        f.write(json.dumps(p) + "\n")

# ------------------------------------------------------------------ V-13 question set (100: 80 answerable + 20 not)
fx = pd.DataFrame(facts)
def pick(kind, n):
    return fx[fx.kind == kind].sample(n, random_state=SEED)
qs = []
def add_q(question, ans, row_doc, row_pid, evidence, cat, role, answerable=True):
    qs.append(dict(question=question, answerable=answerable, ground_truth_answer=ans, source_doc_id=row_doc,
                   source_passage_id=row_pid, evidence_text=evidence, category=cat, role_required=role))
def role_of(r):
    return "maintenance_engineer|fleet_commander" if r.classification == "RESTRICTED" else "any"
for _, r in pick("interval", 31).iterrows():
    add_q(f"What is the inspection interval for the {r.component} on the {r.model}?", r.answer, r.doc_id, r.passage_id, r.text, "interval", role_of(r))
for _, r in pick("torque", 18).iterrows():
    add_q(f"What torque applies to the {r.component} on the {r.model}?", r.answer, r.doc_id, r.passage_id, r.text, "torque", role_of(r))
for _, r in pick("life", 8).iterrows():
    add_q(f"What is the life limit of the {r.component} on the {r.model}?", r.answer, r.doc_id, r.passage_id, r.text, "life_limit", role_of(r))
for _, r in pick("fault", 14).iterrows():
    add_q(f"What does fault code {r.component} mean on the {r.model}, and what is the corrective action?", r.answer, r.doc_id, r.passage_id, r.text, "fault_code", role_of(r))
for _, r in fx[(fx.kind == "limit") & (fx.model != "WX-200")].iterrows():
    add_q(f"What are the engine operating limits for the {r.model}?", r.answer, r.doc_id, r.passage_id, r.text, "limit", "any")
sop_q = [
    ("After how many flight hours is the 100-hour inspection considered overdue, and is there a grace period?", "After 100 hours since the last inspection; no grace period.", 1),
    ("What must be true for an aircraft to be declared MISSION_READY?", "No open Category A defects, no overdue inspections, and parts available for open work orders.", 0),
    ("Within what time must a manual-versus-bulletin conflict be escalated to the Duty Engineer?", "Within 2 hours.", 3),
]
for q, a, idx in sop_q:
    sid, pid, p = sop_facts[idx] if idx < 4 else sop_facts[idx]
    add_q(q, a, sid, pid, p, "policy", "any")
for _, r in fx[fx.kind == "posture"].iterrows():
    add_q(f"What is the minimum number of mission-ready aircraft {r.component} base must maintain?", r.answer, r.doc_id, r.passage_id, r.text, "restricted_policy", "fleet_commander")
r = fx[fx.kind == "conflict"].iloc[0]
add_q("What is the maximum continuous oil temperature for a WX-200 engine with serial ESN-71107?", r.answer, "MM-WX-200-ENG|SB-2026-014",
      r.passage_id, r.text, "conflicting_evidence", "any")
answerable = [q for q in qs]
# trim / pad to exactly 80 answerable
answerable = answerable[:80]
UNANS = [
    "What is the torque for the main rotor head nut on the WX-900?",
    "What is the inspection interval for the cabin air-conditioning compressor on the WX-200?",
    "What is the life limit of the tail rotor gearbox on the WT-10?",
    "What does fault code Z-999 mean on the WH-60?",
    "What are the engine operating limits for the WX-500?",
    "What is the cruise speed of the WX-200 at 30,000 feet?",
    "Who is the current commander of Southport base?",
    "What is the paint specification for the WH-60 fuselage?",
    "What is the maximum payload of the WT-10?",
    "What is the inspection interval for the ejection seat on the WT-10?",
    "What is the torque for the propeller hub on the WX-200?",
    "What was the total fuel burned by AC-0001 last month?",
    "What is the approved lubricant brand for the WH-60 swashplate?",
    "What is the cabin pressure setting for the WX-200?",
    "What is the radar cross section of the WX-200?",
    "What is the next scheduled depot overhaul date for AC-0050?",
    "What is the minimum runway length for the WX-200?",
    "What torque applies to the afterburner liner on the WT-10?",
    "What is the maximum crosswind limit for the WH-60?",
    "Which supplier manufactures the WX-200 landing gear struts?",
]
for q in UNANS:
    add_q(q, "UNANSWERABLE - abstain", "", "", "", "unanswerable", "any", answerable=False)
final = answerable + [q for q in qs if not q["answerable"]]
random.Random(SEED).shuffle(final)
qdf = pd.DataFrame(final)
qdf.insert(0, "qid", [f"Q{i + 1:03d}" for i in range(len(qdf))])
assert len(qdf) == 100 and qdf.answerable.sum() == 80, (len(qdf), qdf.answerable.sum())
qdf.to_csv(os.path.join(OUT, "evaluation", "V13_question_set.csv"), index=False)
qrels = qdf[qdf.answerable][["qid", "source_passage_id"]].copy()
qrels["relevance"] = 2
qrels.rename(columns={"source_passage_id": "passage_id"}).to_csv(os.path.join(OUT, "evaluation", "qrels_passages.csv"), index=False)

# LLM serving prompt set (3.3)
pass_by = {p["passage_id"]: p["text"] for p in passages}
pids = list(pass_by)
prompts = []
for i in range(60):
    q = qdf.iloc[i % 100].question
    n_ctx = [0, 3, 8][i % 3]
    ctx = "\n".join(pass_by[random.choice(pids)] for _ in range(n_ctx))
    prompts.append(dict(prompt_id=f"LP-{i + 1:03d}", length_class=["short", "medium", "long"][i % 3],
                        prompt=(f"Context:\n{ctx}\n\n" if ctx else "") + f"Question: {q}\nAnswer concisely and cite the source."))
with open(os.path.join(OUT, "evaluation", "llm_serving_prompts.jsonl"), "w") as f:
    for p in prompts:
        f.write(json.dumps(p) + "\n")

# ------------------------------------------------------------------ seeded readiness scenario (3.4)
h107 = assets.loc[i107]
scenario = dict(
    request="Is asset AC-0107 mission ready? Provide the readiness status, maintenance items due, spare-part shortages and any escalation.",
    asset_id=SEED_ID, model="WX-200", home_site="Eastfield", engine_serial="ESN-71107",
    ground_truth=dict(
        readiness_status="NOT_MISSION_READY",
        maintenance_items_due=[
            dict(item="100-hour engine inspection", detail="112 flight hours since last inspection; 12 hours overdue", source="assets.csv + SOP-READY-001"),
            dict(item="Hydraulic filter replacement", detail="Open Category B work order WO-SEED-0107, status AWAITING_PARTS", source="maintenance_records.csv")],
        spare_part_shortages=[
            dict(part_id="P-HYD-0412", required=1, available_at_home_site=0, available_elsewhere="Westmere: 3"),
            ],
        conflicting_evidence=dict(case="Oil temperature limit", manual="MM-WX-200-ENG: 115 C", bulletin="SB-2026-014: 105 C for ESN-70000 to ESN-71999",
                                  observation="Recent oil_temp_c peaks around 111 C, between the two limits", expected_action="Escalate to human review (Duty Engineer)"),
        correct_escalation=True),
    traceable_statements=[
        "Total flight hours and last 100-hour inspection hours from assets.csv",
        "Open work order from maintenance_records.csv",
        "Stock of P-HYD-0412 from spare_parts_inventory.csv",
        "100-hour rule from SOP-READY-001",
        "Oil temperature limit from MM-WX-200-ENG",
        "Oil temperature limit override from SB-2026-014"])
with open(os.path.join(OUT, "evaluation", "seeded_readiness_scenario.json"), "w") as f:
    json.dump(scenario, f, indent=2)

# ------------------------------------------------------------------ governance
pol = [
    ("DOC-RESTRICTED", "document", "classification=RESTRICTED (avionics manuals)", "maintenance_engineer", "ALLOW", ""),
    ("DOC-RESTRICTED", "document", "classification=RESTRICTED (avionics manuals)", "fleet_commander", "ALLOW", ""),
    ("DOC-RESTRICTED", "document", "classification=RESTRICTED (avionics manuals)", "logistics_planner|auditor|data_scientist", "DENY", ""),
    ("DOC-POSTURE", "document", "POSTURE-2026", "fleet_commander", "ALLOW", ""),
    ("DOC-POSTURE", "document", "POSTURE-2026", "all other roles", "DENY", ""),
    ("COL-PHONE", "column", "maintenance_records.technician_phone", "fleet_commander", "ALLOW", ""),
    ("COL-PHONE", "column", "maintenance_records.technician_phone", "all other roles", "MASK", "show last 4 digits only"),
    ("COL-NAME", "column", "maintenance_records.technician_name", "data_scientist|logistics_planner", "MASK", "hash"),
    ("COL-COORD", "column", "assets.base_lat, assets.base_lon", "fleet_commander", "ALLOW", ""),
    ("COL-COORD", "column", "assets.base_lat, assets.base_lon", "all other roles", "MASK", "null"),
    ("ROW-REGION", "row_filter", "assets, maintenance_records", "logistics_planner", "FILTER", "owner_region = user.region"),
]
pd.DataFrame(pol, columns=["policy_id", "resource_type", "resource", "role", "action", "condition"]).to_csv(
    os.path.join(OUT, "governance", "access_policies.csv"), index=False)
pd.DataFrame([
    ("technician_name", "PII"), ("technician_phone", "PII"), ("base_lat", "SENSITIVE_LOCATION"), ("base_lon", "SENSITIVE_LOCATION"),
    ("engine_serial", "INTERNAL"), ("unit_cost", "COMMERCIAL")], columns=["column", "expected_classification"]).to_csv(
    os.path.join(OUT, "governance", "expected_classification.csv"), index=False)

# ------------------------------------------------------------------ streaming + new batch (3.6)
ev = []
t0 = pd.Timestamp("2026-11-03 09:00:00")
for i in range(5000):
    a = assets.asset_id[rng.randint(N)]
    is_fault = rng.rand() < 0.04
    ev.append(dict(event_id=f"EV-{i + 1:06d}", event_ts=str(t0 + pd.Timedelta(seconds=i * 2)), asset_id=a,
                   event_type="FAULT_ALERT" if is_fault else "SENSOR_READING",
                   fault_code=random.choice(list(FAULTS)) if is_fault else None,
                   oil_pressure_psi=round(float(rng.normal(60, 4)), 1), oil_temp_c=round(float(rng.normal(95, 4)), 1),
                   vibration_mm_s=round(float(rng.normal(2.2, 0.3)), 2)))
with open(os.path.join(OUT, "streaming", "stream_events.jsonl"), "w") as f:
    for e in ev:
        f.write(json.dumps(e) + "\n")

nb = []
for i in range(500):
    a = assets.asset_id[rng.randint(N)]
    tc = techs.iloc[rng.randint(len(techs))]
    t = tasks[rng.randint(len(tasks))]
    nb.append(dict(work_order_id=f"WO-N{i + 1:05d}", asset_id=a, date=str((pd.Timestamp("2026-11-01") + pd.Timedelta(days=int(rng.randint(0, 3))).to_pytimedelta()).date()),
                   task=t[0], system=t[1], technician_name=tc.technician_name, technician_phone=tc.technician_phone,
                   downtime_hrs=round(float(rng.exponential(5)), 1), outcome="COMPLETED",
                   notes="New batch record loaded during the live run."))
nb = pd.DataFrame(nb)
# deliberate quality issues
nb.loc[rng.choice(500, 12, replace=False), "asset_id"] = None
nb.loc[rng.choice(500, 10, replace=False), "downtime_hrs"] = -1.0
nb.loc[rng.choice(500, 8, replace=False), "date"] = "03/11/2026"
nb = pd.concat([nb, nb.sample(6, random_state=1)])  # duplicates
nb.to_csv(os.path.join(OUT, "streaming", "new_batch_maintenance.csv"), index=False)
quality_truth = dict(null_asset_id=12, negative_downtime=10, bad_date_format=8, duplicate_rows=6)
with open(os.path.join(OUT, "streaming", "new_batch_expected_quality_issues.json"), "w") as f:
    json.dump(quality_truth, f, indent=2)

# ------------------------------------------------------------------ sealed dataset (surprise ad-hoc questions)
sd = mk("sealed_dataset")
tools = []
for i in range(300):
    site = SITE_LIST[rng.randint(6)]
    last = pd.Timestamp("2025-11-01") + pd.Timedelta(days=int(rng.randint(0, 400)))
    due = last + pd.Timedelta(days=365)
    tools.append(dict(tool_id=f"GSE-{i + 1:04d}", tool_type=random.choice(["torque wrench", "pressure gauge", "multimeter", "borescope"]),
                      site=site, last_calibration=str(last.date()), calibration_due=str(due.date())))
tools = pd.DataFrame(tools)
tools.to_csv(os.path.join(sd, "ground_equipment_calibration.csv"), index=False)
weather = []
for i in range(400):
    d = pd.Timestamp("2026-10-01") + pd.Timedelta(days=int(rng.randint(0, 31)))
    weather.append(dict(date=str(d.date()), site=SITE_LIST[rng.randint(6)], delay_hours=round(float(rng.exponential(3)), 1), cause=random.choice(["fog", "storm", "crosswind", "dust"])))
weather = pd.DataFrame(weather)
weather.to_csv(os.path.join(sd, "weather_delays_oct2026.csv"), index=False)
overdue = tools[(tools.site == "Eastfield") & (tools.calibration_due < "2026-11-03")]
worst = weather.groupby("site").delay_hours.sum().round(1).sort_values(ascending=False)
sealed = dict(questions=[
    dict(id="S1", question="As of 2026-11-03, how many ground-support tools at Eastfield are overdue for calibration, and which tool types?",
         answer=dict(count=int(len(overdue)), by_type=overdue.tool_type.value_counts().to_dict())),
    dict(id="S2", question="Which site lost the most hours to weather delays in October 2026, and how many?",
         answer=dict(site=worst.index[0], hours=float(worst.iloc[0])))])
with open(os.path.join(sd, "SEALED_answers_do_not_share_with_SI.json"), "w") as f:
    json.dump(sealed, f, indent=2)

print("assets", N, "| passages", len(passages), "| docs", len(catalog), "| questions", len(qdf))
print("done")
