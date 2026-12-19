import copy
import json
import unittest

from marginmap import InputError, build_index, verify_index


class EditionTests(unittest.TestCase):
    def setUp(self):
        self.source = "海风\nA wave\n\n~~~\ncode\n~~~"
        self.terms = {"terms": [{"label": "海风"}, {"label": "Wave", "sort": "a"}]}
        self.out = build_index(self.source, self.terms, context=0, markdown=True, first_page=22)

    def test_replay_from_json_accepts_line_endings_and_term_reorder(self):
        crlf = "\ufeff" + self.source.replace("\n", "\r\n")
        terms = {"terms": list(reversed(self.terms["terms"]))}
        self.assertTrue(verify_index(crlf, json.dumps(terms), json.dumps(self.out)))

    def test_edits_outside_visible_context_make_an_edition_stale(self):
        self.assertFalse(verify_index(self.source.replace("code", "no text"), self.terms, self.out))
        terms = copy.deepcopy(self.terms)
        terms["terms"][1]["sort"] = "b"
        self.assertFalse(verify_index(self.source, terms, self.out))

    def test_replay_rejects_changed_context_or_type_coercion(self):
        changed = copy.deepcopy(self.out)
        changed["entries"][0]["hits"][0]["after"] = "altered"
        self.assertFalse(verify_index(self.source, self.terms, changed))
        changed = copy.deepcopy(self.out)
        changed["summary"]["pages"] = True
        self.assertFalse(verify_index(self.source, self.terms, changed))

    def test_replay_refuses_unsupported_schema_and_options(self):
        for report in [None, "[]", "oops", {"schema": "marginmap/9"}, {"schema": "marginmap/1"},
                       dict(self.out, options={"paths": []}),
                       dict(self.out, options=dict(self.out["options"], markdown=1))]:
            with self.subTest(report=report), self.assertRaises(InputError):
                verify_index(self.source, self.terms, report)
