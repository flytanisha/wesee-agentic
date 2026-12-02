# Fleet-Readiness Multi-Agent Workflow – Plan (watsonx Orchestrate)

## Top-Level Overview

**Goal:** A panel submits a readiness request for a seeded asset. Orchestrated agents (maintenance RAG, logistics spare-parts tool, readiness, reporting) produce a readiness report with source references. Workflow state, hand-offs and tool calls must be visible. A seeded conflicting-evidence case must be escalated to human review.

**Evaluated on:** end-to-end completion time; correctness vs ground truth (readiness status, maintenance items, spare-part shortages); traceable statements (%); correct escalation (yes/no).

**Environment:** watsonx Orchestrate instance provisioned on IBM TechZone, driven from the ADK CLI on your machine. No data exists, so all data is synthetic and generated as part of the work.

**Approach:**
- Native agents defined as YAML (`spec_version: v1`, `kind: native`) with `collaborators`, `tools`, `knowledge_base` (per ADK docs).
- Python tools for logistics, readiness rules and escalation. Deterministic logic lives in tools, not in LLM instructions.
- One supervisor agent routes to collaborators so hand-offs are visible in the chat trace.
- Escalation v1 = `escalate_to_human` Python tool. v2 (optional, only if time permits) = agentic workflow with a User Activity step.
- **Model is a single swappable setting.** Phase 1 uses a model already available in the tenant (Llama or Maverick-class if listed by `orchestrate models list`). Phase 2 onboards the client's GPU-hosted model. The model name lives in one config file and is applied to all agents by one script, so switching never means hand-editing each agent.

**Non-goals:** production auth, real data, UI beyond the Orchestrate chat, CI/CD.

**Agent/tool map**

| Component | Type | Purpose |
|---|---|---|
| `fleet_readiness_supervisor` | native agent (planner or react style) | Takes asset ID, orchestrates the sequence, enforces stop on escalation |
| `maintenance_agent` | native agent + knowledge base | RAG over manuals and maintenance records, returns cited findings |
| `logistics_agent` | native agent + tool | Calls `check_spare_parts` |
| `readiness_agent` | native agent + tool | Calls `assess_readiness` (deterministic rules), detects conflicts |
| `reporting_agent` | native agent | Builds the final report with source references |
| `escalate_to_human` | Python tool | Writes a review ticket, returns ticket ID |

## Proposed Project Layout (to be created)

```
fleet-readiness/
  config/          # model.yaml: the single place that names the LLM
  scripts/         # apply_model.py: writes the llm value into every agent yaml
  models/          # custom model spec yaml (phase 2)
  data/            # synthetic assets, manuals, records, parts, ground truth
  tools/           # python tools
  knowledge_bases/ # KB yaml
  agents/          # agent yaml
  eval/            # evaluation script and results
  README.md        # run instructions
```

## Sub-Tasks

### 1. Environment setup
- **Intent:** Connect the ADK CLI to the TechZone watsonx Orchestrate instance.
- **Expected Outcomes:** `orchestrate` CLI installed, TechZone environment added and active, a hello-world agent responds in chat.
- **Todo List:**
  1. Install the ADK (`pip install ibm-watsonx-orchestrate`) in a virtualenv.
  2. Take the instance URL and API key from the TechZone reservation. Keep them in a gitignored `.env` file or pass them via the CLI. Do not paste secrets into chat or commit them.
  3. Add and activate the environment (`orchestrate env add` / `orchestrate env activate`, per ADK docs for the TechZone/SaaS instance type).
  4. Pick the LLM identifier available in that tenant (`orchestrate models list`), preferring a Llama or Maverick-class model, and record it in `config/model.yaml`.
  5. Check which features the TechZone tenant supports (built-in knowledge base, agentic workflows) before sub-tasks 3 and 9.
