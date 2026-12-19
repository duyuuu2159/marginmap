"""Literal dictionary matching with reversible Unicode offsets."""

from __future__ import annotations

import unicodedata as ud
from collections import deque
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field


def _fold(unit: str) -> str:
    return ud.normalize("NFKD", ud.normalize("NFKD", unit).casefold())


def normalized(text: str) -> tuple[str, dict[int, int]]:
    """Return the search string and valid boundaries back into the source.

    An indexing unit is one code point plus subsequent Unicode marks. Treat a run
    of whitespace as one space. Never expose the interior of a folded unit as a
    boundary, e.g. a term 's' cannot match either half of a folded sharp s.
    """
    result: list[str] = []
    boundaries = {0: 0}
    i = size = 0
    while i < len(text):
        start = i
        i += 1
        if text[start].isspace():
            while i < len(text) and text[i].isspace():
                i += 1
            value = " "
        else:
            while i < len(text) and ud.category(text[i]).startswith("M"):
                i += 1
            value = _fold(text[start:i])
        result.append(value)
        size += len(value)
        boundaries[size] = i
    return "".join(result), boundaries


def key(text: str) -> str:
    return normalized(text)[0]


def _word(ch: str) -> bool:
    """Require boundaries for non-Han words, even beside mixed CJK prose."""
    if ch.isascii():
        return ch.isalnum() or ch == "_"
    return (ch.isalnum() or ud.category(ch).startswith("M")) and not (
        ud.name(ch, "").startswith(("CJK UNIFIED IDEOGRAPH", "CJK COMPATIBILITY IDEOGRAPH"))
        or ch == "〇"
    )


def _boundary(folded: str, position: int) -> bool:
    return position in (0, len(folded)) or not (
        _word(folded[position - 1]) and _word(folded[position])
    )


@dataclass(slots=True)
class _Node:
    edges: dict[str, int] = field(default_factory=dict)
    fail: int = 0
    terminal: str = ""
    suffix: int = 0


class Scanner:
    """Aho–Corasick automaton with one output link per state.

    Keys must already be normalized. Prefix/suffix choices are made only after
    boundary checks; an ineligible longer word cannot eclipse a shorter one.
    """

    def __init__(self, patterns: Iterable[str]) -> None:
        nodes = self.nodes = [_Node()]
        for pattern in patterns:
            state = 0
            for char in pattern:
                edges = nodes[state].edges
                if char not in edges:
                    edges[char] = len(nodes)
                    nodes.append(_Node())
                state = edges[char]
            nodes[state].terminal = pattern

        queue = deque(nodes[0].edges.values())
        while queue:
            state = queue.popleft()
            for char, child in nodes[state].edges.items():
                queue.append(child)
                failure = self._advance(nodes[state].fail, char)
                nodes[child].fail = failure
                nodes[child].suffix = failure if nodes[failure].terminal else nodes[failure].suffix

    def _advance(self, state: int, char: str) -> int:
        while state and char not in self.nodes[state].edges:
            state = self.nodes[state].fail
        return self.nodes[state].edges.get(char, 0)

    def scan(self, text: str) -> Iterator[tuple[int, int, str]]:
        """Yield leftmost-longest, disjoint (start, end, key) in source offsets."""
        folded, boundaries = normalized(text)
        state = 0
        best: dict[int, tuple[int, str]] = {}
        for end, char in enumerate(folded, 1):
            state = self._advance(state, char)
            if end not in boundaries or not _boundary(folded, end):
                continue
            cursor = state if self.nodes[state].terminal else self.nodes[state].suffix
            while cursor:
                term = self.nodes[cursor].terminal
                start = end - len(term)
                if start in boundaries and _boundary(folded, start):
                    # End offsets arrive in increasing order.
                    best[boundaries[start]] = boundaries[end], term
                cursor = self.nodes[cursor].suffix

        position = 0
        while position < len(text):
            if position in best:
                end, term = best[position]
                yield position, end, term
                position = end
            else:
                position += 1
