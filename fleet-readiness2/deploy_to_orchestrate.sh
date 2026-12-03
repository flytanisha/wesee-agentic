#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Use this project's own venv for the `orchestrate` CLI when present
if [ -x "${SCRIPT_DIR}/.venv/bin/orchestrate" ]; then
    export PATH="${SCRIPT_DIR}/.venv/bin:${PATH}"
fi

echo "=========================================================="
echo " Deploying Fleet Readiness Multi-Agent System to Orchestrate"
echo "=========================================================="

# 1. Activate Environment
echo "► 1. Activating Orchestrate environment 'wesee2'..."
orchestrate env add -n wesee2 -u "https://api.ca-tor.watson-orchestrate.cloud.ibm.com/instances/ad6ea57a-95e9-45e1-8364-33a1cc17d0f3" --type ibm_iam --activate || true

# 1b. watsonx.data connection (key_value) used by the tools. Values come from fleet-readiness2/.env (WXD_*).
if [ -f "${SCRIPT_DIR}/.env" ]; then
    set -a; . "${SCRIPT_DIR}/.env"; set +a
fi
: "${WXD_HOST:?set WXD_HOST in .env}" "${WXD_USERNAME:?set WXD_USERNAME in .env}" "${WXD_API_KEY:?set WXD_API_KEY in .env}"
WXD_APP_ID=watsonx_data
echo "► 1b. Creating connection '${WXD_APP_ID}' (draft + live)..."
orchestrate connections add -a "${WXD_APP_ID}" || true
for ENV in draft live; do
    orchestrate connections configure -a "${WXD_APP_ID}" --env "${ENV}" --kind key_value --type team
    orchestrate connections set-credentials -a "${WXD_APP_ID}" --env "${ENV}" \
        -e "host=${WXD_HOST}" \
        -e "port=${WXD_PORT:-443}" \
        -e "username=${WXD_USERNAME}" \
        -e "api_key=${WXD_API_KEY}" \
        -e "catalog=${WXD_CATALOG:-fleet_catalog}" \
        -e "schema=${WXD_SCHEMA:-fleet}"
done

# 2. Import Python Tools as Multi-File Package (uploads data/ and manuals/)
#    Only wxo_tools.py, data/ and manuals/ are staged, so .venv/, airgapped/, docs etc. are never uploaded.
echo "► 2. Importing Python Tools with data/ and manuals/ bundled (-p flag)..."
STAGE_PARENT="$(mktemp -d)"
trap 'rm -rf "${STAGE_PARENT}"' EXIT
STAGE="${STAGE_PARENT}/fleet-readiness2"
mkdir -p "${STAGE}/data"
cp "${SCRIPT_DIR}/wxo_tools.py" "${STAGE}/"
cp "${SCRIPT_DIR}"/data/*.csv "${STAGE}/data/"
cp -R "${SCRIPT_DIR}/manuals" "${STAGE}/manuals"
cd "${STAGE_PARENT}"
cp "${SCRIPT_DIR}/requirements.txt" "${STAGE}/"
orchestrate tools import -k python \
    -p fleet-readiness2 \
    -f fleet-readiness2/wxo_tools.py \
    -r fleet-readiness2/requirements.txt \
    -a "${WXD_APP_ID}"
cd "${SCRIPT_DIR}"

# 3. Import Knowledge Base (must exist before the agent that references it)
echo "► 3. Importing Technical Manuals Knowledge Base..."
orchestrate knowledge-bases import -f knowledge_base_manuals.yaml

# 3b. Import Sub-Agents
echo "► 3b. Importing Sub-Agents..."
orchestrate agents import -f agents/agent1_telemetry.yaml
orchestrate agents import -f agents/agent2_manuals.yaml
orchestrate agents import -f agents/agent3_logistics.yaml

# 4. Import Supervisor Agent
echo "► 4. Importing Supervisor Agent..."
orchestrate agents import -f agents/supervisor.yaml

echo "=========================================================="
echo " Deployment Complete! You can test now via:"
echo "   orchestrate chat start"
echo "=========================================================="
