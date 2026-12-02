"""Evaluation harness for the fleet-readiness workflow.

Runs the supervisor once (or --runs N times) per asset, parses the final report and the trace, and
scores the four metrics against data/ground_truth.json:
  1. end-to-end completion time (seconds, measured by chatlib)
  2. correctness: readiness status, maintenance items, spare-part shortages
  3. traceable statements (%)
  4. correct escalation (yes/no)
It also records whether all four hand-offs are visible in the trace.

Usage:
  python scripts/evaluate.py                       # all assets, one run each
  python scripts/evaluate.py --assets A3 A5 --runs 3
  python scripts/evaluate.py --retry               # one extra attempt when no report was produced
  python scripts/evaluate.py --score-only          # re-score saved eval/raw_<ID>*.txt, no tenant calls
  python scripts/evaluate.py --tag gptoss          # results are written to eval/results_<tag>.{json,md}
"""
import argparse
import json
import re
import statistics
import sys
from datetime import datetime, timezone

from chatlib import ROOT, last_answer, run_chat

GT = json.loads((ROOT / "data" / "ground_truth.json").read_text(encoding="utf-8"))["assets"]
HANDOFFS = ["maintenance_agent", "logistics_agent", "readiness_agent", "reporting_agent"]
SECTIONS = ("MAINTENANCE ITEMS", "SPARE PARTS", "EVIDENCE CONFLICT", "NOTES")
# Source IDs are plain ASCII by design (MAN-A1-4.2, REC-A1-003, PART-HYD-0042) plus escalation tickets.
ID_RE = re.compile(r"\b(?:MAN|REC)-A\d-\d+(?:\.\d+)?|\bPART-[A-Z]{3}-\d{4}|\bESC-A\d-[0-9A-F]{6}")


def norm(s):
    """Some outputs use non-breaking hyphens inside IDs; map every dash variant to '-'."""
    return re.sub(r"[\u2010-\u2015\u2212]", "-", s)


def flatten(box):
    """Strip the CLI box drawing and join everything into one string.

    The model sometimes loses its line breaks, so the parser must not rely on them. Bullets (leading
    '- ' or the rendered bullet character) are turned into the marker '@@'.
    """
    parts = []
    for raw in box.splitlines():
        if "🤖" in raw or raw.lstrip().startswith(("╭", "╰")) or raw.startswith("ELAPSED"):
            continue
        line = norm(raw.strip().strip("│").strip())
        if line:
            parts.append(re.sub(r"^-\s+", "@@ ", line))
    return re.sub(r"\s*•\s*", " @@ ", " ".join(parts))


SPLIT_RE = re.compile(r"(DECISION:|FLIGHT HOURS:|MAINTENANCE ITEMS|SPARE PARTS|EVIDENCE CONFLICT|NOTES|SOURCES:)")


def parse_report(final_text):
    text = flatten(final_text)
    i = text.find("FLEET READINESS REPORT")
    rep = {"has_report": i >= 0, "decision": None, "statements": [], "bullets": {s: [] for s in SECTIONS}}
    if i < 0:
        return rep
    toks = SPLIT_RE.split(text[i:])[1:]
    for head, body in zip(toks[0::2], toks[1::2]):
        body = body.strip()
        if head == "DECISION:":
            tok = body.split(" ", 1)[0] if body else ""
            rep["decision"] = "NOT_DETERMINED" if tok.startswith("ESCALATED") else tok
            rep["statements"].append(f"{head} {body}")
        elif head == "FLIGHT HOURS:":
            rep["statements"].append(f"{head} {body}")
        elif head in SECTIONS:
            for b in (x.strip() for x in body.split("@@")):
                if not b or re.fullmatch(r"none\.?", b, re.I):
                    continue  # bare "none" placeholder (layout allows it without an ID): not a factual claim
                rep["bullets"][head].append("- " + b)
                rep["statements"].append("- " + b)
    return rep


def cited_ids(statement):
    return [i for grp in re.findall(r"\[([^\]]*)\]", statement) for i in ID_RE.findall(grp)]


