"""Strict, order-independent validation of editorial term lists."""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from typing import Any

from .matching import key


class InputError(ValueError):
    """The manuscript, vocabulary or options violate the input contract."""


@dataclass(frozen=True, slots=True)
class Term:
    label: str
    aliases: tuple[str, ...]
    sort: str
    see: str | None
    see_also: tuple[str, ...]


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    record: dict[str, Any] = {}
    for name, value in pairs:
        if name in record:
            raise InputError(f"duplicate JSON property {name!r}")
        record[name] = value
    return record


def _fields(item: Any, allowed: set[str], where: str) -> None:
    if not isinstance(item, dict) or not all(isinstance(k, str) for k in item):
        raise InputError(f"{where}: expected an object with string keys")
    unknown = item.keys() - allowed
    if unknown:
        raise InputError(f"{where}: unknown field {min(unknown)!r}")


def _string(item: Any, where: str) -> str:
    if (not isinstance(item, str) or not item or item.strip() != item
            or any(unicodedata.category(ch) in {"Cc", "Cs", "Zl", "Zp"} for ch in item)):
        raise InputError(f"{where}: expected a nonempty single-line string without outer whitespace")
    return item


def _labels(items: Any, where: str) -> tuple[str, ...]:
    if not isinstance(items, list):
        raise InputError(f"{where}: expected an array of strings")
    labels = tuple(_string(item, where) for item in items)
    if len({key(label) for label in labels}) < len(labels):
        raise InputError(f"{where}: duplicate after normalization")
    return labels


def parse_json(text: str, where: str) -> Any:
    try:
        return json.loads(text.removeprefix("\ufeff"), object_pairs_hook=_unique)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise InputError(f"invalid {where} JSON: {exc}") from exc


def parse_dictionary(data: str | dict[str, Any]) -> tuple[str, list[Term]]:
    if isinstance(data, str):
        data = parse_json(data, "dictionary")
    _fields(data, {"title", "terms"}, "dictionary")
    title = _string(data["title"], "title") if "title" in data else ""
    raw = data.get("terms")
    if not isinstance(raw, list) or not raw:
        raise InputError("terms: expected a nonempty array")

    catalog: dict[str, Term] = {}
    seen: dict[str, str] = {}
    for index, item in enumerate(raw):
        loc = f"terms[{index}]"
        _fields(item, {"label", "aliases", "sort", "see", "see_also"}, loc)
        label = _string(item.get("label"), f"{loc}.label")
        normalized = key(label)
        if normalized in seen:
            raise InputError(f"{loc}: {label!r} collides with label {seen[normalized]!r}")
        seen[normalized] = label
        aliases = _labels(item.get("aliases", []), f"{loc}.aliases")
        if normalized in map(key, aliases):
            raise InputError(f"{loc}: aliases repeat label {label!r}")
        see = _string(item["see"], f"{loc}.see") if "see" in item else None
        related = _labels(item.get("see_also", []), f"{loc}.see_also")
        if see and (aliases or related):
            raise InputError(f"{loc}: a see redirect cannot have aliases or see_also")
        sort = _string(item.get("sort", label), f"{loc}.sort")
        catalog[label] = Term(label, aliases, sort, see, related)

    for term in catalog.values():
        for label in ((term.see,) if term.see else term.see_also):
            if label not in catalog:
                raise InputError(f"{term.label!r}: unknown reference {label!r}")
            if label == term.label or catalog[label].see is not None:
                raise InputError(f"{term.label!r}: reference must point to another primary label")
    return title, sorted(catalog.values(), key=lambda term: (key(term.sort), key(term.label)))
