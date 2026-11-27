import unittest

from bs4 import BeautifulSoup

from archive import html_to_text
from feed import excerpt
from scrape import extract_links, parse_page

BASE = "https://example.town.news"

PAGE = """<html><head>
<meta property="article:published_time" content="2026-04-09T15:37:00-06:00">
<title>Budget passes | Example News</title></head>
<body><header><a href="/g/city/n/1/old">nav link</a></header>
<h1>Council approves budget</h1>
<a href="/people/42/jane-doe">Jane Doe</a>
<div class="field--name-body"><p>The council voted 5-2 on Tuesday.</p><p>Second paragraph.</p></div>
<footer>Footer text</footer></body></html>"""


class TestParse(unittest.TestCase):
    def test_extract_links(self):
        soup = BeautifulSoup(
            '<a href="/g/city/n/123/slug?ref=home">a</a>'
            '<a href="https://example.town.news/g/city/e/9/fair/">b</a>'
            '<a href="/about">c</a>',
            "lxml",
        )
        self.assertEqual(
            extract_links(soup, BASE),
            {BASE + "/g/city/n/123/slug", BASE + "/g/city/e/9/fair"},
        )

    def test_parse_page(self):
        art = parse_page(BASE + "/g/city/n/123/budget", BeautifulSoup(PAGE, "lxml"))
        self.assertEqual(art["title"], "Council approves budget")
        self.assertEqual(art["author"], "Jane Doe")
        self.assertEqual(art["category"], "news")
        self.assertTrue(art["pub_date"].startswith("2026-04-09T15:37"))
        self.assertIn("voted 5-2", art["body_html"])
        self.assertNotIn("Footer", art["body_html"])

    def test_excerpt_cuts_at_word(self):
        html = "<p>" + "word " * 100 + "</p>"
        out = excerpt(html, limit=50)
        self.assertTrue(out.endswith("…"))
        self.assertLessEqual(len(out), 51)
        self.assertNotIn("<", out)
        self.assertEqual(excerpt("<p>Short.</p>"), "Short.")

    def test_html_to_text(self):
        self.assertEqual(html_to_text("<p>One</p><p></p><p></p><p>Two</p>"), "One\n\nTwo")


if __name__ == "__main__":
    unittest.main()