- **Relevant Context:** ADK docs (getting started, environments). No code exists yet; repo only has `.bob/mcp.json`.
- **Progress note:** Done by Bob: `fleet-readiness/` folders, `.venv` (Python 3.11), ADK 2.19.1 installed, `.env.example`, `.gitignore`. Tenant models listed: `groq/openai/gpt-oss-120b` (default, tool-calling), `bedrock/openai.gpt-oss-120b-1:0`, `bedrock-mantle/google.gemma-4-31b`, `watsonx-orchestrate/frontier`. No Llama/Maverick present, so `config/model.yaml` is set to `groq/openai/gpt-oss-120b` for phase 1. Remaining: user confirms step 5 (knowledge-bases / feature check) and the hello-world chat test.
- **Step 5 result:** user ran `orchestrate agents list` and `orchestrate knowledge-bases list`; both work. Tenant has 3 default agents and no knowledge bases. KB accepts .txt/.csv/.pdf/.docx/.html (txt/csv/html max 5 MB), so manuals will be .txt and records .csv. Agentic workflow support not yet checked (only needed for optional sub-task 9).
- **Status:** [x] done

### 2. Synthetic data generation
- **Intent:** Create seeded data with known ground truth so correctness can be scored.
- **Expected Outcomes:** About 5 assets with manuals, maintenance records, parts inventory and a ground-truth file. At least one clean-ready, one not-ready with shortages, and one conflicting-evidence asset.
- **Todo List:**
  1. Define asset list and per-asset scenario (ready / not ready / parts shortage / conflict).
  2. Write manuals as text or PDF with stable section IDs (fixed, unique labels used for citations, plain ASCII only, e.g. `MAN-A1-4.2` = manual for asset A1, section 4.2) including service intervals and required parts.
  3. Write maintenance records (CSV or markdown) with record IDs (e.g. `REC-A1-007`) and dates.
  4. Write parts inventory (JSON or SQLite) with part IDs (e.g. `PART-HYD-0042`) and quantities.
  5. Seed the conflict: records say serviced/OK while the manual interval or an open defect says overdue.
  6. Write `ground_truth.json`: status, maintenance items, shortages, escalate yes/no per asset.
- **Relevant Context:** `data/` folder. IDs must be citable in reports (needed for traceable-statement metric).
- **Progress note:** Generated by `fleet-readiness/scripts/generate_data.py` (re-runnable; it asserts the computed results match the intended scenarios). Files: `data/manuals/MAN-A1..A5.txt`, `data/records/maintenance_records.csv`, `data/parts/parts_inventory.json`, `data/ground_truth.json`.
  - Scenarios: A1 READY. A2 NOT_READY (hydraulic pump inspection MAN-A2-4.2 overdue, no shortage). A3 NOT_READY (gearbox oil change MAN-A3-4.3 overdue AND shortage of PART-MRG-0210, needs 2, has 1). A4 CONDITIONAL (engine oil filter MAN-A4-4.1 due soon, PART-ENG-0101 out of stock). A5 conflict, escalate.
  - **Conflict design changed from the original plan:** A5 has two records for task MAN-A5-5.1 one day apart. REC-A5-006 says inspection completed and serviceable; REC-A5-007 says it was not completed and metal particles were found. Expected status is `NOT_DETERMINED` and escalate = yes. Manual vs record conflicts are not used.
  - **Rules contract for sub-task 5 (`assess_readiness`):** flight hours = last METER_READING. A task is overdue when hours since last closed MAINT_COMPLETED exceed the manual interval; due soon when 20 FH or fewer remain. Any OPEN record on a task with hours >= its last completion is a conflict. Conflict -> NOT_DETERMINED + escalate. Else any overdue -> NOT_READY; else a due-soon/overdue task whose part is short -> CONDITIONAL; else READY. Shortages are listed only for overdue or due-soon tasks. Minor open defects (A2, A3) do not affect readiness.
  - `ground_truth.json` also holds `valid_source_ids` per asset for the traceable-statement metric. The data is shared across assets (same part stock for all), so the parts check is per part ID, not per asset.
  - Run notes: use `./.venv/bin/python scripts/generate_data.py`. Evaluation date in the data is 2025-06-30.
- **Status:** [x] done

