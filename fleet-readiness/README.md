# Fleet-Readiness Multi-Agent Workflow (IBM watsonx Orchestrate)

A panel submits a readiness request for a seeded helicopter (asset `A1` to `A5`). Five agents work
together and return a readiness report in which every statement carries a source ID. A seeded
conflicting-evidence case (`A5`) is escalated to human review instead of being given a verdict.

All data is synthetic. Nothing in this repo is real maintenance data.

## How it works

```
Panel request: "Submit a fleet readiness request for asset A3."
        |
        v
fleet_readiness_supervisor          fixed order, passes output on unchanged, decides nothing itself
   1. maintenance_agent   -> fleet_maintenance_kb (RAG over manuals + maintenance records)
   2. logistics_agent     -> check_spare_parts     (tool: stock vs required quantity)
   3. readiness_agent     -> assess_readiness      (tool: deterministic rules, conflict detection)
                          -> escalate_to_human     (tool: only when evidence conflicts)
   4. reporting_agent     -> final report, source ID on every statement
```

Design choices worth knowing:

- **The status is not decided by the LLM.** `assess_readiness` applies fixed rules to the manuals,
  records and stock, so the same asset always gets the same status. The agents only fetch, relay
  and format.
- **Escalation is created by `readiness_agent`.** When `assess_readiness` reports a conflict, the
  agent calls `escalate_to_human` and the report says `ESCALATED - HUMAN REVIEW REQUIRED` with no
  readiness verdict. The ticket ID is a hash of asset + sources (`ESC-A5-51951A`), so it is repeatable.
- **Source IDs are plain ASCII:** `MAN-A1-4.2` (manual section), `REC-A1-003` (maintenance record),
  `PART-HYD-0042` (spare part), `ESC-A5-51951A` (escalation ticket).

## The five test assets

Evaluation date in the data is 2025-06-30.

| Asset | Expected result | Why |
|---|---|---|
| A1 | `READY` | Nothing overdue or due soon |
| A2 | `NOT_READY` | Hydraulic pump inspection `MAN-A2-4.2` overdue |
| A3 | `NOT_READY` | Gearbox oil change `MAN-A3-4.3` overdue, and `PART-MRG-0210` short (needs 2, has 1) |
| A4 | `CONDITIONAL` | Oil filter `MAN-A4-4.1` due soon, `PART-ENG-0101` out of stock |
| A5 | `ESCALATED` | `REC-A5-006` says inspection serviceable, `REC-A5-007` (next day) says not completed, metal particles found |

The expected answers are in `data/ground_truth.json`.

## Folder layout

```
fleet-readiness/
  agents/            5 agent definitions (yaml)
  tools/             3 Python tools (check_spare_parts, assess_readiness, escalate_to_human)
  knowledge_bases/   fleet_maintenance_kb.yaml
  data/              synthetic manuals, records, parts stock, ground_truth.json
  config/model.yaml  the one place that names the LLM
  scripts/           deploy, run, evaluate, switch model, regenerate data
  eval/              raw traces and results of evaluation runs
  models/            reserved for the client's custom model (phase 2)
```

## Setup (once)

Needs Python 3.11 or 3.12 and a watsonx Orchestrate instance (this project used a TechZone tenant).

```bash
cd fleet-readiness
python3.11 -m venv .venv
./.venv/bin/pip install ibm-watsonx-orchestrate
```

Connect to your instance. Get the instance URL and API key from the Orchestrate UI
(profile menu, Settings, API details). Never commit the key or paste it into chat.

```bash
./.venv/bin/orchestrate env add -n wesee -u <your-instance-url>
./.venv/bin/orchestrate env activate wesee      # prompts for the API key
```

**The login token expires after a few minutes.** If any command prints
`token ... missing or expired`, run `orchestrate env activate wesee` again and retry.

## Deploy

Imports everything in the right order (tools, knowledge base, four agents, supervisor):

```bash
bash scripts/deploy_all.sh
```

The knowledge base indexes the documents asynchronously. Check it is ready before you test:

```bash
./.venv/bin/orchestrate knowledge-bases list      # fleet_maintenance_kb should be "ready"
```

## Try it yourself

### Option A: Orchestrate chat UI (shows the hand-offs)

Open your instance in the browser, choose the agent `fleet_readiness_supervisor`, and send:

```
Submit a fleet readiness request for asset A3.
```

Expand the reasoning/trace in the chat to see the hand-offs and tool calls. Try `A1` to `A5`.

### Option B: command line

```bash
./.venv/bin/python scripts/run_workflow.py A3        # full trace saved to eval/raw_A3.txt, report printed
./.venv/bin/python scripts/ask_agent.py readiness_agent "Assess readiness for asset A5."   # one agent only
```

