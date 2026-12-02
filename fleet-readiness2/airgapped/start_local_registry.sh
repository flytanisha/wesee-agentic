#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WHEELHOUSE_DIR="${SCRIPT_DIR}/wheelhouse"
LOCAL_IP=$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || hostname -I | awk '{print $1}' || echo "127.0.0.1")

echo "=========================================================="
echo " Starting Local Registries for Airgapped Environment"
echo " Detected Host IP: ${LOCAL_IP}"
echo "=========================================================="

# 1. Start Local Docker Container Registry (Port 5000)
if command -v docker &> /dev/null; then
    if [ ! "$(docker ps -q -f name=local-docker-registry)" ]; then
        if [ "$(docker ps -aq -f status=exited -f name=local-docker-registry)" ]; then
            echo "► Starting existing stopped Docker registry..."
            docker start local-docker-registry
        else
            echo "► Launching new Docker container registry on port 5000..."
            docker run -d -p 5000:5000 --restart=always --name local-docker-registry registry:2 || echo "Note: Docker registry couldn't start or already in use"
        fi
    else
        echo "✓ Local Docker registry is already running on port 5000."
    fi
else
    echo "⚠ Docker is not installed or running. Skipping container registry."
fi

# 2. Start Local PyPI Package Server (Port 8080)
echo "► Launching Local PyPI Server on port 8080..."
mkdir -p "${WHEELHOUSE_DIR}"

# Check if pypiserver is available, otherwise use Python standard module
if python3 -c "import pypiserver" 2>/dev/null; then
    pypiserver run -p 8080 -a . "${WHEELHOUSE_DIR}" &
    PYPI_PID=$!
else
    python3 -m pip install pypiserver 2>/dev/null || true
    if python3 -c "import pypiserver" 2>/dev/null; then
        pypiserver run -p 8080 -a . "${WHEELHOUSE_DIR}" &
        PYPI_PID=$!
    else
        # Fallback to python http server with simple directory index
        python3 -m http.server 8080 --directory "${WHEELHOUSE_DIR}" &
        PYPI_PID=$!
    fi
fi

echo "=========================================================="
echo "✓ Local Registries are active:"
echo "  • Docker Registry: http://${LOCAL_IP}:5000"
echo "  • PyPI Registry:   http://${LOCAL_IP}:8080/simple"
echo "  • Local PyPI PID:  ${PYPI_PID}"
echo "=========================================================="
