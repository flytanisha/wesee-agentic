"""Write the model from config/model.yaml into every agent yaml in agents/.

Run from the fleet-readiness folder:  python scripts/apply_model.py
Then re-import the agents. This is the only place the LLM name needs to change.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
model_cfg = (ROOT / "config" / "model.yaml").read_text(encoding="utf-8")
llm = re.search(r"^llm:\s*(\S+)\s*$", model_cfg, re.MULTILINE).group(1)

for path in sorted((ROOT / "agents").glob("*.agent.yaml")):
    text = path.read_text(encoding="utf-8")
    new, n = re.subn(r"^llm:.*$", f"llm: {llm}", text, count=1, flags=re.MULTILINE)
    path.write_text(new, encoding="utf-8")
    print(f"{path.name}: llm -> {llm}" if n else f"{path.name}: no llm line found")