Each run takes about 30 to 60 seconds. The scripts print `ELAPSED: <seconds>`.

## Demo script (about 5 minutes)

Run each as `Submit a fleet readiness request for asset <ID>.` to `fleet_readiness_supervisor`.

1. **A1, the clean case.** Expect `DECISION: READY`, no maintenance items, no shortages.
2. **A3, overdue plus shortage.** Expect `NOT_READY`, `MAN-A3-4.3` overdue, and a shortage line for
   `PART-MRG-0210` (required 2, on hand 1). Point out the source ID at the end of every line.
3. **A4, conditional.** Expect `CONDITIONAL`: the filter is due soon and `PART-ENG-0101` is out of stock.
4. **A5, conflicting evidence.** Expect `DECISION: ESCALATED - HUMAN REVIEW REQUIRED`, both records
   `REC-A5-006` and `REC-A5-007` quoted, ticket `ESC-A5-51951A`, and no ready / not-ready verdict.
5. **Show the trace** for any run: `maintenance_agent` (searches `fleet_maintenance_kb`), then
   `logistics_agent` (`check_spare_parts`), `readiness_agent` (`assess_readiness`, and
   `escalate_to_human` for A5), then `reporting_agent`.

## Evaluate

Scores the four metrics against `data/ground_truth.json`: completion time, correctness (status,
maintenance items, shortages), traceable statements, and correct escalation. It also checks the
four hand-offs appear in the trace.

```bash
./.venv/bin/python scripts/evaluate.py --runs 2 --retry --tag gptoss
```

Results go to `eval/results_<tag>.md` and `.json`; raw traces to `eval/raw_<asset>_<run>.txt`.
Useful flags: `--assets A3 A5`, `--runs 5`, `--score-only` (re-score saved traces without calling
the tenant). The script stops with a message if the login token has expired.

Latest result with `groq/openai/gpt-oss-120b` (10 runs, 2 per asset, first attempts):

| Metric | Result |
|---|---|
| Report produced / status / items / shortages correct | 10/10 each |
| Correct escalation (A5 escalated 2/2) | 10/10 |
| Traceable statements | 100% (45 statements) |
| Completion time | mean 33 s, max 39 s |

Caveats:

- "Traceable" means every cited ID exists in the data. It does not prove the ID supports the claim.
- 2 runs per asset is a small sample. An earlier run before a supervisor fix scored 16/20, with
  failures from a tenant HTTP 500 and from the supervisor echoing intermediate text instead of the
  report. Run `--runs 5` for a firmer figure.

## Switch the model (for example to the client's GPU-hosted model)

The model name lives in one file. Agent logic does not change.

1. Edit `config/model.yaml`: `llm: <model-name>`.
2. Write it into all agents: `./.venv/bin/python scripts/apply_model.py`
3. Re-import: `bash scripts/deploy_all.sh`
4. Re-run the evaluation with a new tag: `./.venv/bin/python scripts/evaluate.py --runs 2 --tag newmodel`

List the models your tenant has: `./.venv/bin/orchestrate models list`. The model must support tool
calling. To register a self-hosted OpenAI-compatible model first, see the ADK page "Managing custom
LLMs with the AI gateway" (`orchestrate models import`). The tenant must be able to reach the endpoint.

## Regenerate the synthetic data

```bash
./.venv/bin/python scripts/generate_data.py
```

It rewrites `data/` and the data copies inside `tools/`, and asserts the computed results match the
intended scenarios. After changing data, re-run `bash scripts/deploy_all.sh` (the knowledge base and
tools carry copies of the data).

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `token ... missing or expired` | Run `orchestrate env activate wesee` again |
| Agent import says a collaborator or knowledge base is missing | Import in order: tools, knowledge base, collaborators, supervisor (`deploy_all.sh` does this) |
| Maintenance agent says no evidence found | Knowledge base still indexing; wait until `knowledge-bases list` shows `ready` |
| `orchestrate chat ask` never returns | It loops when stdin is not interactive; use `scripts/run_workflow.py` / `ask_agent.py` instead |
| Occasional `I have encountered an error. Please try again.` or HTTP 500 | Tenant-side; run again |
| Report is the raw pasted blocks, not the report layout | Intermittent supervisor slip; run again. The evaluation counts these as failures |

## Not done

- The optional agentic workflow with a User Activity pause-and-resume for the escalation. Escalation
  is currently a tool that returns a ticket; the ticket is not stored anywhere.
- Onboarding the client's GPU-hosted model (needs their endpoint details).
- Production authentication, real data, and any front end beyond the Orchestrate chat.
