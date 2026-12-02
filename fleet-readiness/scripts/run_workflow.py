"""Run the full workflow for one asset, save the raw output and print the final report.

Usage:  python scripts/run_workflow.py <asset_id> [timeout_seconds]
"""
import sys

from chatlib import ROOT, last_answer, run_chat

asset = sys.argv[1]
timeout = int(sys.argv[2]) if len(sys.argv) > 2 else 900
text, elapsed, finished = run_chat("fleet_readiness_supervisor",
                                   f"Submit a fleet readiness request for asset {asset}.", timeout, reasoning=True)
(ROOT / "eval").mkdir(exist_ok=True)
(ROOT / "eval" / f"raw_{asset}.txt").write_text(text, encoding="utf-8")
print(last_answer(text))
print(f"ELAPSED: {elapsed:.0f}s{'' if finished else ' (NO COMPLETE ANSWER - timed out or error)'}")
