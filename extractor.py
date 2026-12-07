#!/usr/bin/env python3
"""
Sundarbans House public-site crawler and detailed classifier.

Improvements over the first version:
- Discovers URLs from rendered anchors, sitemap.xml, robots.txt and common
  sitemap index locations.
- Also inspects href/data-href/data-url attributes and common navigation elements.
- Uses a fresh browser page per URL to avoid stale-page/navigation state.
- Keeps query strings where useful, removes fragments and tracking parameters.
- Records discovered URLs and crawl diagnostics in crawl_report.json.
- Extracts metadata, headings, paragraphs, lists, tables, links, images,
  JSON-LD, and visible text.
- Writes pages.jsonl, classified.jsonl, pages.csv, and crawl_report.json.

Run:
    python extractor.py
    python extractor.py --max-pages 250 --delay 1.0
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import re
import time
import urllib.parse
import urllib.robotparser
import xml.etree.ElementTree as ET
from collections import Counter, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError

DEFAULT_URL = "https://sundarbans.iitmbs.org/"
USER_AGENT = "SundarbansKnowledgeResearchBot/1.1 (polite public-site crawler)"

SKIP_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".ico",
    ".mp4", ".mp3", ".wav", ".zip", ".rar", ".7z",
    ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".pdf", ".css", ".js", ".json", ".xml",
    ".woff", ".woff2", ".ttf", ".eot",
}
SKIP_PATH_PARTS = (
    "/login", "/logout", "/admin", "/dashboard", "/api/auth",
    "/callback", "/oauth", "/account", "/settings",
)
TRACKING_KEYS = ("utm_", "fbclid", "gclid", "mc_cid", "mc_eid")

TAXONOMY = {
    "house_identity": {
        "about": [r"\babout us\b", r"\bwho we are\b", r"\bour story\b", r"\bhouse\b"],
        "history": [r"\bhistory\b", r"\blegacy\b", r"\bprevious council\b", r"\barchive\b"],
        "mission_values": [r"\bmission\b", r"\bvision\b", r"\bvalues\b", r"\bpurpose\b"],
    },
    "governance_leadership": {
        "upper_house_council": [r"\bupper house council\b", r"\bsecretary\b", r"\bdeputy secretary\b"],
        "lower_house_council": [r"\blower house council\b", r"\bregional coordinator\b", r"\bcoordinator\b"],
        "leadership_members": [r"\bleadership\b", r"\bweb admin\b", r"\bteam lead\b", r"\bhead\b"],
        "elections_recruitment": [r"\belection\b", r"\brecruitment\b", r"\bjoin the team\b", r"\bapply\b"],
    },
    "communities_and_teams": {
        "communities": [r"\bcommunity\b", r"\bcultural\b", r"\btechnical\b", r"\be-?sports\b"],
        "teams": [r"\bteams?\b", r"\bwebops\b", r"\bweb ops\b", r"\bgraphic design\b", r"\bpr\b", r"\boutreach\b"],
        "roles_responsibilities": [r"\brole\b", r"\bresponsibilit", r"\bwhat we do\b"],
    },
    "events_activities": {
        "events": [r"\bevents?\b", r"\bworkshop\b", r"\bwebinar\b", r"\btalk\b", r"\bsession\b"],
        "competitions_tournaments": [r"\bcompetition\b", r"\btournament\b", r"\bquiz\b", r"\bhackathon\b", r"\bleague\b"],
        "cultural_activities": [r"\bcultural\b", r"\bopen mic\b", r"\bdance\b", r"\bmusic\b", r"\bphotography\b"],
        "sports_gaming": [r"\bsports?\b", r"\bbgmi\b", r"\bfree fire\b", r"\bchess\b", r"\bfootball\b", r"\besports\b"],
        "event_archive": [r"\bpast events?\b", r"\barchive\b", r"\bprevious events?\b", r"\bseason\b"],
    },
    "academic_resources": {
        "courses_subjects": [r"\bcourses?\b", r"\bsubjects?\b", r"\bcourse code\b", r"\bsyllabus\b"],
        "lecture_notes": [r"\bnotes?\b", r"\blecture\b", r"\bslides?\b", r"\bhandout\b"],
        "past_papers": [r"\bpyq\b", r"\bpast papers?\b", r"\bquestion papers?\b", r"\bprevious papers?\b"],
        "exam_preparation": [r"\bquiz\b", r"\bend term\b", r"\boppe\b", r"\bexam\b", r"\bpractice\b"],
        "academic_guidance": [r"\bguidance\b", r"\bmentor\b", r"\bacademic\b", r"\bstudy corner\b"],
    },
    "community_connections": {
        "regional_meetups": [r"\bmeetups?\b", r"\bregional\b", r"\bcity\b"],
        "groups_channels": [r"\bwhatsapp\b", r"\btelegram\b", r"\bchannel\b", r"\bgroup\b"],
        "member_directory": [r"\bmembers?\b", r"\bpeople\b", r"\bteam members?\b", r"\bvolunteers?\b"],
    },
    "media_and_publications": {
        "photos_gallery": [r"\bphotos?\b", r"\bgallery\b", r"\bimages?\b"],
        "videos": [r"\bvideo\b", r"\byoutube\b", r"\bfilm\b", r"\brecording\b"],
        "announcements": [r"\bannouncement\b", r"\bnotice\b", r"\bupdates?\b", r"\bnews\b"],
    },
    "services_and_support": {
        "contact": [r"\bcontact\b", r"\bemail\b", r"\bget in touch\b"],
        "faqs_help": [r"\bfaq\b", r"\bfrequently asked\b", r"\bhelp\b", r"\bsupport\b"],
        "certificate_verification": [r"\bverify\b", r"\bcertificate\b", r"\bverification\b"],
        "forms_registration": [r"\bform\b", r"\bregistration\b", r"\bregister\b", r"\binterest form\b"],
    },
    "external_links_and_documents": {
        "external_platforms": [r"\binstagram\b", r"\blinkedin\b", r"\bgithub\b", r"\bdiscord\b", r"\bgoogle forms?\b"],
        "downloadable_documents": [r"\.pdf\b", r"\.docx?\b", r"\.xlsx?\b", r"\.pptx?\b", r"\bdownload\b"],
    },
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def clean_text(value: str | None) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def canonicalize(url: str) -> str:
    p = urllib.parse.urlsplit(url.strip())
    path = re.sub(r"/{2,}", "/", p.path or "/")
    params = [
        (k, v) for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=True)
        if not k.lower().startswith(TRACKING_KEYS)
    ]
    query = urllib.parse.urlencode(sorted(params))
    return urllib.parse.urlunsplit((p.scheme.lower(), p.netloc.lower(), path, query, ""))


def is_html_candidate(url: str, host: str) -> bool:
    p = urllib.parse.urlsplit(url)
    if p.scheme not in {"http", "https"} or p.netloc.lower() != host.lower():
        return False
    path = p.path.lower()
    if any(path == part or path.startswith(part + "/") for part in SKIP_PATH_PARTS):
        return False
    if Path(path).suffix.lower() in SKIP_EXTENSIONS:
        return False
    return True


def classify(text: str, url: str, title: str) -> dict[str, Any]:
    haystack = f"{url} {title} {text}".lower()
    matches = []
    for domain, subcats in TAXONOMY.items():
        for subcategory, patterns in subcats.items():
            hits = [pattern for pattern in patterns if re.search(pattern, haystack, re.I)]
            if hits:
                matches.append({
                    "domain": domain,
                    "subcategory": subcategory,
                    "confidence": round(min(0.98, 0.58 + 0.10 * len(hits)), 2),
                    "matched_rules": hits,
                })
    if not matches:
        matches.append({
            "domain": "uncategorized",
            "subcategory": "general_site_information",
            "confidence": 0.25,
            "matched_rules": [],
        })
    return {
        "primary_category": matches[0]["domain"],
        "labels": matches,
        "classification_method": "multi-label keyword taxonomy; inspect matched_rules",
    }


def extract_page(html: str, url: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")

    jsonld = []
    for node in soup.find_all("script", type="application/ld+json"):
        raw = node.string or node.get_text()
        if raw:
            try:
                jsonld.append(json.loads(raw))
            except json.JSONDecodeError:
                jsonld.append({"raw": clean_text(raw)[:5000]})

    for node in soup(["script", "style", "noscript", "svg", "canvas"]):
        node.decompose()

    title = clean_text(soup.title.get_text(" ", strip=True)) if soup.title else ""
    description = ""
    for meta in soup.find_all("meta"):
        name = (meta.get("name") or meta.get("property") or "").lower()
        if name in {"description", "og:description", "twitter:description"}:
            description = clean_text(meta.get("content", ""))
            if description:
                break

    canonical = soup.find("link", rel=lambda value: value and "canonical" in value)
    canonical_url = urllib.parse.urljoin(url, canonical.get("href")) if canonical else url

    headings = []
    for tag in soup.find_all(re.compile(r"^h[1-6]$")):
        value = clean_text(tag.get_text(" ", strip=True))
        if value:
            headings.append({"level": int(tag.name[1]), "text": value})

    paragraphs = [
        clean_text(tag.get_text(" ", strip=True))
        for tag in soup.find_all(["p", "blockquote", "figcaption"])
    ]
    paragraphs = [value for value in paragraphs if value]

    lists = []
    for tag in soup.find_all(["ul", "ol"]):
        items = [
            clean_text(li.get_text(" ", strip=True))
            for li in tag.find_all("li", recursive=False)
        ]
        items = [value for value in items if value]
        if items:
            lists.append({"type": tag.name, "items": items})

    tables = []
    for table in soup.find_all("table"):
        rows = []
        for tr in table.find_all("tr"):
            cells = [clean_text(cell.get_text(" ", strip=True)) for cell in tr.find_all(["th", "td"])]
            if any(cells):
                rows.append(cells)
        if rows:
            tables.append(rows)

    links = []
    for anchor in soup.find_all("a", href=True):
        href = urllib.parse.urljoin(url, anchor["href"])
        links.append({
            "text": clean_text(anchor.get_text(" ", strip=True)),
            "url": canonicalize(href),
        })

    images = []
    for img in soup.find_all("img"):
        src = img.get("src") or img.get("data-src") or img.get("data-lazy-src")
        if src:
            images.append({
                "url": urllib.parse.urljoin(url, src),
                "alt": clean_text(img.get("alt")),
                "title": clean_text(img.get("title")),
            })

    main = soup.find("main") or soup.find("article") or soup.body or soup
    visible_text = clean_text(main.get_text(" ", strip=True))
    return {
        "url": url,
        "canonical_url": canonical_url,
        "title": title,
        "meta_description": description,
        "headings": headings,
        "paragraphs": paragraphs,
        "lists": lists,
        "tables": tables,
        "links": links,
        "images": images,
        "json_ld": jsonld,
        "text": visible_text,
        "word_count": len(visible_text.split()),
    }


class Robots:
    def __init__(self, start_url: str):
        self.parser = urllib.robotparser.RobotFileParser()
        parts = urllib.parse.urlsplit(start_url)
        self.url = f"{parts.scheme}://{parts.netloc}/robots.txt"
        self.available = False
        try:
            response = requests.get(self.url, headers={"User-Agent": USER_AGENT}, timeout=10)
            if response.ok:
                self.parser.parse(response.text.splitlines())
                self.available = True
        except requests.RequestException:
            pass

    def allowed(self, url: str) -> bool:
        return not self.available or self.parser.can_fetch(USER_AGENT, url)


def sitemap_candidates(start_url: str) -> list[str]:
    parts = urllib.parse.urlsplit(start_url)
    root = f"{parts.scheme}://{parts.netloc}"
    return [root + "/sitemap.xml", root + "/sitemap_index.xml"]


def fetch_sitemap_urls(url: str, host: str, session: requests.Session, depth: int = 0) -> set[str]:
    found: set[str] = set()
    if depth > 2:
        return found
    try:
        response = session.get(url, timeout=15)
        if not response.ok or not response.text.strip():
            return found
        root = ET.fromstring(response.content)
        for element in root.iter():
            if element.tag.lower().endswith("loc") and element.text:
                target = canonicalize(element.text.strip())
                if urllib.parse.urlsplit(target).netloc.lower() != host.lower():
                    continue
                if target.lower().endswith(".xml"):
                    found.update(fetch_sitemap_urls(target, host, session, depth + 1))
                elif is_html_candidate(target, host):
                    found.add(target)
    except (requests.RequestException, ET.ParseError, ValueError):
        pass
    return found


async def discover_dom_urls(page, current_url: str, host: str) -> set[str]:
    # Read regular links plus common data attributes used by JS navigation.
    raw_urls = await page.locator(
        "a[href], [data-href], [data-url], [data-to], [routerlink], [href]"
    ).evaluate_all(
        """els => els.flatMap(el => [
          el.href,
          el.getAttribute('data-href'),
          el.getAttribute('data-url'),
          el.getAttribute('data-to'),
          el.getAttribute('routerlink'),
          el.getAttribute('href')
        ]).filter(Boolean)"""
    )
    results = set()
    for raw in raw_urls:
        target = canonicalize(urllib.parse.urljoin(current_url, raw))
        if is_html_candidate(target, host):
            results.add(target)
    return results


async def crawl(args):
    start_url = canonicalize(args.start_url)
    parsed = urllib.parse.urlsplit(start_url)
    host = parsed.netloc
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)

    robots = Robots(start_url)
    queue = deque([start_url])
    seen: set[str] = set()
    pages: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    discovery_counts = Counter()
    started = time.time()

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    sitemap_urls = set()
    for sitemap in sitemap_candidates(start_url):
        sitemap_urls.update(fetch_sitemap_urls(sitemap, host, session))
    discovery_counts["sitemap_urls"] = len(sitemap_urls)
    for target in sorted(sitemap_urls):
        queue.append(target)

    # Also read Sitemap directives from robots.txt, if present.
    try:
        robots_response = session.get(robots.url, timeout=10)
        if robots_response.ok:
            for line in robots_response.text.splitlines():
                if line.lower().startswith("sitemap:"):
                    sitemap = line.split(":", 1)[1].strip()
                    extra = fetch_sitemap_urls(sitemap, host, session)
                    discovery_counts["robots_sitemap_urls"] += len(extra)
                    for target in sorted(extra):
                        queue.append(target)
    except requests.RequestException:
        pass

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=not args.show_browser)
        context = await browser.new_context(
            user_agent=USER_AGENT,
            java_script_enabled=True,
            viewport={"width": 1440, "height": 1000},
            ignore_https_errors=False,
        )

        while queue and len(pages) < args.max_pages:
            url = canonicalize(queue.popleft())
            if url in seen:
                continue
            seen.add(url)

            if not is_html_candidate(url, host):
                continue
            if not robots.allowed(url):
                errors.append({"url": url, "error": "Disallowed by robots.txt"})
                continue

            page = await context.new_page()
            page.set_default_navigation_timeout(args.timeout * 1000)
            try:
                response = await page.goto(url, wait_until="domcontentloaded")
                if response and response.status >= 400:
                    errors.append({"url": url, "error": f"HTTP {response.status}"})
                    await page.close()
                    continue

                try:
                    await page.wait_for_load_state("networkidle", timeout=7000)
                except PlaywrightTimeoutError:
                    pass
                await page.wait_for_timeout(args.render_wait_ms)

                # Scroll in increments to trigger lazy-loaded sections and links.
                if args.scroll:
                    for _ in range(args.scroll_steps):
                        await page.evaluate("window.scrollBy(0, Math.max(600, window.innerHeight * 0.8))")
                        await page.wait_for_timeout(250)
                    await page.evaluate("window.scrollTo(0, 0)")

                html = await page.content()
                record = extract_page(html, url)
                record["http_status"] = response.status if response else None
                record["crawled_at"] = now_iso()
                record["classification"] = classify(record["text"], url, record["title"])
                pages.append(record)

                discovered = await discover_dom_urls(page, url, host)
                discovery_counts["dom_urls_discovered"] += len(discovered)
                for target in sorted(discovered):
                    if target not in seen:
                        queue.append(target)

                print(f"[{len(pages):03d}/{args.max_pages}] {response.status if response else '?'} {url} | queued={len(queue)}")
            except Exception as exc:
                errors.append({"url": url, "error": str(exc)[:500]})
                print(f"[ERROR] {url}: {exc}")
            finally:
                await page.close()
            await asyncio.sleep(args.delay)

        await context.close()
        await browser.close()

    with (output / "pages.jsonl").open("w", encoding="utf-8") as file:
        for record in pages:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")

    with (output / "classified.jsonl").open("w", encoding="utf-8") as file:
        for record in pages:
            compact = {
                "id": record["canonical_url"],
                "url": record["url"],
                "title": record["title"],
                "meta_description": record["meta_description"],
                "word_count": record["word_count"],
                "classification": record["classification"],
                "headings": record["headings"],
                "text": record["text"],
                "links": record["links"],
                "tables": record["tables"],
                "lists": record["lists"],
                "images": record["images"],
                "crawled_at": record["crawled_at"],
            }
            file.write(json.dumps(compact, ensure_ascii=False) + "\n")

    with (output / "pages.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=[
            "url", "title", "primary_category", "subcategories",
            "word_count", "meta_description", "crawled_at",
        ])
        writer.writeheader()
        for record in pages:
            labels = record["classification"]["labels"]
            writer.writerow({
                "url": record["url"],
                "title": record["title"],
                "primary_category": record["classification"]["primary_category"],
                "subcategories": ", ".join(item["subcategory"] for item in labels),
                "word_count": record["word_count"],
                "meta_description": record["meta_description"],
                "crawled_at": record["crawled_at"],
            })

    category_counts = Counter()
    subcategory_counts = Counter()
    for record in pages:
        for label in record["classification"]["labels"]:
            category_counts[label["domain"]] += 1
            subcategory_counts[label["subcategory"]] += 1

    report = {
        "start_url": start_url,
        "host": host,
        "started_at": datetime.fromtimestamp(started, timezone.utc).isoformat(),
        "finished_at": now_iso(),
        "duration_seconds": round(time.time() - started, 2),
        "pages_crawled": len(pages),
        "unique_urls_seen": len(seen),
        "queue_remaining": len(queue),
        "errors_count": len(errors),
        "errors": errors,
        "discovery_counts": dict(discovery_counts),
        "category_page_counts": dict(category_counts),
        "subcategory_page_counts": dict(subcategory_counts),
        "output_files": [
            "pages.jsonl", "classified.jsonl", "pages.csv", "crawl_report.json",
        ],
        "notes": [
            "Crawls public same-host HTML pages only.",
            "Sitemap and rendered-DOM discovery are both enabled.",
            "JavaScript buttons that navigate only after user interaction may still require site-specific handling.",
            "Linked PDFs are not downloaded or OCR-processed in this version.",
            "Classification is multi-label and rule-based; review matched_rules and source text.",
            "Robots.txt is respected when it can be retrieved.",
        ],
    }
    (output / "crawl_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("\nCrawl complete.")
    print(json.dumps({
        "pages_crawled": len(pages),
        "unique_urls_seen": len(seen),
        "queue_remaining": len(queue),
        "errors": len(errors),
        "discovery_counts": dict(discovery_counts),
        "output_directory": str(output.resolve()),
        "category_page_counts": dict(category_counts),
    }, indent=2))


def main():
    parser = argparse.ArgumentParser(
        description="Extract and classify public Sundarbans House website content."
    )
    parser.add_argument("--start-url", default=DEFAULT_URL)
    parser.add_argument("--max-pages", type=int, default=250)
    parser.add_argument("--delay", type=float, default=1.0)
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("--render-wait-ms", type=int, default=1500)
    parser.add_argument("--output", default="data")
    parser.add_argument("--show-browser", action="store_true")
    parser.add_argument("--scroll", action="store_true", default=True)
    parser.add_argument("--scroll-steps", type=int, default=5)
    args = parser.parse_args()
    if args.max_pages < 1:
        parser.error("--max-pages must be at least 1")
    asyncio.run(crawl(args))


if __name__ == "__main__":
    main()
