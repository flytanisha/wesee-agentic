# Manual setup guide: local PyPI registry for watsonx Orchestrate (air-gapped OpenShift)

Audience: an engineer with `oc` cluster-admin (or admin on one namespace) and a jumpbox with internet access.
Based on IBM's guide: <https://developer.watson-orchestrate.ibm.com/environment/air_gap_environment>

Every command below was run against the Vodafone cluster (Software Hub / `wo` 5.4.0, OpenShift 4.20) unless
a step says **not verified**.

---

## 0. How it works

```
 Jumpbox (internet)                     OpenShift cluster (air-gapped)
 ------------------                     --------------------------------------------
 pip download wheels   --- transfer --> oc exec tar -> PVC pypi-local-data
 gen_index.py (PEP 503 index)                              |
                                          Deployment pypi-local (static HTTP, port 8080)
                                                           |
                                          Service pypi-local.artifactory.svc.cluster.local
                                                           |
                       Tools Runtime Manager (ibm-watsonx) runs `uv pip install` using the
                       tool's requirements.txt  --extra-index-url http://pypi-local...:8080/simple/
```

Key facts from IBM's doc and from testing:
- Python tool dependencies are installed **server-side when the tool is deployed**, by the Tools Runtime
  Manager (TRM) inside the cluster. The registry must be reachable **from the cluster**, not just from your laptop.
- If a tool's `requirements.txt` contains `--index-url`, `--extra-index-url` or `-i`, Orchestrate drops public
  PyPI for that tool. Every package (including all transitive dependencies) must therefore be in the registry.
- The registry here is a plain static PEP 503 site (`/simple/<pkg>/index.html` plus the wheel files). It needs no
  extra software, so no new image has to be pulled. It reuses the `tools-runtime` image that is already on the cluster.

---

## 1. Prerequisites

| Need | How to check |
|---|---|
| `oc` logged in with rights to create a PVC, Deployment and Service in one namespace | `oc whoami`, `oc auth can-i create deployment -n artifactory` |
| A storage class for a small PVC (5 Gi) | `oc get sc` (Vodafone: `ocs-storagecluster-ceph-rbd`) |
| A namespace for the registry | `oc get ns artifactory` (create it if absent: `oc create ns artifactory`) |
| Jumpbox with internet, `python3` 3.9+ and `pip` | `python3 -m pip --version` |
| The `tools-runtime` image already on the cluster (no external pull needed) | step 4.1 |

The cluster is air-gapped (only `cp.icr.io` is reachable), so you cannot pull Artifactory, Nexus or any
public image. That is why this guide serves the files from an image already present.

---

## 2. Decide which versions to mirror

### 2.1 Software Hub version, then ADK version

```bash
oc get wo -A          # column VERSION, e.g. 5.4.0
```

IBM's compatibility matrix (<https://developer.watson-orchestrate.ibm.com/environment/onprem_compatibility>):

| IBM Software Hub | ADK version | Air-gapped |
|---|---|---|
| 5.3.1 Patch 5 | 2.10.x | Supported |
| **5.4.0** | **2.11.x** | Supported |
| 5.4.2 | 2.13.x | Supported |
| 5.4.4 | 2.16.x | Supported |

Vodafone is on 5.4.0, so the registry carries `ibm-watsonx-orchestrate==2.11.0`.

### 2.2 Python version and CPU architecture of the tool runtime

The wheels must match the runtime, not your laptop (an Apple Silicon Mac downloads the wrong wheels by default).

```bash
oc -n artifactory exec deploy/pypiserver -- sh -c 'python3 --version; uname -m'
```

Vodafone result: `Python 3.12.15`, `x86_64`. The download flags in step 3 are for exactly this.

### 2.3 Check for a package allowlist

```bash
oc -n ibm-watsonx logs deploy/wo-tools-runtime-manager --tail=3000 | grep -i allowlist
```

Vodafone shows `skipping validation as tenant package validation is turned off`, so nothing blocks packages.

---

## 3. On the jumpbox: build the wheel set and index

All files are in this folder (`local_registry/`).

### 3.1 List the top-level packages

Edit [`requirements.txt`](requirements.txt). Pin versions. Current contents: ADK 2.11.0, `langchain-core~=1.4.0`
(the ADK pins this), `langgraph`, `langchain-openai`, `fastapi`, `uvicorn`, `requests`, `httpx`, `pydantic`,
`python-dotenv`, `PyYAML`, `numpy`, `pandas`.

