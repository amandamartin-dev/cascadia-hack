# Sage

Sage is a hackathon voice agent for Vapi developers. Vapi handles the call and answer synthesis; a Cloudflare Worker receives tool calls, retrieves relevant source text from a curated Box corpus, and returns that text to Vapi.

## Flow

```text
Caller asks a Vapi question
→ Vapi calls the standalone search_vapi_knowledge tool
→ Cloudflare Worker searches Box
→ Worker returns relevant source text
→ Vapi synthesizes the spoken answer
```

## Content Pipeline

Clean Apify crawl output into Box-ready chunks:

```bash
python3 scripts/clean_apify_dataset.py data/raw/apify-dataset.json --out data/cleaned
```

Upload chunks to the Box corpus folder:

```bash
set -a; source .env; set +a
python3 scripts/upload_cleaned_to_box.py data/cleaned/chunks
```

Validate retrieval:

```bash
set -a; source .env; set +a
python3 scripts/test_box_search_latency.py "How do I configure a transcriber?"
```

## Environment

Use `.env.example` as the reference. Local scripts and Wrangler commands read values from your shell.

Box uses Client Credentials Grant with a managed-user subject:

- `BOX_ACCESS_TOKEN`: Box client ID, kept under the original local name from the first pass.
- `BOX_SECRET`: Box client secret.
- `BOX_SUBJECT_TYPE=user`
- `BOX_SUBJECT_ID`: numeric Box user ID for the Amanda demo account.
- `BOX_FOLDER_ID`: numeric Box folder ID for the Sage corpus.

The Cloudflare Worker accepts clearer secret aliases as well:

- `BOX_CLIENT_ID`
- `BOX_CLIENT_SECRET`
- `BOX_USER_ID`
- `BOX_CORPUS_FOLDER_ID`

## Key Files

- `cloudflare-worker/src/worker.js`: live Vapi tool endpoint.
- `cloudflare-worker/wrangler.toml`: Worker config.
- `config/sage-tool.json`: standalone Vapi tool definition.
- `config/sage-assistant.json`: Sage assistant definition.
- `docs/sage-system-prompt.md`: Sage prompt and guardrails.
- `docs/content-pipeline.md`: source policy and corpus build notes.
- `docs/cloudflare-worker-deploy.md`: Worker deployment notes.
- `src/sage_retrieval.py`: local Box retrieval implementation for validation and uploads.
- `scripts/clean_apify_dataset.py`: strips noisy Markdown and chunks by heading.
- `scripts/upload_cleaned_to_box.py`: uploads generated `.txt` chunks to Box.
- `scripts/test_box_search_latency.py`: runs repeated Box retrieval calls and prints timing.
- `scripts/deploy_sage_tool.py`: creates or updates the standalone Vapi tool.
- `scripts/deploy_sage_assistant.py`: creates or updates the Sage assistant.

## Cloudflare Worker

Local test:

```bash
set -a; source .env; set +a
node cloudflare-worker/test-worker-locally.mjs "how do I configure transcriber fallback"
```

Deploy:

```bash
cd cloudflare-worker
npx wrangler deploy
```

The current Worker URL is:

```text
https://cascadia-demo.amanda-martin.workers.dev
```

## Vapi Tool And Assistant

Update the standalone Vapi tool:

```bash
set -a; source .env; set +a
python3 scripts/deploy_sage_tool.py --update
```

Update the Sage assistant:

```bash
set -a; source .env; set +a
python3 scripts/deploy_sage_assistant.py --update
```
