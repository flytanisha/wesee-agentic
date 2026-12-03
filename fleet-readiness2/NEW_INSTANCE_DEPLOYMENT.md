# Deploying the Fleet Readiness agents to a new watsonx Orchestrate instance

This guide covers only the watsonx Orchestrate side. The watsonx.data tables (`fleet_catalog.fleet.*`) are assumed
to exist and be reachable. Everything below is automated by [`deploy_to_orchestrate.sh`](deploy_to_orchestrate.sh);
the manual commands are listed so each step can be run or debugged on its own.

## What gets deployed

| Object | Name | Source |
|---|---|---|
| Connection (key_value) | `watsonx_data` | created by the script from `.env` |
| Tools (Python package) | `wxo_tools.py` tools, with `data/` and `manuals/` bundled | [`wxo_tools.py`](wxo_tools.py) |
| Knowledge base | `fleet_technical_manuals_kb` | [`knowledge_base_manuals.yaml`](knowledge_base_manuals.yaml) |
| Sub-agent | `fleet_telemetry_agent` | [`agents/agent1_telemetry.yaml`](agents/agent1_telemetry.yaml) |
| Sub-agent | `technical_manuals_rag_agent` | [`agents/agent2_manuals.yaml`](agents/agent2_manuals.yaml) |
| Sub-agent | `logistics_and_execution_agent` | [`agents/agent3_logistics.yaml`](agents/agent3_logistics.yaml) |
| Supervisor | `fleet_supervisor_agent` | [`agents/supervisor.yaml`](agents/supervisor.yaml) |

Order matters: connection, then tools, then knowledge base, then sub-agents, then supervisor.

## 1. Prerequisites

- Access to the new Orchestrate instance and an Orchestrate API key for it.
- The new instance's API URL: `https://api.<region>.watson-orchestrate.cloud.ibm.com/instances/<instance-id>`
  (Orchestrate UI, Settings, API details).
- The watsonx.data Presto connection values (host, port, username, API key, catalog, schema).
- Python 3.11+.

## 2. Install the CLI

Run from the repo root:

```bash
python3 -m venv fleet-readiness2/.venv
fleet-readiness2/.venv/bin/pip install -r fleet-readiness2/requirements-local.txt
source fleet-readiness2/.venv/bin/activate
orchestrate --version
```

## 3. Create `fleet-readiness2/.env`

The file is git-ignored, so it does not exist in a fresh clone. The deploy script reads it to build the connection.

```
WXD_HOST=<presto host>
WXD_PORT=443
WXD_USERNAME=<username>
WXD_API_KEY=<api key>
WXD_CATALOG=fleet_catalog
WXD_SCHEMA=fleet
```

`WXD_HOST`, `WXD_USERNAME` and `WXD_API_KEY` are required; the script stops if any is missing.
`WXD_PORT`, `WXD_CATALOG` and `WXD_SCHEMA` default to `443`, `fleet_catalog` and `fleet`.

## 4. Point the script at the new instance

In [`deploy_to_orchestrate.sh`](deploy_to_orchestrate.sh) (line 17), replace the environment name and URL:

```bash
orchestrate env add -n <newenv> -u "https://api.<region>.watson-orchestrate.cloud.ibm.com/instances/<new-instance-id>" --type ibm_iam --activate || true
```

The script currently uses `-n wesee2` and the old instance ID. Leaving them unchanged deploys to the old instance.

## 5. Log in and deploy

```bash
orchestrate env activate <newenv> --api-key <orchestrate-api-key>
bash fleet-readiness2/deploy_to_orchestrate.sh
```

If the script's `env add --activate` step prompts for an API key, enter the same one.

## 6. What the script runs

### 6.1 Connection to watsonx.data

The tools read their credentials from a `key_value` connection with app id `watsonx_data`
(declared in [`wxo_tools.py`](wxo_tools.py) as `WXD_APP_ID`). It is configured for both `draft` and `live`:

