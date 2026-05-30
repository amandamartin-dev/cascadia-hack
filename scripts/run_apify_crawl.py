#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


APIFY_API_BASE = "https://api.apify.com/v2"


def main() -> int:
    parser = argparse.ArgumentParser(description="Start or fetch an Apify Website Content Crawler run.")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("config/apify-website-content-crawler.json"),
        help="Actor input JSON.",
    )
    parser.add_argument("--actor-id", default=os.environ.get("APIFY_ACTOR_ID", "apify/website-content-crawler"))
    parser.add_argument("--run-id", help="Existing run ID to fetch instead of starting a new run.")
    parser.add_argument("--wait", action="store_true", help="Wait for the run to finish.")
    parser.add_argument("--timeout", type=int, default=1800, help="Max seconds to wait.")
    parser.add_argument("--max-pages", type=int, help="Override maxCrawlPages for smoke tests.")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("data/raw/apify-dataset.json"),
        help="Where to write dataset JSON after a successful run.",
    )
    args = parser.parse_args()

    token = os.environ.get("APIFY_TOKEN")
    if not token:
        print("Set APIFY_TOKEN before running this script.", file=sys.stderr)
        return 2

    if args.run_id:
        run = get_run(token, args.run_id)
    else:
        actor_input = json.loads(args.config.read_text(encoding="utf-8"))
        if args.max_pages:
            actor_input["maxCrawlPages"] = args.max_pages
        run = start_run(token, args.actor_id, actor_input)
        print(f"started Apify run {run['id']} status={run.get('status')}", flush=True)

    if args.wait:
        run = wait_for_run(token, run["id"], args.timeout)

    status = run.get("status")
    dataset_id = run.get("defaultDatasetId")
    print(f"run {run['id']} status={status} dataset={dataset_id}", flush=True)

    if status == "SUCCEEDED" and dataset_id:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        items = get_dataset_items(token, dataset_id)
        args.out.write_text(json.dumps(items, indent=2), encoding="utf-8")
        print(f"wrote {len(items)} dataset items to {args.out}", flush=True)
    elif dataset_id:
        print(f"dataset available later with run id {run['id']}", flush=True)

    return 0 if status in {"SUCCEEDED", "RUNNING", "READY"} else 1


def start_run(token: str, actor_id: str, actor_input: dict[str, Any]) -> dict[str, Any]:
    quoted_actor_id = urllib.parse.quote(actor_id, safe="")
    url = f"{APIFY_API_BASE}/acts/{quoted_actor_id}/runs?token={urllib.parse.quote(token)}"
    return request_json(url, method="POST", body=actor_input)


def get_run(token: str, run_id: str) -> dict[str, Any]:
    url = f"{APIFY_API_BASE}/actor-runs/{urllib.parse.quote(run_id)}?token={urllib.parse.quote(token)}"
    data = request_json(url)
    if isinstance(data, dict):
        return data
    raise RuntimeError("Expected Apify run response to be a JSON object.")


def wait_for_run(token: str, run_id: str, timeout: int) -> dict[str, Any]:
    deadline = time.time() + timeout
    while True:
        run = get_run(token, run_id)
        status = run.get("status")
        print(f"status={status}", flush=True)
        if status in {"SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"}:
            return run
        if time.time() > deadline:
            raise TimeoutError(f"Apify run {run_id} did not finish within {timeout} seconds.")
        time.sleep(15)


def get_dataset_items(token: str, dataset_id: str) -> list[dict[str, Any]]:
    url = (
        f"{APIFY_API_BASE}/datasets/{urllib.parse.quote(dataset_id)}/items"
        f"?token={urllib.parse.quote(token)}&format=json&clean=true"
    )
    data = request_json(url)
    if isinstance(data, list):
        return data
    raise RuntimeError("Expected dataset items response to be a JSON array.")


def request_json(url: str, method: str = "GET", body: dict[str, Any] | None = None) -> dict[str, Any] | list[Any]:
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Apify request failed: HTTP {exc.code} {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Apify request failed: {exc.reason}") from exc

    if isinstance(payload, dict) and "data" in payload:
        return payload["data"]
    return payload


if __name__ == "__main__":
    raise SystemExit(main())