When the client sends their agent's `requirements.txt`, add its pins here too.

### 3.2 Download wheels for Python 3.12 on Linux x86_64 (with all transitive dependencies)

```bash
cd local_registry
rm -rf wheels && mkdir wheels
python3 -m pip download -r requirements.txt --dest wheels \
  --only-binary=:all: \
  --python-version 3.12 --implementation cp \
  --platform manylinux2014_x86_64 --platform manylinux_2_17_x86_64 \
  --platform manylinux_2_28_x86_64 --platform manylinux_2_34_x86_64
ls wheels | wc -l          # Vodafone: 72 wheels, about 75 MB
```

Why these flags: `--only-binary=:all:` means no source builds (no compiler on the cluster), and the platform
flags pin the download to the runtime found in step 2.2. If a dependency has no compatible wheel, `pip download`
fails here. That is intended, so fix it before going further (pick another version or find a wheel).

### 3.3 Build the PEP 503 index

```bash
python3 gen_index.py
# 72 projects, 72 files -> local_registry/site
```

Result: `site/simple/<package>/index.html` (one per project, each link carries a `#sha256=` hash) and
`site/packages/*.whl`. Names are normalised (`ibm_watsonx_orchestrate` becomes `ibm-watsonx-orchestrate`).

### 3.4 Optional: record the pins

`requirements.lock` lists everything that ends up in the index (one `name==version` per line).

### 3.5 Test the index on the jumpbox before touching the cluster

```bash
cd site && python3 -m http.server 18080 &
python3 -m venv /tmp/idx-test
/tmp/idx-test/bin/pip download --no-deps -d /tmp/idx-out \
  --index-url http://127.0.0.1:18080/simple/ --trusted-host 127.0.0.1 \
  --only-binary=:all: --python-version 3.12 --implementation cp --platform manylinux2014_x86_64 \
  ibm-watsonx-orchestrate==2.11.0
kill %1
```

---

## 4. On OpenShift: deploy the registry

Manifest: [`openshift/pypi-local.yaml`](openshift/pypi-local.yaml) creates a PVC, a Deployment and a Service,
all named `pypi-local` in namespace `artifactory`.

### 4.1 Find an image that is already on the cluster

```bash
oc -n artifactory get deploy pypiserver -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'
# or the TRM image:
oc -n ibm-watsonx get deploy wo-tools-runtime-manager -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'
```

Vodafone uses `cp.icr.io/cp/watsonx-orchestrate/tools-runtime@sha256:0607664b88f6c309c1cd26d5ef67d6ff419d7304bd46b7c4c448e20309b10acb`
(Python 3.12.15, runs as user `appuser`, has `tar`, `sh`, `pip`). Put the digest you found in the manifest's `image:` field.
Use `imagePullPolicy: IfNotPresent` (already set) so the node does not try to pull from outside.

### 4.2 Review the manifest values

| Field | Vodafone value | Change if |
|---|---|---|
| `namespace` | `artifactory` | you use another namespace |
| `storageClassName` | `ocs-storagecluster-ceph-rbd` | your cluster's class differs (`oc get sc`) |
| PVC `storage` | `5Gi` | you mirror much more (the index plus wheels is about 76 MB now) |
| `image` | tools-runtime digest | step 4.1 |
| `runAsUser` / `fsGroup` | `1000` | see 4.4 |

The container runs `python3 -m http.server 8080 --bind $POD_IP --directory /data`. It binds to the pod IP rather than
all interfaces, has a read-only root filesystem, drops all capabilities and disallows privilege escalation.

### 4.3 Apply

```bash
oc apply --dry-run=server -f openshift/pypi-local.yaml     # validate against the cluster first
oc apply -f openshift/pypi-local.yaml
oc -n artifactory get pod -l app=pypi-local
```

The pod will show `Running` but **`0/1` Ready** at this point. That is expected: the readiness probe requests
`/simple/`, which is empty until step 5. You will see `Readiness probe failed: HTTP probe failed with statuscode: 404`.

### 4.4 If the pod is rejected or will not start

These are the exact errors seen at Vodafone and what fixed them.

