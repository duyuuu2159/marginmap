"""Command line interface and no-clobber file publication."""

from __future__ import annotations

import argparse
import json
import os
import re
from collections import Counter
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from . import __version__, build_index, InputError, render_html, render_text, verify_index


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="marginmap",
        description="从已分页的 UTF-8 书稿和主题词典生成可追溯的书后索引。",
        allow_abbrev=False,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("manuscript", type=Path, help="纯文本或 Markdown 书稿")
    parser.add_argument("dictionary", type=Path, help="主题词典（JSON）")
    parser.add_argument("--check", type=Path, metavar="REPORT.json",
                        help="按已有 JSON 的选项只读复核；current 为 0，stale 为 1")
    parser.add_argument("-o", "--output", type=Path, help="输出文件（默认输出至终端）")
    parser.add_argument("-f", "--format", choices=("json", "html", "text"),
                        help="从 .json、.html 或 .txt 推断；终端默认 JSON")
    parser.add_argument("--lang", choices=("en", "zh"),
                        help="校样、交叉引用和诊断语言（默认中文），不翻译原文")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--markdown", dest="markdown", action="store_true", default=None,
                      help="排除围栏代码块和行内代码（.md/.markdown 自动开启）")
    mode.add_argument("--plain", dest="markdown", action="store_false",
                      help="按纯文本处理，保留代码")
    parser.add_argument("--first-page", type=int, help="指定起始页码，不能与显式页码标记混用")
    parser.add_argument("--context", type=int, metavar="N",
                        help="每处命中前后保留的字符数（0–240，默认 42）")
    parser.add_argument("--strict", action="store_true",
                        help="如有待校项，仍写出报告并返回 1")
    parser.add_argument("--force", action="store_true",
                        help="替换已有报告，禁止覆盖输入或符号链接")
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


def _read(path: Path, role: str, language: str | None) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        if language == "en":
            raise
        if isinstance(exc, UnicodeDecodeError):
            detail = f"字节偏移 {exc.start} 处编码无效，请另存为 UTF-8"
        elif isinstance(exc, FileNotFoundError):
            detail = "未找到文件，请检查路径"
        else:
            detail = "请确认是普通文件且可读取"
        raise InputError(f"{role}读取失败：{detail}（{path}）") from exc


def _review(index: dict) -> str:
    """Summarise the queue on stderr without printing manuscript excerpts."""
    warnings = index["warnings"]
    counts = Counter(item["code"] for item in warnings)
    lines = [f"marginmap: {len(warnings)} 项待校，{index['summary']['withheld']} 处歧义命中暂未编入索引。"]
    if counts["unclosed-fence"]:
        fence = next(item for item in warnings if item["code"] == "unclosed-fence")
        lines.append(f"  代码块未闭合：第 {fence['page']} 页，第 {fence['line']} 行起；请检查结束标记。")
    if counts["ambiguous-alias"]:
        pages = sorted({p for item in warnings if item["code"] == "ambiguous-alias"
                        for p in item["pages"]})
        where = "、".join(map(str, pages[:5])) + (" 等" if len(pages) > 5 else "")
        location = f"（第 {where} 页）" if where else "（暂无命中）"
        lines.append(f"  共用别名 {counts['ambiguous-alias']} 项{location}：请核对词典归属。")
    if counts["missing-term"]:
        lines.append(f"  未找到页码 {counts['missing-term']} 项：请核对词条拼写或检查被过滤的代码。")
    lines.append("  打开 HTML 校样的“待校”列表，或查看 JSON 的 warnings 字段。")
    return "\n".join(lines)


