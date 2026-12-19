"""Command line interface and no-clobber file publication."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from . import __version__, build_index, InputError, render_html, render_text, verify_index


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="marginmap",
        description="Create a traceable back-of-book index from paginated UTF-8 text.",
        allow_abbrev=False,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("manuscript", type=Path, help="text or Markdown manuscript")
    parser.add_argument("dictionary", type=Path, help="term list (JSON)")
    parser.add_argument("--check", type=Path, metavar="REPORT.json",
                        help="replay the options saved in a JSON index; 0 current, 1 stale")
    parser.add_argument("-o", "--output", type=Path, help="destination (default: stdout)")
    parser.add_argument("-f", "--format", choices=("json", "html", "text"),
                        help="default: infer from .json, .html, .txt or use JSON on stdout")
    parser.add_argument("--lang", choices=("en", "zh"),
                        help="HTML and text interface language (default: en)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--markdown", dest="markdown", action="store_true", default=None,
                      help="ignore fenced code and single-line code spans (auto for .md/.markdown)")
    mode.add_argument("--plain", dest="markdown", action="store_false",
                      help="disable Markdown filtering")
    parser.add_argument("--first-page", type=int, help="first folio for plain/form-feed inputs")
    parser.add_argument("--context", type=int, metavar="N",
                        help="characters on each side of a hit (0–240; default: 42)")
    parser.add_argument("--strict", action="store_true",
                        help="return 1 after writing a report with editorial warnings")
    parser.add_argument("--force", action="store_true",
                        help="replace an existing output file (never inputs or symbolic links)")
    return parser


def _publish(path: Path, data: bytes, inputs: tuple[Path, Path], force: bool) -> None:
    if path.is_symlink():
        raise InputError("refusing to write to a symbolic link")
    if path.exists():
        if any(path.samefile(source) for source in inputs):
            raise InputError("refusing to overwrite an input")
        if not path.is_file():
            raise InputError("destination is not a regular file")
        if not force:
            raise InputError("output exists; choose another destination or use --force")

    with NamedTemporaryFile(dir=path.parent, prefix=".marginmap-", delete=False) as tmp:
        stage = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.close()
            if force:
                os.replace(stage, path)
            elif os.name == "nt":
                # Unlike its POSIX counterpart, rename on Windows refuses an
                # existing destination even if it appeared after validation.
                os.rename(stage, path)
            else:
                os.link(stage, path)
        finally:
            tmp.close()
            stage.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.check and (args.output or args.format or args.lang or args.markdown is not None
                       or args.first_page is not None or args.context is not None
                       or args.strict or args.force):
        _parser().error("--check uses the saved options; omit build and output flags")
    fmt = args.format
    if fmt is None:
        if args.output is None:
            fmt = "json"
        else:
            fmt = {".txt": "text", ".html": "html", ".htm": "html",
                   ".json": "json"}.get(args.output.suffix.lower())
            if not fmt:
                _parser().error("unknown output extension; specify --format")
    markdown = args.markdown
    if markdown is None:
        markdown = args.manuscript.suffix.lower() in {".md", ".markdown"}
    try:
        source = args.manuscript.read_text(encoding="utf-8")
        terms = args.dictionary.read_text(encoding="utf-8")
        if args.check:
            current = verify_index(source, terms, args.check.read_text(encoding="utf-8"))
            print("current" if current else "stale")
            return 0 if current else 1
        index = build_index(
            source, terms, markdown=markdown, first_page=args.first_page,
            context=42 if args.context is None else args.context,
        )
        if fmt == "html":
            output = render_html(index, lang=args.lang or "en")
        elif fmt == "text":
            output = render_text(index, lang=args.lang or "en")
        else:
            output = json.dumps(index, ensure_ascii=False, indent=2) + "\n"
        data = output.encode("utf-8")
        if args.output is not None:
            _publish(args.output, data, (args.manuscript, args.dictionary), args.force)
        else:
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()
        summary = index["summary"]
        if summary["warnings"]:
            print(f"marginmap: {summary['warnings']} warning(s), "
                  f"{summary['withheld']} ambiguous match(es) withheld. "
                  "Inspect HTML or JSON for details.", file=sys.stderr)
            if args.strict:
                return 1
        return 0
    except (OSError, ValueError) as exc:
        print(f"marginmap: {exc}", file=sys.stderr)
        return 2