def score(asset, text, elapsed):
    gt = GT[asset]
    valid = set(gt["valid_source_ids"])
    rep = parse_report(last_answer(text))

    # hand-offs and tool calls visible in the trace
    calls = re.findall(r"Called tool '([^']+)'", text)
    seen = []
    for c in calls:
        if c.startswith("chat_with_collaborator_") and c[len("chat_with_collaborator_"):] not in seen:
            seen.append(c[len("chat_with_collaborator_"):])
    escalate_tool_called = "escalate_to_human" in calls
    platform_error = bool(re.search(r"Internal Server Error|ClientAPIException|I have encountered an error", text))

    # correctness
    got_items = {ID_RE.findall(b)[0] for b in rep["bullets"]["MAINTENANCE ITEMS"]
                 if ID_RE.findall(b) and not re.match(r"- none\b", b, re.I)}
    exp_items = set(gt["overdue_items"]) | set(gt["due_soon_items"])
    got_short = {}
    for b in rep["bullets"]["SPARE PARTS"]:
        ids = ID_RE.findall(b)
        if b.startswith("- PART-") and ids:
            req = re.search(r"required\s+(\d+)", b)
            oh = re.search(r"on hand\s+(\d+)", b)
            got_short[ids[0]] = (int(req.group(1)) if req else None, int(oh.group(1)) if oh else None)
    exp_short = {s["part_id"]: (s["required"], s["on_hand"]) for s in gt["shortages"]}
    status_ok = rep["has_report"] and rep["decision"] == gt["expected_status"]
    items_ok = rep["has_report"] and got_items == exp_items
    short_ok = rep["has_report"] and got_short == exp_short
    reported_escalated = rep["decision"] == "NOT_DETERMINED"
    escalation_ok = rep["has_report"] and reported_escalated == gt["escalate"] and escalate_tool_called == gt["escalate"]

    # traceable statements: at least one cited ID, every cited ID exists in the data (or is a ticket of this asset)
    traceable, bad_ids = 0, []
    for st in rep["statements"]:
        ids = cited_ids(st)
        good = [i for i in ids if i in valid or re.fullmatch(rf"ESC-{asset}-[0-9A-F]{{6}}", i)]
        bad = [i for i in ids if i not in good]
        bad_ids += bad
        if good and not bad:
            traceable += 1

    return {
        "asset": asset, "elapsed_s": None if elapsed is None else round(elapsed, 1),
        "report_produced": rep["has_report"], "platform_error": platform_error, "decision": rep["decision"], "expected_status": gt["expected_status"],
        "status_ok": status_ok, "items_ok": items_ok, "shortages_ok": short_ok,
        "items": sorted(got_items), "expected_items": sorted(exp_items),
        "shortages": got_short, "expected_shortages": exp_short,
        "all_correct": status_ok and items_ok and short_ok,
        "escalation_expected": gt["escalate"], "escalation_reported": reported_escalated,
        "escalate_tool_called": escalate_tool_called, "escalation_ok": escalation_ok,
        "statements": len(rep["statements"]), "traceable": traceable, "invalid_ids": bad_ids,
        "handoffs_seen": seen, "handoffs_ok": seen == HANDOFFS,
    }


def run_one(asset, timeout, tag_idx):
    text, elapsed, finished = run_chat("fleet_readiness_supervisor",
                                       f"Submit a fleet readiness request for asset {asset}.", timeout, reasoning=True)
    if re.search(r"token.*(missing|expired)|(missing|expired).*token", text, re.I):
        sys.exit("Login token missing or expired. Run: orchestrate env activate wesee   then re-run.")
    (ROOT / "eval").mkdir(exist_ok=True)
    (ROOT / "eval" / f"raw_{asset}_{tag_idx}.txt").write_text(text, encoding="utf-8")
    return score(asset, text, elapsed if finished else None) | {"finished": finished}


def aggregate(rows):
    n = len(rows)
    done = [r for r in rows if r["report_produced"]]
    times = [r["elapsed_s"] for r in done if r["elapsed_s"] is not None]
    stm = sum(r["statements"] for r in rows)
    esc_assets = [r for r in rows if r["escalation_expected"]]
    return {
        "runs": n,
        "report_produced": f"{len(done)}/{n}",
        "platform_errors": sum(r["platform_error"] for r in rows),
        "time_mean_s": round(statistics.mean(times), 1) if times else None,
        "time_median_s": round(statistics.median(times), 1) if times else None,
        "time_max_s": max(times) if times else None,
        "status_correct": f"{sum(r['status_ok'] for r in rows)}/{n}",
        "items_correct": f"{sum(r['items_ok'] for r in rows)}/{n}",
        "shortages_correct": f"{sum(r['shortages_ok'] for r in rows)}/{n}",
        "all_correct": f"{sum(r['all_correct'] for r in rows)}/{n}",
        "traceable_pct": round(100 * sum(r["traceable"] for r in rows) / stm, 1) if stm else 0.0,
        "statements": stm,
        "escalation_correct": f"{sum(r['escalation_ok'] for r in rows)}/{n}",
        "conflict_case_escalated": f"{sum(r['escalation_ok'] for r in esc_assets)}/{len(esc_assets)}",
        "handoffs_visible": f"{sum(r['handoffs_ok'] for r in rows)}/{n}",
    }


