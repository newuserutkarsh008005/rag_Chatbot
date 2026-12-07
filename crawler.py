"""Crawl the public Sundarbans House SPA routes with Crawl4AI.

The site uses Vue Router with createWebHashHistory(), so routes live after #/.
A normal BFS crawl sees only the app shell; this script seeds each public route.
"""

import asyncio
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from crawl4ai import AsyncWebCrawler, CrawlerRunConfig

BASE_URL = "https://sundarbans.iitmbs.org"
OUTPUT_DIR = Path("data_crawl4ai")

# Public routes confirmed from the website's Vue router.
# Member/admin routes are intentionally excluded because they require login.
PUBLIC_ROUTES = [
    ("home", "/"),
    ("resources", "/resources"),
    ("events", "/events"),
    ("house", "/house"),
    ("teams", "/teams"),
    ("teams_legacy", "/teams/legacy"),
    ("council_2021_22", "/teams/legacy/2021-22"),
    ("council_2022_23", "/teams/legacy/2022-23"),
    ("tenure_2023_24", "/teams/legacy/2023-24"),
    ("help", "/help"),
    ("verify_certificate", "/verify-certificate"),
    ("contribute_resources", "/contribute-resources"),
    ("grade_calculator", "/grade"),
]

MAX_PAGES = len(PUBLIC_ROUTES)


def make_url(route_path: str) -> str:
    # Quote spaces/non-ASCII while preserving URL path separators.
    route = quote(route_path.lstrip("/"), safe="/-._~")
    return f"{BASE_URL}/#/{route}" if route else f"{BASE_URL}/#/"


def get_markdown(result) -> str:
    """Prefer the complete/raw Markdown; filtered Markdown can omit useful facts."""
    value = getattr(result, "markdown", "")
    if isinstance(value, str):
        return value
    if value:
        raw = getattr(value, "raw_markdown", None)
        if raw and raw.strip():
            return raw
        fit = getattr(value, "fit_markdown", None)
        if fit and fit.strip():
            return fit
    return ""


def safe_filename(slug: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", slug).strip("_") or "page"


async def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    pages_path = OUTPUT_DIR / "pages.jsonl"
    manifest_path = OUTPUT_DIR / "manifest.json"
    records = []

    # Wait for the Vue route's main content to mount, not merely the HTML shell.
    config = CrawlerRunConfig(
        wait_for="js:() => { const m = document.querySelector('main'); return !!m && m.innerText.trim().length > 80; }",
        delay_before_return_html=1.5,
        page_timeout=60000,
        verbose=False,
    )

    async with AsyncWebCrawler() as crawler:
        for index, (slug, route_path) in enumerate(PUBLIC_ROUTES, start=1):
            url = make_url(route_path)
            print(f"[{index:02d}/{MAX_PAGES:02d}] Crawling {url}")
            try:
                result = await crawler.arun(url=url, config=config)
                markdown = get_markdown(result)
                title = None
                if getattr(result, "metadata", None):
                    title = result.metadata.get("title")

                filename = f"{index:04d}_{safe_filename(slug)}.md"
                if markdown.strip():
                    (OUTPUT_DIR / filename).write_text(markdown, encoding="utf-8")

                internal_links = (getattr(result, "links", None) or {}).get("internal", [])
                record = {
                    "route": route_path,
                    "url": url,
                    "final_url": getattr(result, "url", None),
                    "status_code": getattr(result, "status_code", None),
                    "success": bool(getattr(result, "success", False)),
                    "title": title,
                    "markdown_file": filename if markdown.strip() else None,
                    "markdown_chars": len(markdown),
                    "internal_links_found": len(internal_links),
                    "error": getattr(result, "error_message", None),
                }
                records.append(record)
                print(
                    f"      status={record['status_code']} "
                    f"success={record['success']} chars={len(markdown)} "
                    f"links={len(internal_links)}"
                )
            except Exception as exc:
                records.append({
                    "route": route_path,
                    "url": url,
                    "success": False,
                    "markdown_chars": 0,
                    "error": str(exc),
                })
                print(f"      ERROR: {exc}")

    with pages_path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    manifest = {
        "source": BASE_URL,
        "crawl_type": "explicit_public_vue_hash_routes",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "routes_attempted": len(PUBLIC_ROUTES),
        "pages_crawled": sum(bool(r.get("success")) for r in records),
        "pages_with_content": sum(r.get("markdown_chars", 0) > 100 for r in records),
        "total_markdown_chars": sum(r.get("markdown_chars", 0) for r in records),
        "output_directory": str(OUTPUT_DIR.resolve()),
        "pages": records,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\nCrawl complete")
    print(json.dumps({k: v for k, v in manifest.items() if k != "pages"}, indent=2))
    print(f"\nDetailed route results: {manifest_path.resolve()}")


if __name__ == "__main__":
    asyncio.run(main())
