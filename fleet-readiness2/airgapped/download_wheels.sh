#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WHEELHOUSE_DIR="${SCRIPT_DIR}/wheelhouse"

echo "=========================================================="
echo " 1. Downloading Wheels for Airgapped Watsonx Orchestrate"
echo "=========================================================="

mkdir -p "${WHEELHOUSE_DIR}"

# Ensure pip and wheel are up to date
python3 -m pip install --upgrade pip wheel

# Install and build wheels for the ADK and all dependencies
echo "► Downloading wheel files into ${WHEELHOUSE_DIR}..."
python3 -m pip wheel ibm-watsonx-orchestrate fastapi uvicorn pydantic -w "${WHEELHOUSE_DIR}"

echo "=========================================================="
echo "✓ Successfully downloaded $(ls -1 ${WHEELHOUSE_DIR}/*.whl | wc -l | tr -d ' ') wheel packages!"
echo "  Location: ${WHEELHOUSE_DIR}"
echo "=========================================================="