### 3. Knowledge base and maintenance agent (RAG)
- **Intent:** Provide cited, retrieval-grounded maintenance findings.
- **Expected Outcomes:** KB imported with manuals and records; `maintenance_agent` returns findings with source/section IDs for a given asset.
- **Todo List:**
  1. Write KB YAML (`kind: knowledge_base`, `documents: [...]`, `conversational_search_tool` with citations enabled and a reasonable "I don't know" message).
  2. Import with `orchestrate knowledge-bases import -f ...`. KB must be imported before the agent that references it.
  3. Write `maintenance_agent` YAML with `knowledge_base` and instructions: only report cited facts, include source IDs, state when evidence is missing.
  4. Test per asset in chat.
- **Relevant Context:** ADK "Creating knowledge bases" page; `citations_shown`, thresholds options.
- **Progress note:** Done. Files: `knowledge_bases/fleet_maintenance_kb.yaml` (imported into the active env `wesee`, status ready, 6 docs), `agents/maintenance_agent.agent.yaml` (style `react_core`, imported), `scripts/apply_model.py` (writes `config/model.yaml` llm into all `agents/*.agent.yaml`), `scripts/ask_agent.py` (one-shot test helper).
  - Tests with `python scripts/ask_agent.py maintenance_agent "Collect the maintenance evidence for asset A5."`: A2 and A1 returned correct hours, tasks and open items; A3 showed its minor defect with no false conflict; A5 initially missed the conflict (reported "none found"), so the instructions now contain a mechanical conflict rule (completed record plus OPEN record on the same task with hours >= the completed record's hours). After re-import A5 reports both REC-A5-006 and REC-A5-007 as CONFLICTING EVIDENCE.
  - Findings for later sub-tasks: (1) citations appear in mixed formats (`[REC-A5-008]` and a lenticular-bracket variant in some outputs), so the evaluation script must extract IDs with a regex on the ID pattern, not on the bracket style. (2) The LLM-only conflict detection can drift; the deterministic `assess_readiness` tool (sub-task 5) must independently detect conflicts and be the authority. (3) `orchestrate chat ask` loops on EOF when stdin is not interactive, so use `scripts/ask_agent.py`. (4) Wrong-asset leakage was not observed in tests; re-check in the end-to-end runs.
- **Status:** [x] done

### 4. Logistics tool and agent
- **Intent:** Check spare-part availability via a tool/API.
- **Expected Outcomes:** `check_spare_parts` returns required vs on-hand quantities and shortages with a source reference; `logistics_agent` uses it.
- **Todo List:**
  1. Implement `check_spare_parts(asset_id, part_numbers)` as a Python tool (`@tool`) reading the parts data. Optionally front with a tiny local API if an OpenAPI tool is wanted.
  2. Import tool, create `logistics_agent` YAML.
  3. Test shortage and no-shortage assets.
- **Relevant Context:** `tools/`, ADK Python tool docs (`orchestrate tools import -k python`).
- **Progress note:** Done. Files: `tools/check_spare_parts/spare_parts_tool.py` (+ `requirements.txt`, + `parts_inventory.json` copy written by `generate_data.py`), `agents/logistics_agent.agent.yaml`. Tool signature is `check_spare_parts(parts: List[PartRequest])` where each item is `{part_id, required_quantity}`; it takes parts, not an asset ID, because stock is shared across assets. It returns per-part `on_hand`, `shortage`, `status` (OK / SHORT / UNKNOWN_PART), plus `as_of` and `any_shortage`. Tested via the agent: shortage case, all-in-stock case and unknown part all match the inventory data.
  - **Lessons for later tools:** (1) The platform passes list items to the tool as plain dicts, not Pydantic objects, so every tool taking a list of objects must convert with `Model(**raw)`. (2) The tool file name must differ from its package folder name, otherwise import fails ("is not a package"). (3) Import tools with `-p <folder> -f <folder>/<file>.py -r <folder>/requirements.txt` so data files next to the tool are uploaded. (4) When a tool errored, the agent first fabricated results (UNKNOWN_PART, invented date); the instructions now say to reply `TOOL ERROR: ...` instead. Use `--include-reasoning` on `orchestrate chat ask` to see raw tool output when debugging. (5) The login token for env `wesee` expires after a short time; re-run `orchestrate env activate wesee` when commands report an expired token.
- **Status:** [x] done

### 5. Readiness agent and rules tool
- **Intent:** Deterministic readiness decision and conflict detection.
- **Expected Outcomes:** `assess_readiness` returns status (Ready / Not Ready / Conditional), blocking maintenance items, shortages, and a `conflict` flag with the contradicting source IDs.
- **Todo List:**
  1. Define rules (e.g. overdue item or critical shortage → Not Ready; maintenance evidence sources disagree → conflict).
  2. Implement as a Python tool taking structured outputs of the maintenance and logistics agents.
  3. Create `readiness_agent` YAML.
  4. Test against all seeded assets vs ground truth.
- **Relevant Context:** Rules in tools, not in LLM instructions (ADK guidance: encode governance gates in tools).
- **Progress note:** Done, with a design change from the original todo: `assess_readiness(asset_id)` takes ONLY an asset ID and reads the manual, records and inventory itself (copies shipped inside the tool package by `generate_data.py`), instead of taking the maintenance and logistics agents' output. Reason: the LLM can't pass it wrong or truncated data, so status and conflict detection are fully deterministic and reproducible. Files: `tools/assess_readiness/readiness_tool.py` (+ requirements.txt, + copied `manuals/`, `records/`, `parts/`), `agents/readiness_agent.agent.yaml`.
  - Output fields: `status` (READY / CONDITIONAL / NOT_READY / NOT_DETERMINED), `escalate`, `overdue_items`, `due_soon_items`, `shortages`, `conflicting_sources`, `conflict_description`, `tasks[]` with `source_ids`, `rules_source`, `flight_hours_source`, `inventory_as_of`.
  - Verification: local test of the tool against `ground_truth.json` for A1-A5 passed on status, overdue, due-soon, shortages, escalate and conflict sources. Then each asset was run through the deployed `readiness_agent`; all five matched (A1 READY, A2 NOT_READY, A3 NOT_READY with shortage, A4 CONDITIONAL, A5 NOT_DETERMINED + escalate with REC-A5-006/007).
  - Notes for sub-tasks 6-8: (1) `readiness_agent` prints `ESCALATE: YES` and the exact line `ESCALATION REQUIRED: ...` for A5; the supervisor must key off that. (2) Source IDs are plain, so the evaluation script can regex `(MAN|REC|PART)-[A-Z0-9]+-[0-9.]+` style IDs and check them against `valid_source_ids` in `ground_truth.json`. (3) Each agent call takes roughly 1-2 minutes in this tenant, which affects the "end-to-end completion time" metric; running the whole chain may take several minutes. (4) A3 expects both an overdue item and a shortage and gets NOT_READY (overdue wins over shortage), as designed.
- **Status:** [x] done

### 6. Escalation tool (v1)
- **Intent:** Meet the "conflicting evidence must be escalated" requirement.
- **Expected Outcomes:** `escalate_to_human` writes a ticket (file or table) with asset ID, conflicting sources and reason; returns ticket ID; supervisor stops and does not assert a readiness status.
- **Todo List:**
  1. Implement `escalate_to_human` Python tool.
  2. Add escalation behaviour to readiness/supervisor instructions: if `conflict` is true, call tool, then stop.
  3. Test the conflict asset.
- **Relevant Context:** `tools/`; optional v2 in sub-task 9.
- **Progress note:** Done. Files: `tools/escalate_to_human/escalation_tool.py` (+ requirements.txt), and `agents/readiness_agent.agent.yaml` now has both `assess_readiness` and `escalate_to_human`. Design: the readiness agent creates the ticket itself when `escalate` is true, so the supervisor in sub-task 7 does not need to call the tool; it only has to stop and report.
  - Tool: `escalate_to_human(asset_id, conflicting_sources[], reason)` returns `ticket_id`, `status` = PENDING_HUMAN_REVIEW, `created_utc`, `required_action`. The ticket ID is a hash of asset + sorted sources, e.g. `ESC-A5-51951A`, so the same conflict always gets the same ticket ID (repeatable evaluation). Marked `ToolPermission.ADMIN` because it creates a record. Tickets are returned, not persisted to a store (demo scope). If the panel wants a visible ticket list, add a write step later.
  - Verification on the deployed agent: A5 returns `TICKET: ESC-A5-51951A | PENDING_HUMAN_REVIEW`, both conflicting REC IDs, the final `ESCALATION REQUIRED` line, and no readiness verdict. A2 (clean NOT_READY) creates no ticket.
  - Issue found and fixed: the first version called `escalate_to_human` with empty arguments ("missing required parameters"); the instructions now list the three required parameters with an example and the agent passes them correctly. The agent also correctly wrote `TICKET: NOT CREATED - TOOL ERROR` instead of inventing a ticket, which is the behaviour we want from the instructions.
  - Note: output is sometimes flattened to a single paragraph (the line breaks are lost in the CLI view); content is still correct. For the report, sub-task 7 will own the formatting.
- **Status:** [x] done

### 7. Reporting agent and supervisor
- **Intent:** Orchestrate the end-to-end flow and produce the final report with source references.
- **Expected Outcomes:** Supervisor sequence: maintenance → logistics → readiness → (escalate or) reporting. Report lists status, maintenance items, shortages, and a source tag on every statement. Hand-offs and tool calls are visible in chat.
- **Todo List:**
  1. Create `reporting_agent` (instructions: every statement carries a source ID; no uncited claims; escalated cases report "Escalated – human review required").
  2. Create `fleet_readiness_supervisor` with the four collaborators and explicit step order. Consider `planner` style (supports structured output and traceable plans) vs `react`; pick by test results.
  3. Import all agents (collaborators first).
  4. Run end-to-end for every seeded asset and inspect trace.
- **Relevant Context:** ADK agent styles; collaborator descriptions drive routing, so write them carefully.
- **Progress note:** Done. Files: `agents/reporting_agent.agent.yaml`, `agents/fleet_readiness_supervisor.agent.yaml` (both `react_core`, imported), `scripts/run_workflow.py` (runs the supervisor for one asset, saves `eval/raw_<ID>.txt`, prints the final answer and elapsed time), `scripts/chatlib.py`. Order is fixed in the supervisor instructions: maintenance_agent → logistics_agent → readiness_agent → reporting_agent. The reporting agent takes status, items, shortages and escalation from the READINESS block only. Hand-offs and tool calls show in the `--include-reasoning` trace (`chat_with_collaborator_*`, `fleet_maintenance_kb`, `check_spare_parts`, `assess_readiness`).
  - End-to-end results through the supervisor, all matching ground truth: A1 READY (46 s), A2 NOT_READY (`MAN-A2-4.2`), A3 NOT_READY (`MAN-A3-4.3` overdue, `PART-MRG-0210` short, 63 s on the good run), A4 CONDITIONAL (`PART-ENG-0101` short), A5 ESCALATED (ticket `ESC-A5-51951A`, `REC-A5-006` vs `REC-A5-007`). Typical time 34-63 s.
  - Reliability issues seen (for sub-task 8 to measure, not hide): (1) A3 first failed because the supervisor skipped readiness_agent and wrote an error placeholder; fixed by the stricter supervisor instructions. (2) After that fix, one A3 run still returned the pasted MAINTENANCE/LOGISTICS/READINESS blocks instead of the reporting_agent layout, and one A1 run returned the platform message "I have encountered an error. Please try again." after 22 s. Both passed on retry. The harness should record these as failed runs and report a pass rate, and may use one automatic retry as a separate, labelled figure.
- **Status:** [x] done

### 8. Evaluation harness
- **Intent:** Measure the four stated metrics.
- **Expected Outcomes:** Script runs each seeded asset, records completion time, compares to `ground_truth.json`, computes traceable-statement % and escalation correctness; outputs a results table.
- **Todo List:**
  1. Script the invocation (ADK/API chat call or `orchestrate chat` equivalent for the local env).
  2. Parse report: status, items, shortages; compare with ground truth.
  3. Traceable % = statements with a valid source ID that exists in the data ÷ total statements.
  4. Escalation yes/no vs expected.
  5. Iterate on instructions where metrics fall short.
- **Relevant Context:** `eval/`, `data/ground_truth.json`.
- **Progress note:** Done. `scripts/evaluate.py` runs the supervisor per asset (`--runs N`, `--retry`, `--score-only`, `--tag`), parses the final report (independent of line breaks, normalises non-breaking hyphens), reads the trace for hand-offs and the `escalate_to_human` call, and writes `eval/results_<tag>.json` and `.md`. Raw traces are `eval/raw_<ID>_<run>.txt`.
  - **Final result, model `groq/openai/gpt-oss-120b`, 10 runs (2 per asset), first attempts only:** report produced 10/10, status correct 10/10, maintenance items 10/10, shortages 10/10, escalation correct 10/10 (conflict case A5 escalated 2/2), traceable statements 100% (45 statements), hand-offs visible 10/10, platform errors 0. Completion time mean 33.0 s, median 33.6 s, max 39.4 s. Results: `eval/results_gptoss.md`.
  - **Earlier run (archived in `eval/archive_run1/`, 20 traces, before the last supervisor fix):** 16/20 correct; failures were 1 platform HTTP 500, 2 runs where the supervisor pasted the intermediate blocks instead of the report, 1 run that stopped before reporting_agent. The supervisor instructions were tightened (no text between hand-offs, do not repeat the blocks) and the 10-run result above is after that fix.
  - Limits to state honestly: traceable % checks that a cited ID exists in the data, not that it semantically supports the claim. Only 2 runs per asset, so intermittent failures at a few percent can still appear; re-run with `--runs 5` for a firmer figure. The token for env `wesee` must be fresh (the script exits with a clear message if not).
- **Status:** [x] done

### 9. (Optional) Agentic workflow with User Activity escalation
- **Intent:** Replace the simple tool with an auditable pause-and-resume human review.
- **Expected Outcomes:** Workflow pauses at a User Activity step for the conflict case and resumes with the reviewer's decision.
- **Todo List:** Build a flow (Python flow builder) wrapping the escalation step; swap into the supervisor; retest conflict asset.
- **Relevant Context:** ADK agentic workflow docs ("Human-in-the-loop with structured task assignment").
- **Status:** [ ] pending (only if time permits)

### 10. Onboard the client's GPU-hosted model (phase 2)
- **Intent:** Switch from the tenant's built-in model to the best model on the client's GPUs, without editing agent logic.
- **Expected Outcomes:** The custom model is registered in Orchestrate, `config/model.yaml` points to it, `scripts/apply_model.py` re-imports all agents, and the evaluation harness re-runs so the two models can be compared.
- **Todo List:**
  1. Confirm how the client serves the model (e.g. vLLM or another OpenAI-compatible endpoint) and that it supports tool calling. The ADK docs say only models that support tool calling work, and virtual models are not validated for compatibility.
  2. Check network reachability from the TechZone tenant to the client's GPU endpoint.
  3. Register the model with `orchestrate models import` (or `models add`) using a connection for the API key and `provider_config.custom_host`. The docs list an `openai-oauth2-client-creds` provider type for OAuth-protected self-hosted endpoints.
  4. Change the model name in `config/model.yaml`, run `apply_model.py`, re-import agents.
  5. Re-run the evaluation (sub-task 8) and compare metrics against phase 1.
- **Relevant Context:** ADK docs "Managing custom LLMs with the AI gateway" (`llm/managing_llm`). Phase 1 model choice is made in sub-task 1.
- **Status:** [ ] pending

### 11. Demo script and README
- **Intent:** Make the demo repeatable.
- **Expected Outcomes:** README with setup/run commands, how to switch models, and a short demo script showing a ready asset, a shortage asset, and the escalated conflict case with visible trace.
- **Progress note:** Done. `fleet-readiness/README.md` (architecture, the five assets and expected results, setup, deploy, two ways to try it, 5-minute demo script, evaluate, switch model, regenerate data, troubleshooting, what is not done) and `scripts/deploy_all.sh` (imports tools, knowledge base, four agents, supervisor in order). The script passed `bash -n` but has NOT yet been run against the tenant (token expired); run it once to confirm.
- **Status:** [x] done

## Open Assumptions to Confirm
- Panel submits via the Orchestrate chat UI (no custom front end).
- Phase 1 LLM is whichever Llama or Maverick-class model your TechZone tenant lists; if neither is listed, the closest tool-calling model is used until phase 2.
- The client's GPU model is served through an OpenAI-compatible endpoint reachable from the tenant (to be confirmed).
- "LD + MT" in the use case table is treated as the mode label only and does not change the build.