def _hint(exc: Exception) -> str:
    message = str(exc)
    if isinstance(exc, FileNotFoundError):
        return "输出目录不存在，请先创建目录"
    if isinstance(exc, PermissionError):
        return "没有写入权限，请检查输出目录"
    if isinstance(exc.__cause__, json.JSONDecodeError):
        error = exc.__cause__
        return f"JSON 格式错误：第 {error.lineno} 行，第 {error.colno} 列，请检查引号和逗号"
    if message.startswith("invalid dictionary JSON:"):
        return "词典 JSON 格式错误：" + message.partition(": ")[2]
    match = re.fullmatch(r"line (\d+): (.+)", message)
    where = f"书稿第 {match[1]} 行：" if match else ""
    if match:
        message = match[2]
    hints = {
        "refusing to overwrite an input": "拒绝覆盖书稿或词典，请更换输出路径",
        "refusing to write to a symbolic link": "拒绝写入符号链接，请指定普通文件",
        "destination is not a regular file": "输出目标必须是普通文件",
        "output exists; choose another destination or use --force": "报告已存在，请换名；确认替换时才使用 --force",
        "context must be an integer from 0 to 240": "--context 必须是 0–240 的整数",
        "first_page must be an integer from 1 to 999999999": "--first-page 必须是 1–999999999 的整数",
        "terms: expected a nonempty array": "词典的 terms 必须是非空数组，至少添加一个带 label 的词条",
        "empty manuscript": "书稿为空，请选择包含正文的 UTF-8 文件",
        "expected a text manuscript without NUL bytes": "书稿含空字符，请检查是否误用了 UTF-16 编码",
        "page markers cannot be mixed with form feeds or --first-page": "显式页码标记不能和换页符或 --first-page 混用",
        "page numbers must increase strictly": "页码必须严格递增，不能重复或倒退",
        "content before first page marker": "首页标记前已有正文，请把页码标记移到正文之前",
        "expected <!-- page: N --> with N from 1 to 999999999": "请单独写一行 <!-- page: N -->，N 为 1–9 位正整数",
        "expected a marginmap/1 report": "请提供 marginmap/1 格式的 JSON 索引报告，而非词典",
        "invalid report options": "报告中的生成选项无效，请重新生成 JSON 索引",
    }
    return where + hints.get(message, message)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stderr, sys.stdout):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    args = _parser().parse_args(argv)
    if args.check and (args.output or args.format or args.lang or args.markdown is not None
                       or args.first_page is not None or args.context is not None
                       or args.strict or args.force):
        _parser().error("--check 使用已保存的选项，不能再指定生成或输出参数")
    fmt = args.format
    if fmt is None:
        if args.output is None:
            fmt = "json"
        else:
            fmt = {".txt": "text", ".html": "html", ".htm": "html",
                   ".json": "json"}.get(args.output.suffix.lower())
            if not fmt:
                _parser().error("无法根据后缀推断格式，请加 --format json、html 或 text")
    markdown = args.markdown
    if markdown is None:
        markdown = args.manuscript.suffix.lower() in {".md", ".markdown"}
    try:
        source = _read(args.manuscript, "书稿", args.lang)
        terms = _read(args.dictionary, "词典", args.lang)
        if args.check:
            current = verify_index(source, terms, _read(args.check, "待复核报告", args.lang))
            print("current" if current else "stale")
            return 0 if current else 1
        index = build_index(
            source, terms, markdown=markdown, first_page=args.first_page,
            context=42 if args.context is None else args.context,
        )
        if fmt == "html":
            output = render_html(index, lang=args.lang or "zh")
        elif fmt == "text":
            output = render_text(index, lang=args.lang or "zh")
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
            if args.lang == "en":
                print(f"marginmap: {summary['warnings']} warning(s), "
                      f"{summary['withheld']} ambiguous match(es) withheld. "
                      "Inspect HTML or JSON for details.", file=sys.stderr)
            else:
                print(_review(index), file=sys.stderr)
            if args.strict:
                return 1
        return 0
    except (OSError, ValueError) as exc:
        message = str(exc) if args.lang == "en" else _hint(exc)
        print(f"marginmap: {message}", file=sys.stderr)
        return 2
