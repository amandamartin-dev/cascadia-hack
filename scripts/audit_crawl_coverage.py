#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit


DEFAULT_SITEMAP = "https://docs.vapi.ai/sitemap.xml"
DEFAULT_EXCLUDE_PARTS = (
    "/api-reference",
    "/changelog",
    "/whats-new",
    "/llms.txt",
    "/llms-full.txt",
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare a crawled Apify dataset against a sitemap.")
    parser.add_argument("dataset", type=Path, help="Apify dataset JSON.")
    parser.add_argument("--sitemap", default=DEFAULT_SITEMAP)
    parser.add_argument("--include-excluded", action="store_true", help="Include URLs normally excluded from Sage corpus.")
    parser.add_argument("--out-dir", type=Path, default=Path("data/coverage"))
    parser.add_argument("--config-out", type=Path, default=Path("config/apify-docs-missing-crawler.json"))
    args = parser.parse_args()

    sitemap_urls = fetch_sitemap_urls(args.sitemap)
    crawled_urls = load_dataset_urls(args.dataset)

    if not args.include_excluded:
        sitemap_urls = [url for url in sitemap_urls if not is_excluded(url)]
        crawled_urls = [url for url in crawled_urls if not is_excluded(url)]

    sitemap_by_key = {normalize_url(url): url for url in sitemap_urls}
    crawled_keys = {normalize_url(url) for url in crawled_urls}
    missing = [url for key, url in sorted(sitemap_by_key.items()) if key not in crawled_keys]
    captured = [url for key, url in sorted(sitemap_by_key.items()) if key in crawled_keys]

    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "docs-sitemap-urls.txt").write_text("\n".join(sorted(sitemap_urls)) + "\n", encoding="utf-8")
    (args.out_dir / "docs-crawled-urls.txt").write_text("\n".join(sorted(crawled_urls)) + "\n", encoding="utf-8")
    (args.out_dir / "docs-missing-urls.txt").write_text("\n".join(missing) + "\n", encoding="utf-8")
    (args.out_dir / "docs-captured-urls.txt").write_text("\n".join(captured) + "\n", encoding="utf-8")

    follow_up_config = build_follow_up_config(missing)
    args.config_out.write_text(json.dumps(follow_up_config, indent=2), encoding="utf-8")

    print(f"sitemap_urls={len(sitemap_urls)}")
    print(f"crawled_urls={len(set(map(normalize_url, crawled_urls)))}")
    print(f"captured_sitemap_urls={len(captured)}")
    print(f"missing_sitemap_urls={len(missing)}")
    print(f"missing_list={args.out_dir / 'docs-missing-urls.txt'}")
    print(f"follow_up_config={args.config_out}")
    return 0


def fetch_sitemap_urls(sitemap_url: str) -> list[str]:
    with urllib.request.urlopen(sitemap_url, timeout=60) as response:
        xml_text = response.read()
    root = ET.fromstring(xml_text)
    urls = []
    for element in root.iter():
        if element.tag.endswith("loc") and element.text:
            urls.append(element.text.strip())
    return urls


def load_dataset_urls(path: Path) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [str(item.get("url")) for item in data if isinstance(item, dict) and item.get("url")]


def normalize_url(url: str) -> str:
    split = urlsplit(url)
    path = re.sub(r"/+$", "", split.path)
    path = re.sub(r"\.(md|mdx)$", "", path)
    if not path:
        path = "/"
    return urlunsplit((split.scheme.lower(), split.netloc.lower(), path, "", ""))


def is_excluded(url: str) -> bool:
    lower = url.lower()
    return any(part in lower for part in DEFAULT_EXCLUDE_PARTS)


def build_follow_up_config(missing_urls: list[str]) -> dict:
    return {
        "startUrls": [{"url": url} for url in missing_urls],
        "crawlerType": "playwright:adaptive",
        "useSitemaps": False,
        "maxCrawlDepth": 0,
        "maxCrawlPages": max(len(missing_urls), 1),
        "includeUrlGlobs": [{"glob": "https://docs.vapi.ai/**"}],
        "excludeUrlGlobs": [
            {"glob": "https://docs.vapi.ai/api-reference/**"},
            {"glob": "https://docs.vapi.ai/**/api-reference/**"},
            {"glob": "https://docs.vapi.ai/**/changelog/**"},
            {"glob": "https://docs.vapi.ai/changelog/**"},
            {"glob": "https://docs.vapi.ai/llms.txt"},
            {"glob": "https://docs.vapi.ai/llms-full.txt"},
        ],
        "proxyConfiguration": {"useApifyProxy": True},
        "respectRobotsTxtFile": True,
        "useLlmsTxt": False,
        "saveMarkdown": True,
        "saveHtml": False,
        "saveScreenshots": False,
        "removeElementsCssSelector": (
            "nav, header, footer, aside, script, style, form, .toc, [class*='toc'], "
            "[class*='sidebar'], [class*='navigation'], [class*='footer'], [class*='breadcrumb']"
        ),
        "htmlTransformer": "readableText",
    }


if __name__ == "__main__":
    raise SystemExit(main())

