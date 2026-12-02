#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "${SCRIPT_DIR}")"
REQ_FILE="${SCRIPT_DIR}/requirements_airgapped.txt"

echo "=========================================================="
echo " Importing Tools & Agents into Airgapped Orchestrate"
echo "=========================================================="

# 1. Import Python Tools with local PyPI index
echo "► 1. Importing Python Tools pointing to local PyPI registry..."
orchestrate tools import -k python \
    -f "${ROOT_DIR}/wxo_tools.py" \
    -r "${REQ_FILE}"

# 2. Import Sub-Agents
echo "► 2. Importing Sub-Agents..."
orchestrate agents import -f "${ROOT_DIR}/agents/agent1_telemetry.yaml"
orchestrate agents import -f "${ROOT_DIR}/agents/agent2_manuals.yaml"
orchestrate agents import -f "${ROOT_DIR}/agents/agent3_logistics.yaml"

# 3. Import Supervisor Agent
echo "► 3. Importing Supervisor Agent..."
orchestrate agents import -f "${ROOT_DIR}/agents/supervisor.yaml"

echo "=========================================================="
echo "✓ Airgapped Import Complete!"
echo "  Run: orchestrate chat start"
echo "=========================================================="
