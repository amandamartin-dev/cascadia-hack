# Cloudflare Worker Deployment

This is the no-credit-card hosting path for Sage's Vapi tool endpoint.

## What The Worker Does

The Worker receives Vapi tool-call webhooks, searches Box, downloads the best matching `.txt` chunk, and returns a Vapi-compatible `results` array.

It mirrors the Python retrieval behavior in `src/sage_retrieval.py`.

## Files

- `cloudflare-worker/src/worker.js`
- `cloudflare-worker/wrangler.toml`
- `cloudflare-worker/test-worker-locally.mjs`

## Local Test

From the repo root:

```bash
set -a; source .env; set +a
node cloudflare-worker/test-worker-locally.mjs "how do I configure transcriber fallback"
```

For repeated latency checks:

```bash
node cloudflare-worker/test-worker-latency.mjs "how do I configure transcriber fallback" 5
```

## Deploy With Wrangler

After you create a Cloudflare account, use Wrangler for repeat deploys instead of pasting code in the dashboard:

```bash
npx wrangler login
cd cloudflare-worker
npx wrangler secret put BOX_CLIENT_ID
npx wrangler secret put BOX_CLIENT_SECRET
npx wrangler secret put BOX_USER_ID
npx wrangler secret put BOX_CORPUS_FOLDER_ID
npx wrangler secret put VAPI_WEBHOOK_SECRET
npx wrangler deploy
```

Use normal vars in `wrangler.toml` for:

```toml
BOX_SEARCH_LIMIT = "3"
BOX_DOWNLOAD_TOP_N = "1"
BOX_SUBJECT_TYPE = "user"
```

For the POC, `VAPI_WEBHOOK_SECRET` is optional. If you set it, configure Vapi to send the same value via an `x-vapi-secret` header or `Authorization: Bearer ...`.

## Vapi Tool URL

After deploy, Wrangler prints a URL like:

```text
https://sage-vapi-knowledge.<your-subdomain>.workers.dev
```

Use that as the Vapi custom tool server URL.

This repo is currently configured for:

```text
https://cascadia-demo.amanda-martin.workers.dev
```

Once `npx wrangler login` is done, future Worker updates are just:

```bash
cd cloudflare-worker
npx wrangler deploy
```
