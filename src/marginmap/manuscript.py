"""Pagination and a deliberately narrow, source-preserving Markdown filter."""

from __future__ import annotations

import re
from collections.abc import Iterator

from .lexicon import InputError

_MARKER = re.compile(r"[ \t]*<!--[ \t]*page[ \t]*:[ \t]*([0-9]{1,9})[ \t]*-->[ \t]*", re.I)
_MARKER_PREFIX = re.compile(r"[ \t]*<!--[ \t]*page[ \t]*:", re.I)
_FENCE = re.compile(r" {0,3}([~]{3,}|[\x60]{3,})(.*)")
_TICKS = re.compile(r"[\x60]+")
_MAX_PAGE = 999_999_999


def _prose(line: str) -> Iterator[tuple[int, str]]:
    """Skip equal-width inline code runs; unmatched runs are literal text.

    Precomputing the next equal-width run avoids repeatedly traversing a line
    full of unmatched backticks. A backslash escapes an opener, not a closer.
    """
    runs = list(_TICKS.finditer(line))
    following: dict[int, int] = {}
    closers: dict[int, int] = {}
    for i in reversed(range(len(runs))):
        width = runs[i].end() - runs[i].start()
        if width in following:
            closers[i] = following[width]
        following[width] = i
    begin = 0
    for i, run in enumerate(runs):
        if run.start() < begin or i not in closers:
            continue
        slash = run.start()
        while slash and line[slash - 1] == "\\":
            slash -= 1
        if (run.start() - slash) % 2:
            continue
        if begin < run.start():
            yield begin, line[begin:run.start()]
        begin = runs[closers[i]].end()
    if begin < len(line):
        yield begin, line[begin:]


def clean_source(manuscript: str) -> str:
    """Apply the same text canonicalization to evidence and edition IDs."""
    if not isinstance(manuscript, str) or "\0" in manuscript:
        raise InputError("expected a text manuscript without NUL bytes")
    text = manuscript.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        raise InputError("empty manuscript")
    if any(0xD800 <= ord(c) <= 0xDFFF for c in text):
        raise InputError("manuscript contains an unpaired surrogate")

    return text


def fragments(
    text: str, *, markdown: bool, first_page: int | None,
    pages: list[int], warnings: list[dict],
) -> Iterator[tuple[int, int, int, str]]:
    """Yield page, physical line, column (both one-based) and visible source."""
    if first_page is not None and (type(first_page) is not int or not 1 <= first_page <= _MAX_PAGE):
        raise InputError("first_page must be an integer from 1 to 999999999")
    formfeeds = "\f" in text
    if formfeeds:
        # Page extractors often emit a final separator. Preserve intervening
        # empty pages but do not invent another folio for the terminator.
        prefix, _, tail = text.rpartition("\f")
        if not tail.strip():
            text = prefix

    page = first_page or 1
    explicit = False
    material = 0
    fence: tuple[str, int, int, int] | None = None
    for number, physical in enumerate(text.split("\n"), start=1):
        column = 1
        for part, line in enumerate(physical.split("\f")):
            if part:
                page += 1
                if page > _MAX_PAGE:
                    raise InputError(f"line {number}: page number exceeds {_MAX_PAGE}")
                pages.append(page)
            base = column
            column += len(line) + 1

            if fence is None and _MARKER_PREFIX.match(line):
                marker = _MARKER.fullmatch(line)
                if not marker or int(marker[1]) == 0:
                    raise InputError(f"line {number}: expected <!-- page: N --> with N from 1 to {_MAX_PAGE}")
                if formfeeds or first_page is not None:
                    raise InputError("page markers cannot be mixed with form feeds or --first-page")
                if not explicit and material:
                    raise InputError(f"line {material}: content before first page marker")
                current = int(marker[1])
                if explicit and current <= page:
                    raise InputError(f"line {number}: page numbers must increase strictly")
                explicit, page = True, current
                pages.append(page)
                continue

            if not explicit and not pages:
                if not line.strip() and not formfeeds:
                    continue
                pages.append(page)
                material = number

            if not line.strip():
                continue
            if markdown:
                match = _FENCE.fullmatch(line)
                if fence is not None:
                    char, width, _, _ = fence
                    if (match and match[1][0] == char and len(match[1]) >= width
                            and not match[2].strip(" \t")):
                        fence = None
                    continue
                if match and (match[1][0] == "~" or "\x60" not in match[2]):
                    fence = match[1][0], len(match[1]), page, number
                    continue
                for offset, fragment in _prose(line):
                    yield page, number, base + offset, fragment
            else:
                yield page, number, base, line

    if fence is not None:
        warnings.append({"code": "unclosed-fence", "page": fence[2], "line": fence[3]})
