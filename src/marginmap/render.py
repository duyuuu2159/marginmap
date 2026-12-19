"""Human-facing proof sheet and clean press copy."""

from __future__ import annotations

import base64
import hashlib
from html import escape
from importlib import resources
import json
from string import Template
from typing import Iterator

from .lexicon import InputError


_LABELS = {
    "en": {
        "index": "Subject index", "desk": "Index proof", "print": "Print index",
        "pages": "pages", "hits": "matches", "hit": "match", "topics": "indexed topics",
        "entries": "Entries", "review": "Review", "see": "See", "also": "See also",
        "search": "Term, alias or excerpt", "clear": "Clear search",
        "aliases": "Aliases", "evidence": "Source excerpts", "none": "No matching entries.",
        "missing": "No pages found", "ambiguous": "Shared alias", "fence": "Unclosed code fence",
        "empty": "No excerpts to show.", "clean": "Nothing to review.",
        "missingHelp": "No accepted occurrence of this topic or its aliases. Check spelling and the review queue. This topic and links to it are omitted from print.",
        "ambiguousHelp": "This spelling belongs to several topics. All its matches are withheld. Assign it to just one topic or replace it with a more specific phrase.",
        "fenceHelp": "The code fence starting here never closes. Markdown filtering skipped the rest of the manuscript. Check the closing delimiter.",
        "candidates": "Candidate topics", "refs": "Referenced by", "topic": "Open topic",
        "page": "Page", "all": "All pages", "line": "Line", "col": "Column",
        "back": "Back to list", "withheld": "withheld", "noPrint": "No indexed pages.",
        "noScript": "Enable JavaScript to review excerpts. The print index is shown below.",
        "redirect": "Matches for this entry are credited to its primary topic.",
        "more": "Show more excerpts", "moreRows": "Show more entries",
    },
    "zh": {
        "index": "主题索引", "desk": "索引校对", "print": "打印索引",
        "pages": "页", "hits": "处命中", "hit": "处命中", "topics": "个已收录主题",
        "entries": "词条", "review": "待校", "see": "见", "also": "参见",
        "search": "搜索主题、别名或原文片段", "clear": "清除搜索",
        "aliases": "别名", "evidence": "原文定位", "none": "未找到匹配的词条。",
        "missing": "未找到页码", "ambiguous": "别名歧义", "fence": "代码块未闭合",
        "empty": "暂无原文片段。", "clean": "没有需要校对的项目。",
        "missingHelp": "正文中没有可归入此主题或别名的命中。请检查拼写和歧义项。打印时将省略此词条及指向它的引用。",
        "ambiguousHelp": "多个主题共用这个名称，相关命中均暂不计入索引。请只保留一个归属，或在词典中换用更具体的短语。",
        "fenceHelp": "此处开启的代码块没有闭合，后续正文已被 Markdown 过滤。请检查结束标记。",
        "candidates": "候选主题", "refs": "被以下词条引用", "topic": "查看词条",
        "page": "页码", "all": "全部页码", "line": "行", "col": "列",
        "back": "返回列表", "withheld": "处待归属", "noPrint": "暂无可编入索引的页码。",
        "noScript": "启用 JavaScript 可校对原文。下方为打印版索引。",
        "redirect": "此词条的命中已归入主词条。",
        "more": "显示更多原文", "moreRows": "显示更多词条",
    },
}


def _labels(lang: str) -> dict[str, str]:
    if lang not in _LABELS:
        raise InputError("lang must be en or zh")
    return _LABELS[lang]


def _print_rows(index: dict, labels: dict[str, str]) -> Iterator[tuple[str, str]]:
    ready = {e["label"] for e in index["entries"] if e["pages"]}
    for entry in index["entries"]:
        if entry["see"] in ready:
            yield entry["label"], f"{labels['see']} {entry['see']}"
        elif entry["pages"]:
            other = [term for term in entry["see_also"] if term in ready]
            suffix = f" · {labels['also']} {', '.join(other)}" if other else ""
            yield entry["label"], entry["ranges"] + suffix


def render_text(index: dict, *, lang: str = "en") -> str:
    """Tab-separated label and display copy; no header, excerpts or dead links."""
    return "".join(f"{name}\t{value}\n" for name, value in _print_rows(index, _labels(lang)))


def _integrity(source: str) -> str:
    digest = hashlib.sha256(source.encode("utf-8")).digest()
    return "sha256-" + base64.b64encode(digest).decode("ascii")


def _resource(name: str) -> str:
    return resources.files(__package__).joinpath(name).read_text(encoding="utf-8")


def render_html(index: dict, *, lang: str = "en") -> str:
    """A single file with no remote assets, requests or persistent storage."""
    labels = _labels(lang).copy()
    if lang == "en":
        for field, metric, singular in (("pages", "pages", "page"),
                                        ("hits", "hits", "match"),
                                        ("topics", "indexed", "indexed topic")):
            if index["summary"][metric] == 1:
                labels[field] = singular
    rows = "".join(
        f"<li><b>{escape(name)}</b> <span>{escape(value)}</span></li>\n"
        for name, value in _print_rows(index, labels)
    )
    if not rows:
        rows = f"<li>{labels['noPrint']}</li>"
    title = escape(index["title"] or labels["index"])
    script, style = _resource("proof.js"), _resource("proof.css")
    data = json.dumps({"report": index, "ui": labels}, ensure_ascii=False, separators=(",", ":"))
    # The HTML parser recognizes closing script tags even inside a JSON string.
    data = data.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    return Template(_resource("proof.html")).substitute(
        **labels, lang=lang, title=title, rows=rows, data=data, style=style, script=script,
        jsHash=_integrity(script), cssHash=_integrity(style),
        pressTitle=f"<h2>{labels['index']}</h2>" if index["title"] else "",
        nPages=index["summary"]["pages"], nTopics=index["summary"]["indexed"],
        nHits=index["summary"]["hits"], nEntries=index["summary"]["entries"],
        nWarnings=index["summary"]["warnings"],
    )
