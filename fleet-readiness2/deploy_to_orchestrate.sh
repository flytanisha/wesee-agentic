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
orchestrate tools import -k python \
    -p fleet-readiness2 \
    -f fleet-readiness2/wxo_tools.py
cd "${SCRIPT_DIR}"

# 3. Import Sub-Agents
echo "► 3. Importing Sub-Agents..."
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
