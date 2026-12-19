import unittest

from marginmap import build_index, InputError


def report(text, **options):
    return build_index(text, {"terms": [{"label": "灯"}]}, **options)


class ManuscriptTests(unittest.TestCase):
    def test_explicit_folios_bom_crlf_and_gaps(self):
        text = "\ufeff\n<!-- PAGE: 004 -->\r\n灯\r<!--page: 5-->\r\n灯 灯\n<!-- page: 9 -->\n灯"
        out = report(text)
        self.assertEqual(out["pages"], [4, 5, 9])
        row = out["entries"][0]
        self.assertEqual(row["ranges"], "4–5, 9")
        self.assertEqual([h["line"] for h in row["hits"]], [3, 5, 5, 7])

    def test_embedded_formfeeds_keep_physical_coordinates(self):
        text = "灯\f\f灯\n纸\f灯\f\n"
        out = report(text, first_page=98)
        self.assertEqual(out["pages"], [98, 99, 100, 101])
        self.assertEqual(
            [(h["page"], h["line"], h["column"]) for h in out["entries"][0]["hits"]],
            [(98, 1, 1), (100, 1, 4), (101, 2, 3)],
        )
        self.assertEqual(out["entries"][0]["ranges"], "98, 100–101")

    def test_leading_and_trailing_empty_pages(self):
        out = report("\f灯\f\f")
        self.assertEqual(out["pages"], [1, 2, 3])
        self.assertEqual(out["entries"][0]["pages"], [2])
        self.assertEqual(report("<!-- page: 7 -->\n<!-- page: 9 -->")["pages"], [7, 9])

    def test_page_boundaries_reject_ambiguity(self):
        for source in [
            "灯\n<!-- page: 3 -->\n灯",
            "<!-- page: 4 -->\n灯\n<!-- page: 4 -->",
            "<!-- page: 4 -->\n<!-- page: 3 -->",
            "<!-- page: 4 -->\n灯\f",
            "<!-- page: IV -->\n灯",
            "<!-- page: 0 -->",
            "<!-- page: 1000000000 -->",
            "<!-- page: 1 --> 灯",
        ]:
            with self.subTest(source=source), self.assertRaises(InputError):
                report(source)
        with self.assertRaises(InputError):
            report("<!-- page: 1 -->", first_page=1)
        with self.assertRaises(InputError):
            report("灯\f灯", first_page=999999999)

    def test_reject_malformed_options_and_text(self):
        for options in [
            {"first_page": 0}, {"first_page": True}, {"first_page": "1"},
            {"context": -1}, {"context": 241}, {"context": 1.2}, {"context": False},
            {"markdown": 1},
        ]:
            with self.subTest(options=options), self.assertRaises(InputError):
                report("灯", **options)
        for text in ["", "  \f\n", "\0", "\ud800", None]:
            with self.subTest(text=text), self.assertRaises(InputError):
                report(text)

    def test_fences_skip_markers_and_require_matching_closure(self):
        source = ("<!-- page: 21 -->\n  ~~~~python\n灯\n<!-- page: 44 -->\n"
                  "\x60\x60\x60\n~~~\n~~~~ not an end\n灯\n~~~~~\n灯")
        out = report(source, markdown=True)
        self.assertEqual(out["pages"], [21])
        self.assertEqual(out["warnings"], [])
        self.assertEqual(out["entries"][0]["hits"][0]["line"], 10)
        self.assertEqual(out["summary"]["hits"], 1)

    def test_fence_crosses_formfeed_without_leaking_context(self):
        out = report("灯\n\x60\x60\x60md\n灯\f灯\n\x60\x60\x60\n灯", markdown=True)
        self.assertEqual([h["page"] for h in out["entries"][0]["hits"]], [1, 2])

    def test_unclosed_fence_is_reviewable(self):
        out = report("灯\n~~~\n灯", markdown=True, first_page=7)
        self.assertEqual(out["warnings"], [{"code": "unclosed-fence", "line": 2, "page": 7}])
        self.assertEqual(out["summary"]["hits"], 1)

    def test_inline_code_skipped_not_leaked_or_joined(self):
        source = "灯\x60hidden灯\x60灯 \x60\x60hidden\x60灯\x60\x60 灯"
        out = report(source, markdown=True)
        expected = [1, 11, len(source)]
        self.assertEqual([h["column"] for h in out["entries"][0]["hits"]], expected)
        self.assertNotIn("hidden", str(out))
        self.assertEqual(report(source)["summary"]["hits"], 5)
        self.assertEqual(build_index(source, {"terms": [{"label": "灯灯"}]},
                                     markdown=True)["summary"]["hits"], 0)

    def test_unpaired_or_escaped_tick_is_prose(self):
        for source in ["\x60灯", "\\\x60灯\x60", "\x60\x60灯\x60"]:
            self.assertEqual(report(source, markdown=True)["summary"]["hits"], 1)
