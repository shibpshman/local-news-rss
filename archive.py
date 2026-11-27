#!/usr/bin/env python3
"""
One-time backfill: walk a site's paginated article listing and save each article as a local
plain-text file, so past coverage can be searched offline. Not used by the feed.

Output:
    archive/
        2026-04/
            373644_city-council-approves-budget.txt

Resume-safe: finished URLs and the last listing page are kept in the state file. Interrupt
with Ctrl+C at any time; rerunning continues where it stopped.

Usage:
    python archive.py --base-url https://example.town.news --listing-path /g/example-city
    python archive.py ... --start-page 50          # resume from a given listing page
    python archive.py ... --type news              # news only, skip events and posts
"""

import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import requests
from bs4 import BeautifulSoup

from scrape import extract_links, get_soup, parse_article

MAX_EMPTY = 3  # consecutive empty listing pages before stopping
ID_FROM_URL = re.compile(r"/(n|post|e)/(\d+)/")
TYPE_SEGMENT = {"news": "/n/", "event": "/e/", "community": "/post/"}


def html_to_text(html: str) -> str:
    """Strip tags, keep paragraph breaks, collapse runs of blank lines."""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup.find_all(["br", "p", "div", "h1", "h2", "h3", "h4", "li"]):
        tag.insert_before("\n")
    out, prev_blank = [], False
    for line in (l.strip() for l in soup.get_text().splitlines()):
        if line or not prev_blank:
            out.append(line)
        prev_blank = not line
    return "\n".join(out).strip()


def listing_links(args, page: int) -> set:
    url = args.listing_url if page == 0 else f"{args.listing_url}?page={page}"
    try:
        soup = get_soup(url)
        time.sleep(args.delay)
    except requests.HTTPError as e:
        if e.response.status_code == 404:
            return set()
        raise
    return extract_links(soup, args.base_url)


def write_article(art: dict, out_dir: Path):
    pub = datetime.fromisoformat(art["pub_date"])
    month_dir = out_dir / pub.strftime("%Y-%m")
    month_dir.mkdir(parents=True, exist_ok=True)
    m = ID_FROM_URL.search(art["url"])
    slug = art["url"].rstrip("/").split("/")[-1][:60]
    header = [
        f"URL:       {art['url']}",
        f"Title:     {art['title']}",
        f"Author:    {art['author'] or ''}",
        f"Published: {art['pub_date']}",
        f"Category:  {art['category']}",
        "",
        "─" * 72,
        "",
    ]
    text = "\n".join(header + [html_to_text(art["body_html"]), ""])
    (month_dir / f"{m.group(2) if m else '00000'}_{slug}.txt").write_text(text, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description="Backfill a news site's article archive to text files.")
    ap.add_argument("--base-url", required=True, help="Site root, no trailing slash")
    ap.add_argument("--listing-path", required=True, help="Paginated listing path, e.g. /g/example-city")
    ap.add_argument("--out-dir", type=Path, default=Path("archive"))
    ap.add_argument("--state", type=Path, default=Path("archive_state.json"))
    ap.add_argument("--start-page", type=int, default=None, help="Override the saved starting page")
    ap.add_argument("--type", choices=["news", "event", "community", "all"], default="all")
    ap.add_argument("--max-pages", type=int, default=9999)
    ap.add_argument("--delay", type=float, default=1.5, help="Seconds between requests")
    args = ap.parse_args()
    args.base_url = args.base_url.rstrip("/")
    args.listing_url = args.base_url + args.listing_path

    args.out_dir.mkdir(exist_ok=True)
    state = json.loads(args.state.read_text()) if args.state.exists() else {"done": [], "last_page": 0}
    done = set(state.get("done", []))
    start = args.start_page if args.start_page is not None else state.get("last_page", 0)
    print(f"Starting from listing page {start}; {len(done)} articles already archived")

    def save(page):
        args.state.write_text(json.dumps({"done": sorted(done), "last_page": page}, indent=2))

    page, empty = start, 0
    try:
        while page <= start + args.max_pages:
            links = listing_links(args, page)
            if not links:
                empty += 1
                print(f"Page {page}: no links ({empty}/{MAX_EMPTY})")
                if empty >= MAX_EMPTY:
                    print("Reached end of archive.")
                    break
                page += 1
                continue
            empty = 0
            new = links - done
            if args.type != "all":
                new = {u for u in new if TYPE_SEGMENT[args.type] in u}
            print(f"Page {page}: {len(links)} links, {len(new)} new")
            for url in sorted(new):
                art = parse_article(url, args.delay)
                if art:
                    write_article(art, args.out_dir)
                    done.add(url)
            save(page)
            page += 1
    except KeyboardInterrupt:
        save(page)
        print("\nInterrupted, progress saved.")
        sys.exit(0)

    print(f"Done. {len(done)} articles archived to {args.out_dir}/")


if __name__ == "__main__":
    main()
