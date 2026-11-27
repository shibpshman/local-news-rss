#!/usr/bin/env python3
"""
Build an RSS feed for a news site that publishes none.

Each run fetches the homepage, fetches only articles not seen before, caches them in a local
state file, and writes an RSS 2.0 feed of the most recent items. Feed items carry the title,
date, author, category, a short excerpt and the link, so readers click through to the site.
The full text stays in the local state file only.

Usage:
    python feed.py --base-url https://example.town.news --title "Example News"
    python feed.py --base-url https://example.town.news --title "Example News" \\
        --self-url https://cdn.example.org/feed.xml --out feed.xml --state feed_state.json
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from bs4 import BeautifulSoup
from feedgen.feed import FeedGenerator

from scrape import extract_links, get_soup, parse_article

EXCERPT_CHARS = 300


def excerpt(body_html: str, limit: int = EXCERPT_CHARS) -> str:
    """Plain-text start of the article, cut at a word boundary."""
    text = " ".join(BeautifulSoup(body_html or "", "lxml").get_text(" ", strip=True).split())
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + "…"


def load_state(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text())
    return {"seen": [], "articles": {}}


def build_feed(articles: list, args) -> FeedGenerator:
    home = args.base_url + "/"
    fg = FeedGenerator()
    fg.id(home)
    fg.title(args.title)
    fg.link(href=home, rel="alternate")
    if args.self_url:
        fg.link(href=args.self_url, rel="self")
    fg.description(args.description or args.title)
    fg.language("en")
    fg.lastBuildDate(datetime.now(timezone.utc))

    for art in articles:
        pub = datetime.fromisoformat(art["pub_date"])
        if pub.tzinfo is None:
            pub = pub.replace(tzinfo=timezone.utc)
        fe = fg.add_entry(order="append")  # feedgen prepends by default, which reverses the list
        fe.id(art["url"])
        fe.title(art["title"])
        fe.link(href=art["url"])
        fe.author({"name": art.get("author") or args.title})
        fe.published(pub)
        fe.updated(pub)
        fe.category({"term": art["category"]})
        fe.description(excerpt(art.get("body_html", "")))
    return fg


def main():
    ap = argparse.ArgumentParser(description="Build an excerpt RSS feed for a news site.")
    ap.add_argument("--base-url", required=True, help="Site root, no trailing slash")
    ap.add_argument("--title", required=True, help="Feed title")
    ap.add_argument("--description", default="", help="Feed description (defaults to the title)")
    ap.add_argument("--self-url", default="", help="Public URL the feed is served from")
    ap.add_argument("--out", type=Path, default=Path("feed.xml"))
    ap.add_argument("--state", type=Path, default=Path("feed_state.json"))
    ap.add_argument("--max-items", type=int, default=50)
    ap.add_argument("--delay", type=float, default=1.5, help="Seconds between article fetches")
    args = ap.parse_args()
    args.base_url = args.base_url.rstrip("/")

    print(f"[{datetime.now():%Y-%m-%d %H:%M}] Fetching homepage...")
    try:
        soup = get_soup(args.base_url + "/")
    except Exception as e:
        print(f"Failed to fetch homepage: {e}", file=sys.stderr)
        sys.exit(1)

    current = extract_links(soup, args.base_url)
    state = load_state(args.state)
    seen = set(state.get("seen", []))
    articles = state.get("articles", {})
    new = current - seen
    print(f"Found {len(current)} content links, {len(new)} new")

    for url in sorted(new):
        print(f"  -> {url}")
        art = parse_article(url, args.delay)
        if art:
            articles[url] = art
            seen.add(url)

    args.state.write_text(json.dumps({"seen": sorted(seen), "articles": articles}, indent=2, default=str))

    recent = sorted(articles.values(), key=lambda a: a.get("pub_date", "1970-01-01"), reverse=True)
    fg = build_feed(recent[: args.max_items], args)
    fg.rss_file(str(args.out))
    print(f"RSS written -> {args.out} ({min(len(recent), args.max_items)} items)")


if __name__ == "__main__":
    main()
