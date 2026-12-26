> **Development has moved.** [Open the maintained project](https://github.com/duyuuu2159/opensource-lab/tree/main/kits/marginmap). This repository preserves the original versions and history.

# MarginMap

[简体中文](README.zh-CN.md) · Python 3.10+ · MIT · No runtime dependencies

**A proof sheet for back-of-book indexes.** Give MarginMap a paginated manuscript
and an editorial vocabulary. Get page ranges, a searchable offline concordance,
and a separate review queue. A spelling with two owners gets **neither** page
credit until the editor resolves it.

![Offline proof with a bilingual term, folio filters and highlighted excerpts](docs/proof-en.png)

CLI proof sheets, cross-references and review hints default to Simplified Chinese.
Pass `--lang en` for English. JSON and the read-only `--check` status tokens
(`current` / `stale`) are unchanged; omit `--lang` when running `--check`.

## Try it with a real manuscript

From this source directory, in a virtual environment:

```shell
python -m pip install .
marginmap examples/harbour.md examples/terms.json -o proof.html
marginmap examples/harbour.md examples/terms.json -o index.json
marginmap examples/harbour.md examples/terms.json --check index.json
marginmap examples/workshop.txt examples/workshop.json --first-page 9 -f text --lang en --strict
```

Or install a built wheel offline: `python -m pip install --no-index path/to/marginmap-0.1.0-py3-none-any.whl`.
The examples are in this repository, not in the wheel. `python -m marginmap` is equivalent to `marginmap`.

Open **proof.html** directly, even without a network connection. The original bilingual
field notes in [harbour.md](examples/harbour.md) cover eight folios with a deliberate
gap. The result has **40 accepted occurrences**, including 岸听器 / *shore receiver*
on **14–16, 21**. Two editorial warnings are intentional:

1. On p. 17, *bank* could mean 岸线 or 电池组. Both occurrences go into Review.
   On p. 20, *battery bank* is unambiguous: the longer phrase wins.
2. 校准音 is referenced by 水听器 but appears only inside code. It has no
   indexed pages. The press copy removes the dangling reference.

Choose a folio to narrow the excerpts. Follow **See also** to another entry.
Press `/` to search terms, aliases, page numbers and excerpt text; use
`Esc` to clear, or arrow keys, Home and End in the list. Search is a browser
substring filter, not a second indexing pass. It does not edit the vocabulary.
**Print index** always prints the full ready-to-typeset list, not the current
selection or review notes. Without JavaScript the print list still works.

The shorter [workshop example](examples/workshop.txt) has no warnings. It uses
actual form feeds. Its press copy is:

```text
Door    9, 11
Gate    See Door
Hinge   9–10 · See also Latch
Latch   10
```

## Manuscript contract

Use UTF-8 text, with an optional initial BOM. Supply page numbers, not an estimate
of how many words fit a printed sheet. Choose one pagination scheme:

- **Explicit markers.** Put `<!-- page: 14 -->` on a line by itself before the
  first nonblank content and at every new folio. Numbers are positive ASCII
  integers (at most nine digits), strictly increasing. Gaps are preserved.
- **Form feeds** (U+000C). Start at 1 or pass `--first-page N`. Consecutive
  separators preserve blank pages. One trailing separator followed only by
  whitespace is treated as a terminator, not an additional page.
- **Single leaf.** Without either separator the whole text is one page.

Do not mix markers with form feeds or `--first-page`. Roman numerals, PDFs,
OCR, inferred page breaks and page-title extraction are outside scope.

Files ending in `.md` or `.markdown` use Markdown filtering. Override with
`--plain` or `--markdown`. Fenced code (three or more backticks or tildes,
up to three leading spaces, same character and at least the opening width to
close) and equal-width single-line backtick spans are excluded from matches
**and snippets**. Marker-looking lines inside fences are ignored. An open fence
at EOF creates a warning. This is not a CommonMark parser: headings, indented
code, ordinary HTML/comments, link destinations and other markup remain
searchable; multi-line inline code is not supported. Matches never cross a
line, excluded span or folio boundary.

## Vocabulary

```json
{
  "title": "Harbour notes",
  "terms": [
    {"label": "岸听器", "aliases": ["shore receiver"], "sort": "an", "see_also": ["回声"]},
    {"label": "回声", "sort": "hui"},
    {"label": "Echo", "see": "回声"}
  ]
}
```

- Each **label** is unique after normalization and always matches its own text.
  **aliases** add literal variants, never regexes. Add explicit plurals or
  translations; there is no stemming, word segmentation or automatic translation.
- **see** creates a printed redirect. Its spelling contributes matches to the
  target; it does not take aliases or additional references. **see_also** lists
  related topics without moving matches. References use exact primary labels:
  unknown names, chains and self-links are input errors.
- **sort** overrides the ordering key, e.g. for hand-supplied pinyin. Otherwise
  ordering is by normalized label, not locale collation. All labels, aliases,
  titles and sort keys must be single-line strings with no outer whitespace.
  Duplicate JSON properties and unknown fields are rejected.

### What counts as a match?

MarginMap uses a shared literal trie with failure links. It folds each code point
and its following Unicode marks with NFKD → casefold → NFKD. Runs of same-line
whitespace compare as one space. A match cannot split a folded unit: *Straße*
matches *STRASSE*, but an isolated *s* cannot take half of *ß*. This is not full
grapheme segmentation or locale-specific case mapping.

Most Han ideographs permit substring matches. Elsewhere, adjacent letters,
numbers, marks and underscores are treated as a word: *art* does not match
*artist*, but *LED* matches *LED灯*. Punctuation separates words. The earliest
eligible match wins, then the longest at that start; no overlaps are counted.
A shared spelling is withheld as a whole rather than falling back to a shorter
term. Shared spellings are diagnosed even when absent. The tool finds literal
mentions, not conceptual relevance: an editor still decides what to publish.

## Outputs and checks

| Option | Effect |
| --- | --- |
| `-o PATH` | Infer JSON, HTML or tab-separated press copy from .json, .html/.htm or .txt. Default: JSON on stdout. |
| `-f json\|html\|text` | Explicit format. Text has two fields per line and no header. |
| `--lang en\|zh` | HTML controls and cross-reference words. The source is not translated. |
| `--context N` | Up to 0–240 code points on each side, default 42. Zero still includes the exact matched text. |
| `--strict` | Write output, then return 1 on warnings instead of 0. |
| `--check FILE.json` | Read-only rebuild with saved options. Prints current (0) or stale (1). Omit other flags. |
| `--force` | Replace existing output, never the inputs or symbolic links. Parent directory must exist. |

Exit 2 means an input, usage or I/O error. Diagnostics go to stderr. Output is
staged beside the destination. No-clobber publication on POSIX requires hard-link
support. Files are read into memory; repeated hits can make JSON and HTML large.
The HTML includes all diagnostic evidence even when it is not visible or printed.
Share the **text** output rather than the proof when excerpts must stay private.

A saved `marginmap/1` JSON index contains sorted entries, distinct pages, ranges,
warnings and a replayable edition ID. SHA-256 covers the BOM-free, LF-normalized
manuscript and the parsed, sorted term list including title and sort keys. The
check compares the **entire** regenerated report, including excerpts; it detects
changes outside visible matches as well. It checks freshness, not authorship.
Unicode table differences between Python releases may affect matching.

## Library

```python
from marginmap import build_index, render_html, render_text, verify_index

source = "<!-- page: 27 -->\n风过旧码头，听见一声 echo。"
terms = {"terms": [{"label": "回声", "aliases": ["echo"]}]}
report = build_index(source, terms, markdown=True, context=12)
hit = report["entries"][0]["hits"][0]
line = source.split("\n")[hit["line"] - 1]
assert line[hit["column"] - 1 : hit["end_column"] - 1] == hit["text"]
assert verify_index(source, terms, report)
print(render_text(report))
html = render_html(report, lang="zh")
```

`line` and `column` are one-based Unicode code-point offsets; `end_column` is
exclusive. Strip one initial BOM, normalize CRLF/CR to LF, then split **only**
on LF (Python's `splitlines()` also consumes form feeds). Tabs count as one.
`before` and `after` are display excerpts with optional ellipses, not offsets.

## Contributing

Run `python -m unittest discover -s tests -v` after installation. Tests include
random differential checks against a naive matcher, all subsets of ten folios,
CLI failures, malicious markup as data, packaging resources and replay checks.
For optional browser verification generate `dist/harbour-en.html` and
`dist/harbour-zh.html` with the matching `--lang`, make `playwright-core` available
to Node, point `BROWSER_EXE` at Chromium or Edge, then run
`node tools/check-browser.cjs`. The Python package needs no browser automation
or JavaScript tooling to generate an index.

[MIT license](LICENSE). The two example manuscripts are original material included under the same license.
