# local-news-rss

An RSS feed for a local news site that publishes none, plus a one-time archive backfill.

Many small-town outlets run on hosted CMS platforms whose built-in feed is missing or broken.
This tool reads the site's public pages, notices new articles, and writes a standard RSS 2.0 feed
that any reader can follow. It was built for and runs every six hours against a news site on the
[town.news](https://town.news) (Drupal) platform; the selectors in `scrape.py` target that platform.

## What it does

`feed.py` (run on a schedule):

1. Fetches the homepage and collects every article, community post and event link.
2. Compares them against a local state file of every URL already seen, so each run fetches only
   new pages. A typical run with nothing new makes one request.
3. Parses each new page: title (H1, then H2, then `<title>`), publish date (OpenGraph
   `article:published_time`, then the visible date text), author, category (from the URL) and
   body (known Drupal body fields, then `<article>`/`<main>`, then a paragraph harvest).
4. Writes the feed from the 50 most recent items, newest first.

Feed items carry the title, date, author, category, a 300-character excerpt and the link. The
full text is not republished: readers click through to the outlet's own site. The full text stays
in the local state file, which works as a searchable private archive.

`archive.py` (run once): walks the site's paginated article listing and saves every article as a
plain-text file under `archive/YYYY-MM/`. It resumes where it stopped after an interruption.

Both wait 1.5 seconds between requests by default (`--delay`).

## Usage

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt

.venv/bin/python feed.py --base-url https://example.town.news --title "Example News" \
    --self-url https://cdn.example.org/feed.xml --out feed.xml --state feed_state.json

.venv/bin/python archive.py --base-url https://example.town.news --listing-path /g/example-city
```

A cron entry or systemd timer runs `feed.py` every few hours. Publishing the XML is left to the
deployment. One working setup commits it to a public repository and serves it through the
jsDelivr CDN, purging the CDN cache after each push, since jsDelivr can otherwise hold a stale
copy for days.

## Tests

```bash
.venv/bin/python -m unittest discover -s tests -t .
```

The tests cover link extraction, page parsing, excerpt cutting and the archive's text
conversion, using inline HTML, so they need no network.

## Files

| File | Role |
|---|---|
| `scrape.py` | Shared fetching and parsing |
| `feed.py` | Incremental feed builder |
| `archive.py` | One-time archive backfill |
| `tests/` | Offline unit tests |

State files, generated XML and archive output are git-ignored.

## License

Copyright (C) 2026 Stephen Hibpshman. This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by the Free Software Foundation, either
version 3 of the License, or (at your option) any later version (GPL-3.0-or-later). See `LICENSE`.

Not affiliated with any news outlet or with town.news.
