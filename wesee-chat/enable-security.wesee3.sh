#!/usr/bin/env bash
# Same as enable-security.sh, but for the wesee3 instance (account e4ccf8d9...).
# Uploads jwt.key.pub (your CLIENT public key) and gets IBM's public key.
#
# Needs: curl, jq, and an IBM Cloud API key that has admin access to the Orchestrate instance.
# Usage:  WXO_API_KEY=<your-api-key> ./enable-security.sh
#         WXO_API_KEY=<your-api-key> ACTION=disable ./enable-security.sh   # anonymous access instead
set -euo pipefail

: "${WXO_API_KEY:?Set WXO_API_KEY to your IBM Cloud API key}"
ACTION="${ACTION:-enable}"
CLIENT_PUB="${CLIENT_PUB:-jwt.key.pub}"

# From your embed script: crn ...:a/<account>:<INSTANCE_ID>::
INSTANCE_ID="c23a4360-cf86-43d5-bd73-ed7640acb8c9"
API_BASE="https://api.ca-tor.watson-orchestrate.cloud.ibm.com/instances/${INSTANCE_ID}/v1/embed/secure"
IAM_URL="https://iam.cloud.ibm.com"

TOKEN="$(curl --fail -sS -X POST "${IAM_URL}/identity/token" \
  -H 'Content-Type: application/x-www-form-urlencoded' \
  --data-urlencode 'grant_type=urn:ibm:params:oauth:grant-type:apikey' \
  --data-urlencode "apikey=${WXO_API_KEY}" | jq -r .access_token)"
[[ -n "$TOKEN" && "$TOKEN" != "null" ]] || { echo "Failed to get IAM token"; exit 1; }

if [[ "$ACTION" == "disable" ]]; then
  curl --fail -sS -X POST "${API_BASE}/config" \
    -H "Authorization: Bearer ${TOKEN}" -H 'Content-Type: application/json' \
    --data '{"is_security_enabled": false}' | jq .
  echo "Security disabled (anonymous access)."
  exit 0
fi

[[ -s "$CLIENT_PUB" ]] || { echo "$CLIENT_PUB not found. Create it first (see server.js header)."; exit 1; }

mkdir -p keys
curl --fail -sS -X POST "${API_BASE}/generate-key-pair" \
  -H "Authorization: Bearer ${TOKEN}" | jq -r '.public_key' > keys/ibmPublic.wesee3.key.pub
[[ -s keys/ibmPublic.wesee3.key.pub ]] || { echo "Failed to get IBM public key"; exit 1; }

PAYLOAD="$(jq -n \
  --rawfile ibm keys/ibmPublic.wesee3.key.pub \
  --rawfile client "$CLIENT_PUB" \
  '{public_key: $ibm, client_public_key: $client, is_security_enabled: true}')"

curl --fail -sS -X POST "${API_BASE}/config" \
  -H "Authorization: Bearer ${TOKEN}" -H 'Content-Type: application/json' \
  --data "$PAYLOAD" | jq .
echo "Security enabled with your client public key."
