# WESEE Chat – Setup

Embeds the watsonx Orchestrate agent in a simple WESEE page.

| File | Purpose |
|---|---|
| `index.html` | Standalone WESEE demo page (loads `chat-embed.js`) |
| `chat-embed.js` | The chat script and settings. Shared by every page that shows the chat |
| `server.js` | Signs a JWT at `/createJWT` and serves the demo page and the Indian Navy mirror |
| `enable-security.sh` | Registers your public key with Orchestrate (one time) |

## Why this is needed

Embedded chat security is on by default but not configured. Until keys are configured, the chat shows an authentication error.

## Steps

### 1. Create your key pair

```bash
cd wesee-chat
openssl genrsa -out jwt.key 4096
openssl rsa -in jwt.key -pubout -out jwt.key.pub
```

`jwt.key` is private. Never commit it or expose it to the browser.

### 2. Register the public key with Orchestrate

There is no UI screen for this. Use the script, which calls the Orchestrate API.

1. Create an IBM Cloud API key in the same account as the Orchestrate instance (IBM Cloud console → Manage → Access (IAM) → API keys). The user needs admin access to the instance.
2. Run:
   ```bash
   WXO_API_KEY=<your-api-key> ./enable-security.sh
   ```
   This uploads `jwt.key.pub` and saves IBM's public key to `keys/ibmPublic.key.pub`.

Requires `curl` and `jq`.

Anonymous alternative (no login, anyone who can reach the page can use the agent):

```bash
WXO_API_KEY=<your-api-key> ACTION=disable ./enable-security.sh
```

### 3. Set the agent environment ID

Generate the embed script and copy `agentEnvironmentId` into `AGENT_ENVIRONMENT_ID` near the top of `chat-embed.js`:

```bash
orchestrate channels webchat embed --agent-name=<agent> --env live
```

### 4. Run the page

```bash
npm init -y && npm install express jsonwebtoken
node server.js
```

Open http://localhost:5555 (WESEE demo page) or http://localhost:5555/indiannavy.gov.in/index.html (Indian Navy mirror).

Open the pages through this server, not by double-clicking the file. The chat calls `/createJWT`, which only exists when the page is served by `server.js`.

## Adding the chat to another page

Add one line before `</body>`:

```html
<script src="/chat-embed.js"></script>
```

The page must be served by `server.js`. For the Indian Navy mirror, `indiannavy-mirror/indiannavy.gov.in/index.html` already has this line. `server.js` serves only `index.html`, `chat-embed.js`, `/createJWT` and the `indiannavy-mirror/` folder, so `jwt.key` is not downloadable.

Use only `wesee-chat/jwt.key` and `wesee-chat/enable-security.sh`. Don't create a second key pair elsewhere, because Orchestrate accepts only one client key per instance.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `curl: (56) ... 530` at the token step | Old IAM host. The script uses `https://iam.cloud.ibm.com` now. |
| 401/403 from Orchestrate | API key is from a different account or lacks admin access |
| `jwt.key.pub not found` | Do step 1 first |
| Authentication error in chat | Registered key doesn't match `jwt.key`, empty or wrong `agentEnvironmentId`, or Draft/Live mismatch. See the diagnosis below. |
| Chat doesn't load | Check the browser console and Network tab for the failing request |

### Diagnosing "authentication error" (key mismatch)

This is the order of checks that found and fixed a real case where the chat worked earlier and then stopped. Run everything from `wesee-chat/`. Replace `<INSTANCE_ID>` and the region host with the values from your `crn` and `HOST_URL`.

**Setup for the checks: get an IAM token and set the API base**

```bash
export WXO_API_KEY=<your-api-key>
B=https://api.ca-tor.watson-orchestrate.cloud.ibm.com/instances/<INSTANCE_ID>
T=$(curl -sS -X POST https://iam.cloud.ibm.com/identity/token \
  -H 'Content-Type: application/x-www-form-urlencoded' \
  --data-urlencode 'grant_type=urn:ibm:params:oauth:grant-type:apikey' \
  --data-urlencode "apikey=$WXO_API_KEY" | jq -r .access_token)
```

**Check 1: is the token server working?**

```bash
curl -sS -o /dev/null -w "%{http_code}\n" http://localhost:5555/createJWT
```

Expected: `200`. Also confirm the token decodes to an RS256 header and has `iat` and `exp` claims. This rules out the page and the server.

