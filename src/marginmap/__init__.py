"""MarginMap: offline back-of-book indexes for bilingual editors."""

from .engine import build_index, page_ranges, verify_index
from .lexicon import InputError
from .render import render_html, render_text

__version__ = "0.1.0"

__all__ = ["InputError", "build_index", "page_ranges", "verify_index", "render_html", "render_text"]
