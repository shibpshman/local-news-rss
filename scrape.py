"""Shared fetching and parsing for news sites built on the town.news (Drupal) platform."""

import re
import sys
import time
from datetime import datetime, timezone

import requests
from bs4 import BeautifulSoup
from dateutil import parser as dateutil_parser

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; local-news-rss/1.0)"}
TIMEOUT = 20

# Content URLs look like /g/<group>/n/1234/slug (news), /post/ (community) or /e/ (event).
ARTICLE_PATTERN = re.compile(r"/g/[^/]+/(n|post|e)/\d+/")
# Visible date text on article pages, e.g. "4-09-2026 3:37pm".
DATE_PATTERN = re.compile(r"\d{1,2}-\d{2}-\d{4}\s+\d{1,2}:\d{2}[ap]m", re.I)
BODY_SELECTORS = [
    "div.field--name-body",
    "div.field--type-text-with-summary",
    "div.node__content",
    "article",
    "main",
]


def get_soup(url: str) -> BeautifulSoup:
    r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    return BeautifulSoup(r.text, "lxml")


def extract_links(soup: BeautifulSoup, base_url: str) -> set:
    """Return every content URL on a page, absolute and without query strings."""
    links = set()
    for a in soup.find_all("a", href=ARTICLE_PATTERN):
        href = a["href"].split("?")[0].rstrip("/")
        if href.startswith("/"):
            href = base_url + href
        links.add(href)
    return links


def extract_body(soup: BeautifulSoup) -> str:
    """Article body as HTML paragraphs: known Drupal fields first, then a paragraph harvest."""
    for tag in soup.find_all(["nav", "header", "footer", "script", "style", "noscript"]):
        tag.decompose()
    for sel in BODY_SELECTORS:
        container = soup.select_one(sel)
        if container:
            paras = container.find_all("p")
            if len(paras) >= 2:
                return "".join(str(p) for p in paras)
    paras = [p for p in soup.find_all("p") if len(p.get_text(strip=True)) > 40]
    return "".join(str(p) for p in paras[:30])


def parse_date(soup: BeautifulSoup) -> datetime:
    """OpenGraph publish time, then visible date text, then now."""
    og = soup.find("meta", property="article:published_time")
    if og and og.get("content"):
        try:
            d = dateutil_parser.parse(og["content"])
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except (ValueError, OverflowError):
            pass
    for text in soup.stripped_strings:
        m = DATE_PATTERN.search(text)
        if m:
            try:
                return dateutil_parser.parse(m.group()).replace(tzinfo=timezone.utc)
            except (ValueError, OverflowError):
                pass
            break
    return datetime.now(timezone.utc)


def parse_page(url: str, soup: BeautifulSoup) -> dict:
    """Structured article from an already-fetched page. Separate from fetching so it is testable."""
    heading = soup.find("h1") or soup.find("h2")
    if heading:
        title = heading.get_text(strip=True)
    else:
        title_tag = soup.find("title")
        title = (title_tag.get_text(strip=True) if title_tag else "").split("|")[0].strip() or "Untitled"

    author_tag = soup.find("a", href=re.compile(r"/people/\d+/"))
    if "/post/" in url:
        category = "community"
    elif "/e/" in url:
        category = "event"
    else:
        category = "news"

    pub_date = parse_date(soup)  # before extract_body, which strips header/footer tags
    return {
        "url": url,
        "title": title,
        "author": author_tag.get_text(strip=True) if author_tag else None,
        "pub_date": pub_date.isoformat(),
        "category": category,
        "body_html": extract_body(soup),
    }


def parse_article(url: str, delay: float) -> dict | None:
    """Fetch and parse one article, sleeping `delay` seconds after the request. None on failure."""
    try:
        soup = get_soup(url)
        time.sleep(delay)
        return parse_page(url, soup)
    except requests.HTTPError as e:
        print(f"  HTTP {e.response.status_code} - {url}", file=sys.stderr)
    except Exception as e:
        print(f"  Error - {url}: {e}", file=sys.stderr)
    return None