**Check 2: is security configured in Orchestrate?**

```bash
curl -sS $B/v1/embed/secure/config -H "Authorization: Bearer $T" \
  | jq '{is_security_enabled, has_public_key: (.public_key != ""), has_client_public_key: (.client_public_key != "")}'
```

Expected: all three `true`. This only shows that *a* client key is registered. It does not show that it is *your* key. In the case below this check looked fine, which is why it didn't find the problem.

**Check 3: is `agentEnvironmentId` set and correct?**

```bash
curl -sS $B/v1/orchestrate/agents/<AGENT_ID> -H "Authorization: Bearer $T" \
  | jq '.environments'
```

This lists the `draft` and `live` environment IDs. Use the `live` ID in `AGENT_ENVIRONMENT_ID` in `index.html`. An empty value gives an authentication error even when the keys are right. Draft usually has `current_version: null`, so don't use it unless you deployed to it.

**Check 4: does the registered client key match your `jwt.key`? (the real cause)**

Download the registered client key and compare fingerprints with your local key pair:

```bash
curl -sS $B/v1/embed/secure/config -H "Authorization: Bearer $T" | jq -r .client_public_key > /tmp/reg_client.pub

echo -n "registered: "; openssl rsa -pubin -in /tmp/reg_client.pub -outform DER | shasum | cut -c1-12
echo -n "jwt.key.pub: "; openssl rsa -pubin -in jwt.key.pub -outform DER | shasum | cut -c1-12
echo -n "jwt.key:     "; openssl rsa -in jwt.key -pubout -outform DER | shasum | cut -c1-12
```

- `jwt.key` and `jwt.key.pub` must match each other. A mismatch means the files are from different runs.
- `registered` must match both. If it doesn't, Orchestrate rejects every token the server signs.

In the real case: `jwt.key` and `jwt.key.pub` were `780a39fa34be`, but the registered key was `99e0c97fc112`. Both were 4096-bit RSA keys, so the sizes looked fine. Only the fingerprints showed the difference.

Confirm it by verifying a real token against the registered key:

```bash
TOK=$(curl -sS http://localhost:5555/createJWT)
node -e "const j=require('jsonwebtoken'),fs=require('fs');try{j.verify(process.argv[1],fs.readFileSync('/tmp/reg_client.pub'),{algorithms:['RS256']});console.log('OK')}catch(e){console.log('VERIFY FAIL',e.message)}" "$TOK"
```

`VERIFY FAIL invalid signature` means Orchestrate cannot validate your tokens.

**Why it happened**

The registered key was a different key pair from the local `jwt.key`. The exact cause was not recorded in this case. The likely one is a second run of a registration tool that generated its own key pair, for example IBM's `wxO-embed-chat-security-tool.sh` with "generate a new key pair". That registers a new key and leaves your `jwt.key` unmatched. Any later registration with a different public key has the same effect, which fits "it worked earlier, then stopped".

**Fix**

Re-register your own public key. This overwrites whatever key is registered, so make sure nothing else on the instance depends on it first:

```bash
WXO_API_KEY=<your-api-key> ./enable-security.sh
```

Then run Check 4 again. The fingerprints should match and the token should verify with `OK`. Hard-refresh the page (Cmd+Shift+R) and reopen the chat.

**Avoid repeating it**

- Use only `enable-security.sh` from this folder to register keys.
- If you must use IBM's tool, choose option 1 ("use an existing public key") and give it `jwt.key.pub`.
- Don't regenerate `jwt.key` without running `enable-security.sh` again afterwards.

## Air-gapped / on-prem

- The default setup uses IBM Cloud (`ca-tor`). Browsers must reach `HOST_URL`, so it won't work without internet.
- For an on-prem (CPD) Orchestrate, set `HOST_URL` to your internal URL and remove `deploymentPlatform` and `crn` from `chat-embed.js`.
- `enable-security.sh` targets IBM Cloud. On-prem needs a different token flow and URL format, so adapt it first.
- Run `server.js` inside your network so the private key never leaves it.

## Chat icon and window size

The chat icon appears at the bottom right after a delay. Clicking it opens a larger floating window. Change these at the top of the script in `index.html`:

- `LAUNCHER_DELAY_SEC`: seconds before the icon appears (default 3)
- `CHAT_WIDTH_PX` and `CHAT_HEIGHT_PX`: window size when open (default 700 x 800, capped to the browser window)
