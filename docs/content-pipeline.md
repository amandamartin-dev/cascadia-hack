# Content Pipeline

## Source Policy

Include:

- `docs.vapi.ai`, excluding API reference and changelog pages.
- Vapi playbook content.
- Vapi SDK, MCP, and skills repositories, README and Markdown files only.

Exclude:

- Community/forum content.
- Raw code files.
- API reference pages with large parameter tables.
- Changelogs.

## Apify

Use `apify/website-content-crawler`.

The starter config in `config/apify-website-content-crawler.json` is tuned for `docs.vapi.ai` and verified against the actor input schema shape current during setup:

- `includeUrlGlobs` and `excludeUrlGlobs` use `{ "glob": "..." }` entries.
- `proxyConfiguration` is present because the actor schema requires it.
- `saveMarkdown` is enabled, because the cleaner prefers the `markdown` field.
- `useLlmsTxt` is enabled so markdown and `/llms.txt` discovery can help when present.

For GitHub repos, start with the rendered README or Markdown pages, not raw source code pages. Keep a separate run for GitHub so a bad glob cannot pollute the docs corpus.

Candidate public Vapi repos to include after confirming scope:

- `https://github.com/VapiAI/client-sdk-web`
- `https://github.com/VapiAI/client-sdk-python`
- `https://github.com/VapiAI/server-sdk-typescript`
- `https://github.com/VapiAI/server-sdk-python`
- `https://github.com/VapiAI/mcp-server`
- `https://github.com/VapiAI/skills`

Run from the repo:

```bash
python3 scripts/run_apify_crawl.py --wait
```

This starts the actor with `config/apify-website-content-crawler.json`, waits for completion, and writes the dataset to `data/raw/apify-dataset.json`.

For the public Vapi Voice Agent Playbook, use the separate config:

```bash
python3 scripts/run_apify_crawl.py \
  --config config/apify-vapi-playbook-crawler.json \
  --out data/raw/apify-playbook.json \
  --wait
```

## Cleaning

Run:

```bash
python3 scripts/clean_apify_dataset.py data/raw/apify-dataset.json --out data/cleaned
```

The cleaner:

- drops excluded URLs before writing files;
- strips fenced code blocks, inline code markup, Markdown tables, images, nav/footer phrases, and HTML wrappers;
- chunks by first through third-level headings;
- writes one `.txt` file per coherent concept;
- names chunks from heading and page title so Box Search has useful filenames;
- writes `manifest.json` with file, title, heading, source URL, and character count.

## Upload

Run:

```bash
python3 scripts/upload_cleaned_to_box.py data/cleaned/chunks --folder-id "$BOX_FOLDER_ID"
```

For smoke tests, upload a tiny subset first:

```bash
python3 scripts/upload_cleaned_to_box.py data/cleaned/chunks --folder-id "$BOX_FOLDER_ID" --limit 10
```

## Retrieval Validation

Run five end-to-end Box retrieval calls:

```bash
python3 scripts/test_box_search_latency.py "How do I configure a transcriber?"
```

The script reports total, search, and download latency. The hackathon target is max under `1500 ms`.