| Symptom | Cause | Fix |
|---|---|---|
| `FailedCreate ... seccomp may not be set` | `seccompProfile: RuntimeDefault` is forbidden by the SCC the pod matches | Remove `seccompProfile` from the pod `securityContext` (already removed in the manifest) |
| `restricted-v2 ... runAsUser: must be in the ranges [1003160000, 1003169999]` and `fsGroup 1000 is not an allowed group` | Pod runs under `restricted-v2`, which only allows the namespace UID range | Either use the service account that has `anyuid` (Vodafone's default SA in `artifactory` resolved to `anyuid`), or set `runAsUser`/`fsGroup` to values inside the range from `oc get ns artifactory -o jsonpath='{.metadata.annotations.openshift\.io/sa\.scc\.uid-range}'` |
| `CreateContainerConfigError: container has runAsNonRoot and image has non-numeric user (appuser)` | The image's user is a name, so Kubernetes cannot prove it is non-root | Set a numeric `runAsUser` (the manifest sets `1000`) |

Check which SCC admitted the pod: `oc -n artifactory get pod -l app=pypi-local -o jsonpath='{.items[0].metadata.annotations.openshift\.io/scc}'`
(Vodafone: `anyuid`).

---

## 5. Load the packages into the PVC

From the `local_registry/` folder on a machine that has `oc` access and the generated `site/` folder:

```bash
tar czf - -C site . | oc -n artifactory exec -i deploy/pypi-local -- sh -c 'tar xzf - -C /data'
```

Expected output: `tar: .: Cannot change mode to rwxr-sr-x: Operation not permitted`, then
`command terminated with exit code 2`. This is **harmless**: tar cannot chmod the `/data` mount point, but every
file is extracted. Always verify:

```bash
oc -n artifactory exec deploy/pypi-local -- sh -c 'ls /data/packages | wc -l; ls /data/simple | wc -l; du -sh /data'
# Vodafone: 72 wheels, 73 entries in simple/ (72 projects plus index.html), 76M
```

Within about 5 seconds the pod turns `1/1 Ready`.

> If the jumpbox cannot reach the cluster directly, copy `site/` to a machine that can (the files total about 76 MB),
> or `oc cp` the folder instead. Verify checksums on both sides: `shasum -a 256 site/packages/*.whl`.

---

## 6. Verify from inside the cluster

The pod has a read-only root filesystem, so `pip` needs a temp directory on the PVC. Use a scratch folder and delete it afterwards.

### 6.1 Positive test: resolve and download real packages

```bash
oc -n artifactory exec deploy/pypi-local -- sh -c '
  mkdir -p /data/.scratch && export TMPDIR=/data/.scratch HOME=/data/.scratch
  pip install --dry-run --ignore-installed --disable-pip-version-check --no-input --no-cache-dir \
    --index-url http://pypi-local.artifactory.svc.cluster.local:8080/simple/ \
    --trusted-host pypi-local.artifactory.svc.cluster.local \
    ibm-watsonx-orchestrate==2.11.0 langgraph fastapi pandas langchain-openai 2>&1 | tail -3'
```

Expect `Would install ... ibm-watsonx-orchestrate-2.11.0 ... langgraph-1.2.24 ...` and the log lines
`Downloading http://pypi-local.artifactory.svc.cluster.local:8080/packages/...whl`.

### 6.2 Negative test: nothing falls back to public PyPI

```bash
oc -n artifactory exec deploy/pypi-local -- sh -c '
  export TMPDIR=/data/.scratch HOME=/data/.scratch
  pip download --no-deps -d /data/.scratch/x --disable-pip-version-check \
    --index-url http://pypi-local.artifactory.svc.cluster.local:8080/simple/ \
    --trusted-host pypi-local.artifactory.svc.cluster.local flask 2>&1 | tail -1'
# Expect: ERROR: No matching distribution found for flask
```

### 6.3 Clean up the scratch folder

```bash
oc -n artifactory exec deploy/pypi-local -- rm -rf /data/.scratch
oc -n artifactory exec deploy/pypi-local -- ls -A /data     # expect: lost+found packages simple
```

### 6.4 Reachability from the TRM namespace (optional)

At Vodafone, a TRM pod in `ibm-watsonx` got HTTP 200 from `http://pypiserver.artifactory.svc.cluster.local:8080/simple/`
(the pre-existing service). Network policies in `ibm-watsonx` did not block it, and `NO_PROXY` includes
`.svc.cluster.local`, so the cluster proxy is bypassed. If a TRM pod cannot reach your service, check
`oc -n ibm-watsonx get networkpolicy` and the TRM pod's `HTTP_PROXY`/`NO_PROXY` values.

---

## 7. Use the registry from Orchestrate

### 7.1 The `requirements.txt` header every Python tool needs

```
--extra-index-url http://pypi-local.artifactory.svc.cluster.local:8080/simple/
ibm-watsonx-orchestrate==2.11.0
langgraph==1.2.24
langchain-core==1.4.9
```

- The URL **must end in `/simple/`** (PEP 503).
- Pin every dependency. All of them (and their transitive dependencies) must be in the registry.
- After any change to `requirements.txt` or the registry, **re-import the tool** so Orchestrate builds a new
  dependency bundle and hash.
- For authentication (not used here), the IBM doc embeds credentials as `https://<user>:<token>@<host>/simple/`.

### 7.2 The ADK CLI version must match a version in the registry

When you run `orchestrate tools import ... -r requirements.txt`, the CLI adds `ibm-watsonx-orchestrate==<CLI version>`
to the tool's dependencies. If that exact version is not in the registry the deployment fails. This happened at Vodafone
with the 2.1.1 CLI:

```
hint: `ibm-watsonx-orchestrate` was found on http://pypi-local...:8080/simple/, but not at the requested version
(ibm-watsonx-orchestrate==2.1.1) ...   uv install failed with non-retryable error
```

Use a CLI that is in the registry. On the jumpbox or a workstation:

```bash
python3 -m venv ~/adk211 && ~/adk211/bin/pip install ibm-watsonx-orchestrate==2.11.0
```

(If the client's CLI is a different version, add that version's wheels to the registry instead; step 9.)

### 7.3 Activate the environment for an air-gapped cluster

```bash
orchestrate env activate <env-name> --username <cpd-user> --api-key <cpd-api-key> --registry skip --skip-version-check
```

`--registry skip` stops the CLI from appending its own default ADK registry dependency. `--skip-version-check`
avoids a public PyPI lookup. Use the cluster's ingress CA for TLS:
`export REQUESTS_CA_BUNDLE=/path/to/openshift-ingress-ca.pem WXO_CLIENT_VERIFY_REQUESTS=/path/to/openshift-ingress-ca.pem`.
CPD tokens expire; if `orchestrate tools list` says the token is missing or expired, activate again.

---

## 8. Prove it works with the sample tools and agent

Files are in [`sample_tool/`](sample_tool/). Their `requirements.txt` points at the registry and pins
`langgraph`, `langchain-core`, `pandas` and `numpy`.

```bash
cd local_registry/sample_tool
orchestrate tools import -k python -f usage_summary_tool.py  -r requirements.txt
orchestrate tools import -k python -f check_packages_tool.py -r requirements.txt
orchestrate agents import -f registry_test_agent.yaml
```

Watch the install in the TRM logs:

```bash
for p in $(oc -n ibm-watsonx get pods -o name | grep wo-tools-runtime-manager); do
  oc -n ibm-watsonx logs $p --since=5m | grep -E "uv install (succeeded|failed)|Extraction and install"
done
```

Success looks like `[TOOL_EVENT] uv install succeeded` and `Extraction and install completed`. The registry's
access log shows the packages being served:

```bash
oc -n artifactory logs deploy/pypi-local --since=5m | grep 'GET /packages/'
```

Then open `zz_registry_test_agent` in the Orchestrate UI and ask:

1. `Summarise my daily data usage in GB: 1.2, 0.8, 3.5, 2.1`

   ```
   LangGraph ran: parse (pandas+numpy) -> classify -> write (langchain PromptTemplate)
   Result: avg=1.9 GB, peak=3.5 GB, usage=NORMAL
   Packages from local registry: langgraph 1.2.24, langchain-core 1.4.9, pandas 3.1.2, numpy 2.5.5
   ```
2. `Are these packages installed: langgraph, langchain-core, pandas, numpy, flask`

   `flask` should be `MISSING` (not in the registry). A tool only sees what its own `requirements.txt` lists.

Verified at Vodafone: the first version of this check (`zz_registry_smoke_test`) returned
`registry-ok: HELLO | langgraph=1.2.24 langchain-core=1.4.9` in the Orchestrate preview. The three-line
output above was checked locally against the same wheels and imported, but its run in the UI was **not verified**.

Remove the test objects when done:

```bash
orchestrate agents remove -n zz_registry_test_agent -k native
orchestrate tools remove -n zz_usage_summary
orchestrate tools remove -n zz_check_packages
orchestrate tools remove -n zz_registry_smoke_test
```

---

## 9. Adding or updating packages later

1. Add or change pins in [`requirements.txt`](requirements.txt). (If a tool needs a package that is not listed, add it
   with its pin.) Always include the ADK version of any CLI that will import tools.
2. Re-run step 3.2 (`pip download`), then `python3 gen_index.py`.
3. Re-run the step 5 copy. It is safe to repeat: files with the same name are overwritten, new ones are added.
4. Re-run the step 6 checks, then re-import any tool whose `requirements.txt` changed.

The PVC is 5 Gi. To grow it: `oc -n artifactory patch pvc pypi-local-data -p '{"spec":{"resources":{"requests":{"storage":"10Gi"}}}}'`
(works only if the storage class allows expansion; **not verified**).

---

## 10. Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| Tool import works, tool fails on first run with `package not found` | A transitive dependency is missing from the registry | Read the TRM log for the name, add it, rebuild (step 9) |
| `uv install failed ... not at the requested version (ibm-watsonx-orchestrate==X)` | CLI version X is not in the registry | Step 7.2 |
| `pypi-local` pod `Running` but not Ready | `/data/simple/` is empty (nothing loaded yet) | Step 5 |
| Pod will not start | SCC, UID or image problems | Step 4.4 |
| `No usable temporary directory` when running `pip` in the registry pod | Read-only root filesystem | Set `TMPDIR`/`HOME` to a folder on `/data` (step 6) |
| Wheels install locally but fail in the cluster | Downloaded for the wrong platform or Python | Re-do step 3.2 with the flags from step 2.2 |
| `tar: ... Cannot change mode ... exit code 2` on copy | Cannot chmod the mount point | Harmless; verify counts (step 5) |
| `orchestrate` says token missing or expired | CPD token expiry | `orchestrate env activate ...` again |
| `oc` says `lookup api.ocp...: no such host` | VPN is down or DNS is not resolving | Reconnect the VPN |
| TLS errors reaching an external agent (`x509: certificate signed by unknown authority`) | A different issue: the RAG server's CA is not in the Orchestrate trust store | Not part of this registry; see the Vodafone email thread |

---

## 11. Security notes

- The index is served over **plain HTTP inside the cluster** and has no authentication. It is read-only static content
  with no upload endpoint, so nothing inside the cluster can modify it through the service. Anyone with `oc exec` rights
  on the pod can change the files.
- No route is created, so the registry is not exposed outside the cluster. (Sailendu's existing `pypiserver` has an
  edge-terminated HTTPS route; if you want one for `pypi-local`, create it explicitly and have users trust the cluster CA.)
- Every link in the index carries a `#sha256=` hash, so `pip`/`uv` verify each wheel on download.
- Only wheels from PyPI that you chose are mirrored. Review `requirements.lock` before copying anything to the cluster,
  and re-scan the pins for known vulnerabilities whenever you update them.

---

## 12. Removing the registry

```bash
oc delete -f openshift/pypi-local.yaml        # deletes the Deployment, Service AND the PVC (and all packages)
```

Tools that were already deployed keep their cached virtual environments, but new deployments and any change to
`requirements.txt` will fail until a registry is back.

---

## 13. Related files in this folder

| File | Purpose |
|---|---|
| `requirements.txt`, `requirements.lock` | What is mirrored (top-level and fully pinned) |
| `gen_index.py` | Builds the static PEP 503 index from `wheels/` |
| `openshift/pypi-local.yaml` | PVC, Deployment and Service |
| `sample_tool/` | Test tools and agent for step 8 |
| `build.sh`, `Containerfile`, `entrypoint.py`, `pypi-registry-1.0.0.tar` | Alternative: a `pypiserver`-based image. **Not deployed**: the cluster's internal image registry is `Removed`, so there is nowhere to push it. Use it only if a registry becomes available. |