```bash
orchestrate connections add -a watsonx_data
for ENV in draft live; do
  orchestrate connections configure -a watsonx_data --env $ENV --kind key_value --type team
  orchestrate connections set-credentials -a watsonx_data --env $ENV \
    -e host=$WXD_HOST -e port=$WXD_PORT -e username=$WXD_USERNAME -e api_key=$WXD_API_KEY \
    -e catalog=$WXD_CATALOG -e schema=$WXD_SCHEMA
done
```

### 6.2 Tools

The script stages only `wxo_tools.py`, `data/*.csv`, `manuals/` and `requirements.txt` in a temporary folder
named `fleet-readiness2`, so `.venv/`, `airgapped/` and the docs are never uploaded. Then, from the parent
of that folder:

```bash
orchestrate tools import -k python \
  -p fleet-readiness2 \
  -f fleet-readiness2/wxo_tools.py \
  -r fleet-readiness2/requirements.txt \
  -a watsonx_data
```

[`requirements.txt`](requirements.txt) contains only `presto-python-client==0.8.4`.

### 6.3 Knowledge base

Import it before the agents, because `technical_manuals_rag_agent` references it:

```bash
orchestrate knowledge-bases import -f knowledge_base_manuals.yaml
```

It indexes the five SOP files under `manuals/` (engine, hydraulic, transmission, brake, electrical and fuel).

### 6.4 Agents

Sub-agents first, then the supervisor, which lists them as collaborators:

```bash
orchestrate agents import -f agents/agent1_telemetry.yaml
orchestrate agents import -f agents/agent2_manuals.yaml
orchestrate agents import -f agents/agent3_logistics.yaml
orchestrate agents import -f agents/supervisor.yaml
```

## 7. Verify

```bash
orchestrate connections list
orchestrate tools list
orchestrate knowledge-bases list
orchestrate agents list
orchestrate chat start
```

In the chat, select `fleet_supervisor_agent` and try:

- `List all vehicles`
- `Assess the readiness of V-12`
- `Show inventory of all parts`

Approving a work order modifies the watsonx.data tables. Run `python3 fleet-readiness2/reset_data.py` afterwards to
restore the demo state.

## 8. Things to check on the new instance

| Item | Check | Fix |
|---|---|---|
| LLM | All four agent YAMLs use `llm: groq/openai/gpt-oss-120b`. Run `orchestrate models list`. | If unavailable, change the `llm:` line in each YAML and re-import the agents. |
| Network | The tool runtime must reach the watsonx.data Presto host over HTTPS. | Open the route or allowlist the host. |
| Connection not found at runtime | Tools fail with missing connection keys. | Re-run section 6.1 for both `draft` and `live`, and confirm the tools were imported with `-a watsonx_data`. |
| Knowledge base import fails | Agent import complains that `fleet_technical_manuals_kb` is missing. | Run section 6.3 before section 6.4. |
| Re-deploying | Tools, agents and the KB are replaced on re-import; `connections add` errors on an existing connection and is ignored by `|| true`. | Safe to re-run the whole script. |
| On-prem or air-gapped instance | Python dependencies are installed from a local registry. | See [`SETUP_GUIDE.md`](SETUP_GUIDE.md) and [`airgapped/AIRGAPPED_DEPLOYMENT_GUIDE.md`](airgapped/AIRGAPPED_DEPLOYMENT_GUIDE.md). |

## 9. Removing the deployment

```bash
orchestrate agents remove -n fleet_supervisor_agent -k native
orchestrate agents remove -n fleet_telemetry_agent -k native
orchestrate agents remove -n technical_manuals_rag_agent -k native
orchestrate agents remove -n logistics_and_execution_agent -k native
orchestrate knowledge-bases remove -n fleet_technical_manuals_kb
orchestrate connections remove -a watsonx_data
```

Remove the tools with `orchestrate tools list` followed by `orchestrate tools remove -n <tool name>` for each
tool from `wxo_tools.py`.
