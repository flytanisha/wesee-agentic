#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "${SCRIPT_DIR}")"

echo "=========================================================="
echo " Deploying Fleet Readiness Multi-Agent System to Orchestrate"
echo "=========================================================="

# 1. Activate Environment
echo "► 1. Activating Orchestrate environment 'wesee2'..."
orchestrate env add -n wesee2 -u "https://api.ca-tor.watson-orchestrate.cloud.ibm.com/instances/ad6ea57a-95e9-45e1-8364-33a1cc17d0f3" --type ibm_iam --activate || true
# 2. Import Python Tools as Multi-File Package (uploads data/ and manuals/)
echo "► 2. Importing Python Tools with data/ and manuals/ bundled (-p flag)..."
cd "${ROOT_DIR}"
orchestrate tools import -k python \
    -p fleet-readiness2 \
    -f fleet-readiness2/wxo_tools.py

# 3. Import Sub-Agents
echo "► 3. Importing Sub-Agents..."
orchestrate agents import -f fleet-readiness2/agents/agent1_telemetry.yaml
orchestrate agents import -f fleet-readiness2/agents/agent2_manuals.yaml
orchestrate agents import -f fleet-readiness2/agents/agent3_logistics.yaml

# 4. Import Supervisor Agent
echo "► 4. Importing Supervisor Agent..."
orchestrate agents import -f fleet-readiness2/agents/supervisor.yaml

echo "=========================================================="
echo " Deployment Complete! You can test now via:"
echo "   orchestrate chat start"
echo "=========================================================="
