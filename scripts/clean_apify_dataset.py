#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


EXCLUDED_URL_PARTS = (
    "/api-reference/",
    "/changelog",
    "/community",
    "/reference/",
    "/llms.txt",
    "/llms-full.txt",
)
MAX_CHARS = 3800
MIN_CHARS = 350


@dataclass(frozen=True)
class Chunk:
    title: str
    heading: str
    url: str
    text: str


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean Apify Website Content Crawler JSON into Box-ready txt chunks.")
    parser.add_argument("input", type=Path, help="Apify dataset export as JSON or JSONL.")
    parser.add_argument("--out", type=Path, default=Path("data/cleaned"), help="Output directory.")
    parser.add_argument("--max-chars", type=int, default=MAX_CHARS)
    parser.add_argument("--min-chars", type=int, default=MIN_CHARS)
    args = parser.parse_args()

    records = load_records(args.input)
    chunks_dir = args.out / "chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)

    manifest: list[dict[str, Any]] = []
    written = 0
    skipped = 0

    for record in records:
        url = str(record.get("url") or record.get("loadedUrl") or record.get("sourceUrl") or "")
        if should_exclude_url(url):
            skipped += 1
            continue

        title = clean_inline(str(record.get("title") or record.get("metadata", {}).get("title") or title_from_url(url)))
        raw = str(
            record.get("markdown")
            or record.get("text")
            or record.get("content")
            or record.get("pageContent")
            or ""
        )
        cleaned = clean_markdown(raw)
        if len(cleaned) < args.min_chars:
            skipped += 1
            continue

        for chunk in split_by_heading(title, url, cleaned, args.max_chars, args.min_chars):
            written += 1
            filename = unique_filename(chunks_dir, chunk, written)
            path = chunks_dir / filename
            path.write_text(format_chunk(chunk), encoding="utf-8")
            manifest.append(
                {
                    "file": str(path),
                    "title": chunk.title,
                    "heading": chunk.heading,
                    "url": chunk.url,
                    "chars": len(chunk.text),
                }
            )

    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"wrote {written} chunks to {chunks_dir}")
    print(f"skipped {skipped} records")
    print(f"manifest: {args.out / 'manifest.json'}")
    return 0


def load_records(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return []
    if path.suffix.lower() == ".jsonl":
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    data = json.loads(text)
    if isinstance(data, list):
        return [record for record in data if isinstance(record, dict)]
    if isinstance(data, dict) and isinstance(data.get("items"), list):
        return [record for record in data["items"] if isinstance(record, dict)]
    raise ValueError("Expected JSON array, JSONL, or object with an items array.")


def should_exclude_url(url: str) -> bool:
    lower = url.lower()
    return any(part in lower for part in EXCLUDED_URL_PARTS)


def clean_markdown(text: str) -> str:
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    text = re.sub(r"`[^`]+`", lambda match: match.group(0).strip("`"), text)
    text = re.sub(r"<(script|style|nav|footer|header|aside)\b.*?</\1>", " ", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)

    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            lines.append("")
            continue
        if is_table_line(stripped) or is_nav_noise(stripped):
            continue
        stripped = re.sub(r"!\[[^\]]*]\([^)]*\)", " ", stripped)
        stripped = re.sub(r"\[([^\]]+)]\(([^)]+)\)", r"\1", stripped)
        stripped = clean_inline(stripped)
        if stripped:
            lines.append(stripped)

    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_by_heading(title: str, url: str, text: str, max_chars: int, min_chars: int) -> list[Chunk]:
    sections: list[tuple[str, list[str]]] = []
    current_heading = title
    current_lines: list[str] = []

    for line in text.splitlines():
        heading_match = re.match(r"^(#{1,3})\s+(.+)$", line)
        if heading_match and current_lines:
            sections.append((current_heading, current_lines))
            current_heading = clean_inline(heading_match.group(2))
            current_lines = []
            continue
        if heading_match:
            current_heading = clean_inline(heading_match.group(2))
            continue
        current_lines.append(line)

    if current_lines:
        sections.append((current_heading, current_lines))

    chunks: list[Chunk] = []
    for heading, lines in sections:
        section_text = "\n".join(lines).strip()
        if len(section_text) < min_chars:
            continue
        for part in split_long_text(section_text, max_chars):
            if len(part) >= min_chars:
                chunks.append(Chunk(title=title, heading=heading, url=url, text=part))
    return chunks


def split_long_text(text: str, max_chars: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]

    paragraphs = [paragraph.strip() for paragraph in text.split("\n\n") if paragraph.strip()]
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if len(current) + len(paragraph) + 2 <= max_chars:
            current = f"{current}\n\n{paragraph}".strip()
            continue
        if current:
            chunks.append(current)
        current = paragraph[:max_chars]
    if current:
        chunks.append(current)
    return chunks


def format_chunk(chunk: Chunk) -> str:
    return (
        f"Title: {chunk.title}\n"
        f"Heading: {chunk.heading}\n"
        f"Source URL: {chunk.url}\n\n"
        f"{chunk.text}\n"
    )


def unique_filename(directory: Path, chunk: Chunk, index: int) -> str:
    stem = slugify(f"{chunk.heading} {chunk.title}") or f"vapi-chunk-{index}"
    filename = f"{stem[:90]}.txt"
    candidate = directory / filename
    if not candidate.exists():
        return filename
    return f"{stem[:80]}-{index}.txt"


def slugify(value: str) -> str:
    value = value.lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-")


def clean_inline(value: str) -> str:
    value = re.sub(r"\s+", " ", value or "")
    return value.strip(" -|")


def is_table_line(line: str) -> bool:
    if line.startswith("|") and line.endswith("|"):
        return True
    if re.match(r"^\|?[\s:-]+\|[\s|:-]+$", line):
        return True
    return line.count("|") >= 3


def is_nav_noise(line: str) -> bool:
    lower = line.lower()
    noisy = (
        "on this page",
        "was this page helpful",
        "edit this page",
        "previous",
        "next",
        "copy page",
        "join our discord",
    )
    return lower in noisy or lower.startswith("previous ") or lower.startswith("next ")


def title_from_url(url: str) -> str:
    parsed = urlparse(url)
    tail = parsed.path.rstrip("/").split("/")[-1]
    return tail.replace("-", " ").title() if tail else parsed.netloc


if __name__ == "__main__":
    raise SystemExit(main())
