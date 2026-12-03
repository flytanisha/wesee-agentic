#!/bin/bash
# Registers the watsonx.data credentials in Orchestrate and imports the sample tool.
# Required env vars: WXD_HOST, WXD_USERNAME (ibmlhapikey_<user id>), WXD_API_KEY
# Optional:          WXD_PORT (default 443), WXD_CATALOG (default iceberg_data), WXD_SCHEMA (default fleet)
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -x "${SCRIPT_DIR}/../.venv/bin/orchestrate" ]; then
    export PATH="${SCRIPT_DIR}/../.venv/bin:${PATH}"
fi

: "${WXD_HOST:?set WXD_HOST}" "${WXD_USERNAME:?set WXD_USERNAME}" "${WXD_API_KEY:?set WXD_API_KEY}"

APP_ID=watsonx_data

# 1. Create the key_value connection and set credentials for both environments
orchestrate connections add -a "${APP_ID}" || true
for ENV in draft live; do
    orchestrate connections configure -a "${APP_ID}" --env "${ENV}" --kind key_value --type team
    orchestrate connections set-credentials -a "${APP_ID}" --env "${ENV}" \
        -e "host=${WXD_HOST}" \
        -e "port=${WXD_PORT:-443}" \
        -e "username=${WXD_USERNAME}" \
        -e "api_key=${WXD_API_KEY}" \
        -e "catalog=${WXD_CATALOG:-iceberg_data}" \
        -e "schema=${WXD_SCHEMA:-fleet}"
done

# 2. Import the tool bound to that connection
cd "${SCRIPT_DIR}"
orchestrate tools import -k python \
    -f wxd_sample_tool.py \
    -r requirements.txt \
    -a "${APP_ID}"

echo "Done. Test with: orchestrate tools list | grep wxd"
