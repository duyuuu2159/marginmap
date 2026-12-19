from copy import deepcopy
import unittest

from marginmap import InputError, build_index, render_text


def compile_terms(text, *terms):
    return build_index(text, {"terms": list(terms)})


class DictionaryTests(unittest.TestCase):
    def test_alias_hits_grouped_only_on_primary_pages(self):
        out = compile_terms("小舟 boat SHIP\fship", {"label": "小舟", "aliases": ["boat", "ship"]})
        self.assertEqual(out["summary"]["hits"], 4)
        self.assertEqual(out["entries"][0]["ranges"], "1–2")
        self.assertEqual(out["warnings"], [])

    def test_shared_alias_withheld_even_if_shorter_is_known(self):
        out = compile_terms(
            "wood bank, wood, battery, wood bank",
            {"label": "Timber", "aliases": ["wood", "wood bank"]},
            {"label": "Battery", "aliases": ["Wood Bank"]},
        )
        self.assertEqual(out["summary"]["hits"], 2)
        self.assertEqual(out["summary"]["withheld"], 2)
        self.assertEqual(len(out["warnings"]), 1)
        issue = out["warnings"][0]
        self.assertEqual(issue["code"], "ambiguous-alias")
        self.assertEqual(issue["candidates"], ["Battery", "Timber"])
        self.assertEqual([hit["column"] for hit in issue["hits"]], [1, 27])

    def test_conflicting_alias_is_reported_even_when_unused(self):
        out = compile_terms("一二", {"label": "一", "aliases": ["same"]},
                            {"label": "二", "aliases": ["ＳＡＭＥ"]})
        self.assertEqual(out["warnings"][0]["hits"], [])
        self.assertEqual(out["warnings"][0]["candidates"], ["一", "二"])

    def test_alias_colliding_with_a_primary_is_also_ambiguous(self):
        out = compile_terms("潮", {"label": "潮"}, {"label": "浪", "aliases": ["潮"]})
        self.assertEqual(out["summary"]["withheld"], 1)
        self.assertEqual(out["summary"]["hits"], 0)
        self.assertEqual(render_text(out), "")

    def test_redirect_is_a_spelling_but_not_a_duplicate_owner(self):
        out = compile_terms("Foghorn\f雾笛", {"label": "Foghorn", "see": "雾笛"},
                            {"label": "雾笛", "aliases": ["foghorn"]})
        self.assertEqual(out["summary"]["hits"], 2)
        self.assertEqual(out["summary"]["redirects"], 1)
        self.assertEqual(out["warnings"], [])
        self.assertEqual(render_text(out, lang="zh"), "Foghorn\t见 雾笛\n雾笛\t1–2\n")

    def test_missing_reference_lists_its_callers_and_hides_dead_links(self):
        out = compile_terms("A B", {"label": "A", "see_also": ["B", "C"]},
                            {"label": "B"}, {"label": "C"}, {"label": "D", "see": "C"})
        self.assertEqual(out["warnings"], [
            {"code": "missing-term", "label": "C", "referenced_by": ["A", "D"]},
        ])
        self.assertEqual(render_text(out), "A\t1 · See also B\nB\t1\n")

    def test_see_also_cycles_are_legal(self):
        out = compile_terms("潮汐", {"label": "潮", "see_also": ["汐"]},
                            {"label": "汐", "see_also": ["潮"]})
        self.assertEqual(out["warnings"], [])

    def test_read_order_does_not_change_index_or_mutate_dictionary(self):
        terms = [
            {"label": "繁", "aliases": ["x"], "sort": "1"},
            {"label": "茂", "aliases": ["X"], "sort": "1"},
            {"label": "风", "sort": "0"},
        ]
        source = deepcopy(terms)
        out = compile_terms("繁茂风 x", *terms)
        self.assertEqual(source, terms)
        self.assertEqual(out, compile_terms("繁茂风 x", *reversed(terms)))
        self.assertEqual(out["entries"][0]["label"], "风")

    def test_dictionary_json_may_have_utf8_bom(self):
        out = build_index("风", '\ufeff{"terms":[{"label":"风"}]}')
        self.assertEqual(out["summary"]["indexed"], 1)

    def test_duplicate_json_keys_and_invalid_json(self):
        for data in ['{"terms":[{"label":"abc","label":"abc"}]}', '{"terms":[],"terms":[]}', "{"]:
            with self.subTest(data=data), self.assertRaises(InputError):
                build_index("abc", data)

    def test_schema_is_strict(self):
        for invalid in [
            [], {}, {"terms": []}, {"terms": "bad"}, {"terms": [None]},
            {"terms": ["abc"]}, {"terms": [{"label": "q", "alises": ["typo"]}]},
            {"terms": [{"label": "q"}], "version": 7},
            {"terms": [{"label": "a"}], "title": "  "},
            {"terms": [{"label": "a", "sort": 5}]},
            {"terms": [{"label": "a", "aliases": ["A"]}]},
            {"terms": [{"label": "a", "aliases": ["b", "Ｂ"]}]},
            {"terms": [{"label": "a", "aliases": "other"}]},
            {"terms": [{"label": "a", "see_also": {"label": "b"}}]},
            {"terms": [{"label": "ß"}, {"label": "ss"}]},
            {"terms": [{"label": "café"}, {"label": "cafe\u0301"}]},
        ]:
            with self.subTest(invalid=invalid), self.assertRaises(InputError):
                build_index("q", invalid)

    def test_bad_tokens(self):
        for label in [None, "", " a", "a ", "a\nb", "x\tz", "a\u2028z", 7, "\ud800"]:
            with self.subTest(label=label), self.assertRaises(InputError):
                compile_terms("hello", {"label": label})

    def test_broken_references_and_redirects_are_hard_errors(self):
        primary = {"label": "a"}
        redirect = {"label": "b", "see": "a"}
        for extra in [
            {"label": "c", "see": "C"}, {"label": "c", "see": "c"},
            {"label": "c", "see": "b"}, {"label": "c", "see_also": ["b"]},
            {"label": "c", "see_also": ["c"]}, {"label": "c", "see_also": ["a", "a"]},
            {"label": "c", "see": "a", "aliases": ["foo"]},
            {"label": "c", "see": "a", "see_also": ["x"]},
        ]:
            with self.subTest(extra=extra), self.assertRaises(InputError):
                compile_terms("x", primary, redirect, extra)
