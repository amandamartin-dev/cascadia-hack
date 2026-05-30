#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "config" / "sage-assistant.json"
DEFAULT_PROMPT = ROOT / "docs" / "sage-system-prompt.md"
DEFAULT_OUTPUT = ROOT / "build" / "sage-assistant-created.json"


def main() -> int:
    parser = argparse.ArgumentParser(description="Create or update the Sage Vapi assistant.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--prompt", type=Path, default=DEFAULT_PROMPT)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--assistant-id", default=os.environ.get("SAGE_ASSISTANT_ID"))
    parser.add_argument("--update", action="store_true", help="PATCH an existing assistant instead of creating.")
    parser.add_argument("--dry-run", action="store_true", help="Render payload without calling Vapi.")
    args = parser.parse_args()

    payload = render_payload(args.config, args.prompt)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"rendered payload: {args.out}")

    if args.dry_run:
        return 0

    api_key = required_env("VAPI_API_KEY")
    base_url = os.environ.get("VAPI_BASE_URL", "https://api.vapi.ai").rstrip("/")

    if args.update:
        if not args.assistant_id:
            print("Set SAGE_ASSISTANT_ID or pass --assistant-id to update.", file=sys.stderr)
            return 2
        method = "PATCH"
        url = f"{base_url}/assistant/{args.assistant_id}"
    else:
        method = "POST"
        url = f"{base_url}/assistant"

    response = request_json(method, url, api_key, payload)
    args.out.write_text(json.dumps(response, indent=2), encoding="utf-8")
    print(f"{'updated' if args.update else 'created'} assistant: {response.get('id')}")
    print(f"saved response: {args.out}")
    return 0


def render_payload(config_path: Path, prompt_path: Path) -> dict[str, Any]:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    prompt = prompt_path.read_text(encoding="utf-8").strip()
    tool_id = required_env("SAGE_TOOL_ID")

    rendered = replace_placeholders(
        config,
        {
            "SAGE_SYSTEM_PROMPT": prompt,
            "SAGE_TOOL_ID": tool_id,
        },
    )

    return rendered


def replace_placeholders(value: Any, replacements: dict[str, str]) -> Any:
    if isinstance(value, str):
        for key, replacement in replacements.items():
            value = value.replace(f"{{{{{key}}}}}", replacement)
        return value
    if isinstance(value, list):
        return [replace_placeholders(item, replacements) for item in value]
    if isinstance(value, dict):
        return {key: replace_placeholders(item, replacements) for key, item in value.items()}
    return value


def request_json(method: str, url: str, api_key: str, payload: dict[str, Any]) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method=method,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "sage-cascadia-hack/1.0",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Vapi request failed: HTTP {exc.code} {detail}") from exc


def required_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Set {name} before running this script.")
    return value


if __name__ == "__main__":
    raise SystemExit(main())