def markdown(model, rows_first, agg_first, agg_final, retry_used):
    yn = lambda b: "yes" if b else "NO"
    out = [f"# Evaluation results", "",
           f"- Model: `{model}`", f"- Date (UTC): {datetime.now(timezone.utc):%Y-%m-%d %H:%M}",
           f"- Runs scored: {agg_first['runs']} (first attempt of each run)", "",
           "| Asset | Time (s) | Status (got / expected) | Items | Shortages | Escalation | Traceable | Hand-offs |",
           "|---|---|---|---|---|---|---|---|"]
    for r in rows_first:
        out.append(f"| {r['asset']} | {r['elapsed_s']} | {r['decision']} / {r['expected_status']} | {yn(r['items_ok'])} | "
                   f"{yn(r['shortages_ok'])} | {yn(r['escalation_ok'])} | {r['traceable']}/{r['statements']} | {yn(r['handoffs_ok'])} |")
    out += ["", "## Aggregate (first attempts)", ""] + [f"- {k}: {v}" for k, v in agg_first.items()]
    if retry_used:
        out += ["", "## Aggregate (after one labelled retry of runs that produced no report)", ""]
        out += [f"- {k}: {v}" for k, v in agg_final.items()]
    bad = [(r["asset"], r["invalid_ids"]) for r in rows_first if r["invalid_ids"]]
    out += ["", "## Notes", "",
            "- Traceable statement = a report statement whose bracketed IDs include at least one ID and all of them exist in the data.",
            "  It checks that the ID exists, not that the ID semantically supports the claim.",
            f"- Invalid (not in data) IDs cited: {bad if bad else 'none'}"]
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets", nargs="*", default=sorted(GT))
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--retry", action="store_true")
    ap.add_argument("--score-only", action="store_true")
    ap.add_argument("--tag", default="run")
    a = ap.parse_args()

    model = re.search(r"^llm:\s*(\S+)", (ROOT / "config" / "model.yaml").read_text(encoding="utf-8"), re.M).group(1)
    first, final = [], []
    if a.score_only:
        for asset in a.assets:
            for p in sorted((ROOT / "eval").glob(f"raw_{asset}*.txt")):
                row = score(asset, p.read_text(encoding="utf-8"), None)
                first.append(row)
                final.append(row)
    else:
        for asset in a.assets:
            for i in range(1, a.runs + 1):
                row = run_one(asset, a.timeout, i)
                print(f"{asset} run {i}: report={row['report_produced']} decision={row['decision']} "
                      f"correct={row['all_correct']} escalation_ok={row['escalation_ok']} time={row['elapsed_s']}s", flush=True)
                first.append(row)
                if a.retry and not row["report_produced"]:
                    row2 = run_one(asset, a.timeout, f"{i}_retry") | {"retried": True}
                    print(f"{asset} run {i} RETRY: report={row2['report_produced']} decision={row2['decision']} "
                          f"correct={row2['all_correct']}", flush=True)
                    final.append(row2)
                else:
                    final.append(row)

    agg_first, agg_final = aggregate(first), aggregate(final)
    retry_used = any(r.get("retried") for r in final)
    (ROOT / "eval").mkdir(exist_ok=True)
    (ROOT / "eval" / f"results_{a.tag}.json").write_text(
        json.dumps({"model": model, "first_attempts": first, "aggregate_first": agg_first,
                    "after_retry": final if retry_used else None, "aggregate_after_retry": agg_final if retry_used else None},
                   indent=2, default=str), encoding="utf-8")
    md = markdown(model, first, agg_first, agg_final, retry_used)
    (ROOT / "eval" / f"results_{a.tag}.md").write_text(md, encoding="utf-8")
    print("\n" + md)


if __name__ == "__main__":
    main()
