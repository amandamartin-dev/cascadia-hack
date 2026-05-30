#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def main() -> int:
    parser = argparse.ArgumentParser(description="Merge Apify dataset JSON files, deduping by URL.")
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    merged: dict[str, dict[str, Any]] = {}
    fallback_index = 0
    for path in args.inputs:
        data = json.loads(path.read_text(encoding="utf-8"))
        for item in data:
            if not isinstance(item, dict):
                continue
            key = str(item.get("url") or item.get("loadedUrl") or item.get("sourceUrl") or fallback_index)
            fallback_index += 1
            merged[key] = item

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(list(merged.values()), indent=2), encoding="utf-8")
    print(f"wrote {len(merged)} merged items to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

