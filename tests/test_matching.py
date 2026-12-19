import itertools
import random
import unittest

from marginmap import build_index, page_ranges
from marginmap.matching import Scanner, key, normalized


def hits(source, term, **kwargs):
    return build_index(source, {"terms": [{"label": term}]}, **kwargs)["entries"][0]["hits"]


class MatchingTests(unittest.TestCase):
    def test_latin_word_boundaries(self):
        source = "art artist 2art art2 art_art art-é/art's 重art中 _art"
        self.assertEqual([h["text"] for h in hits(source, "art")], ["art"] * 4)

    def test_embedded_han_and_mixed_edges(self):
        self.assertEqual(len(hits("潮汐潮X潮9", "潮")), 3)
        self.assertEqual(len(hits("LED灯 MiniLED灯 灯LED灯Ａ", "LED灯")), 2)
        self.assertEqual([h["column"] for h in hits("𠀀Art𠀀", "art")], [2])

    def test_compatibility_case_and_codepoint_offsets(self):
        source = "🪶 ＳＴＲＡＳＳＥ Straße STRAẞE"
        matches = hits(source, "strasse")
        self.assertEqual([(h["column"], h["text"]) for h in matches],
                         [(3, "ＳＴＲＡＳＳＥ"), (11, "Straße"), (18, "STRAẞE")])
        for h in matches:
            self.assertEqual(source[h["column"]-1:h["end_column"]-1], h["text"])

    def test_decomposed_accent_and_ligature_do_not_split(self):
        text = "cafe\u0301 Café Cafe caf\uFB01"
        self.assertEqual([h["text"] for h in hits(text, "café")], ["cafe\u0301", "Café"])
        self.assertEqual([h["text"] for h in hits(text, "cafe")], ["Cafe"])
        self.assertEqual([h["text"] for h in hits(text, "caffi")], ["caf\uFB01"])
        self.assertEqual(normalized("ßﬁ"), ("ssfi", {0: 0, 2: 1, 4: 2}))
        self.assertFalse(hits("½", "1"))
        self.assertEqual(hits("½", "1⁄2")[0]["text"], "½")

    def test_whitespace_collapse_retains_original(self):
        match = hits("x\tCOAST\u3000  \tline.", "coast line")[0]
        self.assertEqual(match["text"], "COAST\u3000  \tline")
        self.assertEqual(match["column"], 3)
        self.assertEqual(match["end_column"], 16)
        self.assertFalse(hits("coast\nline", "coast line"))

    def test_literal_not_regular_expression(self):
        self.assertEqual([h["text"] for h in hits("C++ and C+ plus C++", "C++")], ["C++", "C++"])
        self.assertEqual(hits("a b a.*b", "a.*b")[0]["column"], 5)

    def test_leftmost_before_longest_at_later_offset(self):
        scanner = Scanner(["松树", "树影子", "子", "影子"])
        self.assertEqual(list(scanner.scan("松树影子")), [(0, 2, "松树"), (2, 4, "影子")])

    def test_eligible_shorter_when_longer_fails_boundary(self):
        scanner = Scanner(["潮", "潮a", "潮ab"])
        self.assertEqual(list(scanner.scan("潮ABC")), [(0, 1, "潮")])

    def test_clipped_snippets_do_not_change_offsets(self):
        match = hits("123456海风abcdef", "海风", context=2)[0]
        self.assertEqual((match["before"], match["after"]), ("…56", "ab…"))
        zero = hits("123456海风abcdef", "海风", context=0)[0]
        self.assertEqual((zero["before"], zero["after"]), ("", ""))
        self.assertEqual((zero["column"], zero["end_column"]), (7, 9))

    def test_deep_trie_without_recursion(self):
        self.assertEqual(list(Scanner(["波" * 3000]).scan("波" * 3001)), [(0, 3000, "波" * 3000)])

    def test_random_differential_against_naive_editor(self):
        rng = random.Random(49137)
        regions = ["海", "潮", "河", "口", "沙"]
        for _ in range(260):
            terms = {"".join(rng.choices(regions, k=rng.randint(1, 6))) for _ in range(23)}
            text = "".join(rng.choices(regions, k=120))
            expected = []
            pos = 0
            while pos < len(text):
                choices = [t for t in terms if text.startswith(t, pos)]
                if choices:
                    best = max(choices, key=len)
                    expected.append((pos, pos + len(best), best))
                    pos += len(best)
                else:
                    pos += 1
            self.assertEqual(list(Scanner(terms).scan(text)), expected)

    def test_folding_is_reversible_on_every_reported_hit(self):
        rng = random.Random(91013)
        units = ["船", "水域", "Å", "A\u030A", "ß", "ABC", "ＡＢＣ", "𠀀", "㍿", "🇨🇳"]
        scanner = Scanner({key(t) for t in units})
        for _ in range(100):
            text = " ".join(rng.choices(units, k=25))
            found = list(scanner.scan(text))
            self.assertEqual(len(found), 25)
            for start, end, term in found:
                self.assertEqual(key(text[start:end]), term)


class PageRangeTests(unittest.TestCase):
    def test_gaps_and_duplicates(self):
        self.assertEqual(page_ranges([]), "")
        self.assertEqual(page_ranges([5, 1, 2, 5, 9, 10, 11, 4]), "1–2, 4–5, 9–11")

    def test_every_subset_of_ten_pages_round_trips(self):
        for flags in itertools.product((False, True), repeat=10):
            pages = [i + 1 for i, present in enumerate(flags) if present]
            compressed = page_ranges(reversed(pages + pages))
            expanded = []
            for section in compressed.split(", ") if compressed else []:
                limits = list(map(int, section.split("–")))
                expanded.extend(range(limits[0], limits[-1] + 1))
            self.assertEqual(expanded, pages)
