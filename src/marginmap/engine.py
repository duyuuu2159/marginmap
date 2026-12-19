"""Compile a manuscript and a term dictionary into an auditable JSON object."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict
import hashlib
import json
from typing import Any

from .lexicon import InputError, parse_dictionary, parse_json
from .manuscript import clean_source, fragments
from .matching import Scanner, key


def _canonical(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False)


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def page_ranges(pages: Iterable[int]) -> str:
    """Format distinct positive page numbers; never bridge a missing folio."""
    ordered = sorted(set(pages))
    if not ordered:
        return ""
    ranges: list[str] = []
    first = last = ordered[0]
    for number in ordered[1:]:
        if number != last + 1:
            ranges.append(str(first) if first == last else f"{first}–{last}")
            first = number
        last = number
    ranges.append(str(first) if first == last else f"{first}–{last}")
    return ", ".join(ranges)


def _evidence(page: int, line: int, base: int, source: str,
              start: int, end: int, radius: int) -> dict:
    left = max(0, start - radius)
    right = end + radius
    return {
        "page": page, "line": line, "column": base + start, "end_column": base + end,
        "before": ("…" if radius and left else "") + source[left:start],
        "text": source[start:end],
        "after": source[end:right] + ("…" if radius and right < len(source) else ""),
    }


def _locations(hits: list[dict]) -> dict:
    pages = sorted({hit["page"] for hit in hits})
    return {"pages": pages, "ranges": page_ranges(pages), "hits": hits}


def build_index(manuscript: str, dictionary: str | dict[str, Any], *,
                markdown: bool = False, first_page: int | None = None,
                context: int = 42) -> dict[str, Any]:
    """Build a self-contained, JSON-serializable index (schema marginmap/1).

    Offsets refer to the original text after BOM removal and newline folding,
    never to normalized keys. See redirects contribute to the primary label.
    Shared aliases go to a review queue, not to any candidate's page list.
    """
    if type(context) is not int or not 0 <= context <= 240:
        raise InputError("context must be an integer from 0 to 240")
    if not isinstance(markdown, bool):
        raise InputError("markdown must be true or false")
    title, terms = parse_dictionary(dictionary)
    manuscript = clean_source(manuscript)

    owners: dict[str, set[str]] = defaultdict(set)
    spelling: dict[str, str] = {}
    references: dict[str, list[str]] = defaultdict(list)
    for term in terms:
        for form in (term.label, *term.aliases):
            pattern = key(form)
            spelling.setdefault(pattern, form)
            owners[pattern].add(term.see or term.label)
        for target in ((term.see,) if term.see else term.see_also):
            references[target].append(term.label)

    pages: list[int] = []
    warnings: list[dict] = []
    matches: dict[str, list[dict]] = defaultdict(list)
    withheld: dict[str, list[dict]] = defaultdict(list)
    scanner = Scanner(owners)
    for page, line, column, fragment in fragments(
        manuscript, markdown=markdown, first_page=first_page, pages=pages, warnings=warnings,
    ):
        for start, end, pattern in scanner.scan(fragment):
            hit = _evidence(page, line, column, fragment, start, end, context)
            candidates = owners[pattern]
            if len(candidates) == 1:
                matches[next(iter(candidates))].append(hit)
            else:
                withheld[pattern].append(hit)

    for pattern, candidates in owners.items():
        if len(candidates) > 1:
            warnings.append({
                "code": "ambiguous-alias", "alias": spelling[pattern],
                "candidates": sorted(candidates, key=key), **_locations(withheld[pattern]),
            })

    entries: list[dict] = []
    for term in terms:
        hits = matches[term.label]
        if not hits and term.see is None:
            warnings.append({
                "code": "missing-term", "label": term.label,
                "referenced_by": references[term.label],
            })
        entries.append({
            "label": term.label, "aliases": list(term.aliases), "see": term.see,
            "see_also": list(term.see_also), **_locations(hits),
        })

    return {
        "schema": "marginmap/1",
        "title": title,
        "options": {"markdown": markdown, "context": context, "first_page": first_page},
        "edition": {
            "source_sha256": _digest(manuscript),
            "terms_sha256": _digest(_canonical([title, [asdict(term) for term in terms]])),
        },
        "pages": pages,
        "entries": entries,
        "warnings": warnings,
        "summary": {
            "pages": len(pages),
            "entries": len(entries),
            "indexed": sum(bool(e["pages"]) for e in entries),
            "redirects": sum(bool(e["see"]) for e in entries),
            "hits": sum(map(len, matches.values())),
            "withheld": sum(map(len, withheld.values())),
            "warnings": len(warnings),
        },
    }


def verify_index(manuscript: str, dictionary: str | dict[str, Any],
                 report: str | dict[str, Any]) -> bool:
    """Replay the saved build against current inputs. This is not a signature."""
    if isinstance(report, str):
        report = parse_json(report, "report")
    if not isinstance(report, dict) or report.get("schema") != "marginmap/1":
        raise InputError("expected a marginmap/1 report")
    options = report.get("options")
    if not isinstance(options, dict) or set(options) != {"context", "markdown", "first_page"}:
        raise InputError("invalid report options")
    expected = build_index(manuscript, dictionary, **options)
    try:
        return _canonical(report) == _canonical(expected)
    except (TypeError, ValueError, RecursionError) as exc:
        raise InputError(f"invalid report: {exc}") from exc
