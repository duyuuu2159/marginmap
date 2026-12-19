import base64
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unittest

from marginmap import InputError, build_index, render_html, render_text

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.urls = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        for attr, value in attrs:
            if attr in {"src", "href", "action", "poster"}:
                self.urls.append(value)


class RenderingTests(unittest.TestCase):
    def setUp(self):
        self.source = (EXAMPLES / "harbour.md").read_text(encoding="utf-8")
        self.terms = (EXAMPLES / "terms.json").read_text(encoding="utf-8")
        self.report = build_index(self.source, self.terms, markdown=True)

    def test_reference_edition(self):
        self.assertEqual(self.report["summary"], {
            "entries": 17, "indexed": 15, "pages": 8, "hits": 40,
            "warnings": 2, "withheld": 2, "redirects": 1,
        })
        self.assertEqual(self.report["pages"], [14, 15, 16, 17, 19, 20, 21, 22])
        self.assertEqual(self.report["entries"][0]["ranges"], "14–16, 21")
        self.assertEqual(self.report["warnings"][1]["referenced_by"], ["水听器"])

    def test_every_accepted_and_withheld_quote_replays_against_source(self):
        lines = self.source.split("\n")
        for entry in self.report["entries"] + self.report["warnings"]:
            for h in entry.get("hits", ()):
                original = lines[h["line"] - 1][h["column"] - 1:h["end_column"] - 1]
                self.assertEqual(original, h["text"])

    def test_generated_html_round_trips_and_is_deterministic(self):
        report = render_html(self.report, lang="zh")
        self.assertEqual(report, render_html(self.report, lang="zh"))
        data = re.search(r'<script type="application/json" id="data">(.*?)</script>', report, re.S)
        self.assertEqual(json.loads(data[1])["report"], self.report)
        self.assertIn('lang="zh"', report)
        self.assertIn("打印索引", report)
        self.assertNotIn(str(EXAMPLES), report)

    def test_hostile_markup_is_text_not_active_content(self):
        weird = '</script><img src="x" onerror="throw 1"><script>$title & 📝'
        out = build_index(weird, {"title": weird, "terms": [{"label": weird}]})
        html = render_html(out)
        parser = Tags()
        parser.feed(html)
        self.assertEqual(parser.tags.count("script"), 2)
        self.assertNotIn("img", parser.tags)
        self.assertEqual(parser.urls, [])
        self.assertNotIn(weird, html)
        self.assertNotIn("innerHTML", html)
        self.assertIn("&lt;/script&gt;", html)

    def test_csp_matches_inline_styles_and_code(self):
        html = render_html(self.report)
        for tag in ["style", "script"]:
            source = re.search(f"<{tag}>(.*?)</{tag}>", html, re.S)[1]
            digest = base64.b64encode(hashlib.sha256(source.encode()).digest()).decode()
            self.assertIn(f"{tag}-src 'sha256-{digest}'", html)
        self.assertIn("default-src 'none'", html)

    def test_press_copy_and_text_do_not_print_dead_links(self):
        html = render_html(self.report, lang="zh")
        press = re.search(r'<section id="press">(.*?)</section>', html, re.S)[1]
        self.assertEqual(press.count("<li>"), 16)
        self.assertNotIn("校准音", press)
        self.assertNotIn("校准音", render_text(self.report))
        self.assertIn("见 听音记录", press)
        self.assertNotIn("岸听器交给", press)

    def test_invalid_language(self):
        for render in (render_html, render_text):
            with self.assertRaises(InputError):
                render(self.report, lang="not-a-language")

    def test_english_form_feed_example(self):
        report = build_index((EXAMPLES / "workshop.txt").read_text(encoding="utf-8"),
                             (EXAMPLES / "workshop.json").read_text(encoding="utf-8"), first_page=9)
        self.assertEqual(report["warnings"], [])
        self.assertEqual(render_text(report),
                         "Door\t9, 11\nGate\tSee Door\nHinge\t9–10 · See also Latch\nLatch\t10\n")
