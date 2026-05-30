#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from sage_retrieval import retrieve


def main() -> int:
    parser = argparse.ArgumentParser(description="Run repeated Box corpus retrieval calls.")
    parser.add_argument("query", help="Question to search for.")
    parser.add_argument("--runs", type=int, default=5, help="Number of calls to make.")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    args = parser.parse_args()

    required = ["BOX_ACCESS_TOKEN", "BOX_SECRET"]
    if os.environ.get("BOX_SUBJECT_TYPE") == "user":
        required.append("BOX_SUBJECT_ID")
    else:
        required.append("BOX_ENTERPRISE_ID")
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        print(f"Set {', '.join(missing)} before running this test.", file=sys.stderr)
        return 2

    results = []
    for index in range(args.runs):
        result = retrieve(args.query)
        top_file = result.files[0]["name"] if result.files else "(none)"
        row = {
            "run": index + 1,
            "found": result.found,
            "total_ms": result.elapsed_ms,
            "search_ms": result.search_ms,
            "download_ms": result.download_ms,
            "top_file": top_file,
        }
        results.append(row)
        if not args.json:
            print(
                f"{row['run']}: total={row['total_ms']}ms "
                f"search={row['search_ms']}ms download={row['download_ms']}ms "
                f"found={row['found']} top={row['top_file']}"
            )

    totals = [row["total_ms"] for row in results]
    summary = {
        "query": args.query,
        "runs": args.runs,
        "min_ms": min(totals),
        "max_ms": max(totals),
        "median_ms": round(statistics.median(totals)),
        "target_under_1500ms": max(totals) < 1500,
        "results": results,
    }

    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(
            "summary: "
            f"min={summary['min_ms']}ms median={summary['median_ms']}ms "
            f"max={summary['max_ms']}ms target_under_1500ms={summary['target_under_1500ms']}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
