#!/usr/bin/env bash
# Import every component into the ACTIVE watsonx Orchestrate environment, in dependency order:
#   tools -> knowledge base -> collaborator agents -> supervisor
# Run from the fleet-readiness folder:  bash scripts/deploy_all.sh
# Needs a fresh login first:            ./.venv/bin/orchestrate env activate <env-name>
set -euo pipefail
cd "$(dirname "$0")/.."
O=./.venv/bin/orchestrate

echo "== 1/4 tools"
$O tools import -k python -p tools/check_spare_parts -f tools/check_spare_parts/spare_parts_tool.py -r tools/check_spare_parts/requirements.txt
$O tools import -k python -p tools/assess_readiness  -f tools/assess_readiness/readiness_tool.py   -r tools/assess_readiness/requirements.txt
$O tools import -k python -p tools/escalate_to_human -f tools/escalate_to_human/escalation_tool.py -r tools/escalate_to_human/requirements.txt

# echo "== 2/4 knowledge base (must exist before maintenance_agent)"
# $O knowledge-bases import -f knowledge_bases/fleet_maintenance_kb.yaml

echo "== 3/4 collaborator agents"
for a in maintenance_agent logistics_agent readiness_agent reporting_agent; do
  $O agents import -f "agents/${a}.agent.yaml"
done

echo "== 4/4 supervisor (needs the four collaborators)"
$O agents import -f agents/fleet_readiness_supervisor.agent.yaml

echo "Done. Open the Orchestrate chat, pick fleet_readiness_supervisor, and send:"
echo "  Submit a fleet readiness request for asset A3."
