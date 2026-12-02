# Airgapped & On-Prem Deployment Guide for Watsonx Orchestrate

This guide outlines how to deploy the **Fleet Readiness Multi-Agent Solution** in an **isolated / airgapped on-premise environment** (without direct internet access to PyPI or public Docker Hub).

---

## Architecture Overview

```
[ Connected Jumpbox (Internet) ]
       │
       ▼ (1. Download Wheels & Images)
  wheelhouse/ (*.whl) + Docker Images
       │
       ▼ (2. Transfer via USB/SCP/Tar)
[ On-Prem Airgapped Target Machine ]
 ├── 1. Local Docker Registry (Port 5000)
 ├── 2. Local PyPI Server (Port 8080)
 └── 3. Watsonx Orchestrate Local Instance
         ├── Reads wheels from http://localhost:8080/simple
         └── Imports wxo_tools.py & Agent YAMLs
```

---

## Phase 1: On the Internet-Connected Machine (Preparation)

### Step 1.1: Download All Python Wheels
Run the download script to collect all required `.whl` files for the ADK and dependencies:
```bash
chmod +x fleet-readiness2/airgapped/download_wheels.sh
./fleet-readiness2/airgapped/download_wheels.sh
```
This downloads all packages into `fleet-readiness2/airgapped/wheelhouse/`.

### Step 1.2: Pull and Save Docker Registry Image (Optional)
```bash
docker pull registry:2
docker save registry:2 -o registry-image.tar
```

### Step 1.3: Bundle for Transfer
Archive the `fleet-readiness2` folder:
```bash
tar -czvf fleet-readiness2-airgap.tar.gz fleet-readiness2/
```
Transfer `fleet-readiness2-airgap.tar.gz` and `registry-image.tar` to your on-premise airgapped machine via your approved transfer mechanism.

---

## Phase 2: On the Airgapped Target Machine

### Step 2.1: Extract the Package
```bash
tar -xzvf fleet-readiness2-airgap.tar.gz
cd fleet-readiness2/airgapped
```

### Step 2.2: Load Docker Registry & Start Local Registries
```bash
# If using offline Docker registry image
docker load -i ../../registry-image.tar || true

# Start local PyPI and Docker registries
chmod +x start_local_registry.sh import_airgapped.sh
./start_local_registry.sh
```
This starts:
- **Local PyPI Server:** `http://<your-machine-ip>:8080/simple/`
- **Local Docker Registry:** `http://<your-machine-ip>:5000/`

### Step 2.3: Configure `requirements_airgapped.txt`
Verify `fleet-readiness2/airgapped/requirements_airgapped.txt`:
```
--index-url http://localhost:8080/simple/
--trusted-host localhost
--trusted-host 127.0.0.1
ibm-watsonx-orchestrate
fastapi
uvicorn
pydantic
```
*(If Watsonx Orchestrate runs on a different node or in a pod, replace `localhost` with your host IP).*

### Step 2.4: Import Tools & Agents in Orchestrate
Run the airgapped import script:
```bash
./import_airgapped.sh
```
This executes:
```bash
orchestrate tools import -k python \
    -f ../wxo_tools.py \
    -r requirements_airgapped.txt

orchestrate agents import -f ../agents/agent1_telemetry.yaml
orchestrate agents import -f ../agents/agent2_manuals.yaml
orchestrate agents import -f ../agents/agent3_logistics.yaml
orchestrate agents import -f ../agents/supervisor.yaml
```

### Step 2.5: Test the Airgapped System
```bash
orchestrate chat start
```
Prompt:
> *"Assess readiness and propose maintenance actions for Vehicle V-12."*
