import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import marginmap
from marginmap.cli import _publish


class CliTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "初稿.md"
        self.source.write_bytes("灯 \x60灯\x60".encode("utf-8"))
        self.terms = self.root / "terms.json"
        self.terms.write_bytes(b'{"terms":[{"label":"\\u706f"}]}')

    def invoke(self, *args, rc=0):
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONPATH"] = str(Path(marginmap.__file__).resolve().parents[1])
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "marginmap", self.source, self.terms, *args],
            cwd=self.root, env=env, capture_output=True, timeout=15,
        )
        self.assertEqual(proc.returncode, rc, proc.stderr)
        self.assertNotIn(b"Traceback", proc.stderr)
        return proc.stdout.decode(), proc.stderr.decode()

    def test_json_stdout_and_markdown_auto(self):
        data, err = self.invoke()
        self.assertEqual(err, "")
        self.assertEqual(json.loads(data)["summary"]["hits"], 1)
        self.assertIn("灯", data)
        plain, _ = self.invoke("--plain")
        self.assertEqual(json.loads(plain)["summary"]["hits"], 2)

    def test_strict_writes_report_before_exit_one(self):
        self.source.write_bytes(b"lantern")
        data, err = self.invoke("--strict", "-o", "report.html", "--lang", "zh", rc=1)
        self.assertEqual(data, "")
        self.assertIn("1 项待校", err)
        self.assertIn("未找到页码", (self.root / "report.html").read_text(encoding="utf-8"))
        self.assertIn("未找到页码 1 项", self.invoke()[1])

    def test_language_changes_presentation_not_json_or_replay(self):
        self.terms.write_text('{"terms":[{"label":"灯"},{"label":"光","see":"灯"}]}', encoding="utf-8")
        self.assertIn("光\t见 灯", self.invoke("-f", "text")[0])
        self.assertIn("光\tSee 灯", self.invoke("-f", "text", "--lang", "en")[0])
        self.assertIn("索引校对", self.invoke("-f", "html")[0])
        self.assertEqual(self.invoke()[0], self.invoke("--lang", "en")[0])
        self.invoke("-o", "副本.json")
        self.assertEqual(self.invoke("--check", "副本.json")[0].strip(), "current")

    def test_actionable_review_keeps_manuscript_out_of_stderr(self):
        self.source.write_text("<!-- page: 17 -->\n秘密正文 灯\n```\n语句", encoding="utf-8")
        self.terms.write_text('{"terms":[{"label":"甲","aliases":["灯"]},'
                              '{"label":"乙","aliases":["灯"]}]}', encoding="utf-8")
        raw, err = self.invoke("--strict", rc=1)
        self.assertEqual(json.loads(raw)["summary"]["withheld"], 1)
        self.assertIn("第 17 页，第 3 行", err)
        self.assertIn("共用别名 1 项（第 17 页）", err)
        self.assertIn("未找到页码 2 项", err)
        self.assertNotIn("秘密正文", err)
        self.assertIn("4 warning(s)", self.invoke("--lang", "en")[1])

    def test_bad_pagination_and_encoding_identify_location(self):
        self.source.write_text("<!-- page: 12 -->\n灯\n<!-- page: 12 -->", encoding="utf-8")
        self.assertIn("书稿第 3 行：页码必须严格递增", self.invoke(rc=2)[1])
        self.source.write_bytes(b"abc\xff")
        self.assertIn("书稿读取失败：字节偏移 3", self.invoke(rc=2)[1])
        self.source.write_bytes(b"test")
        self.terms.write_bytes(b"\xff")
        self.assertIn("词典读取失败", self.invoke(rc=2)[1])

    def test_bad_dictionary_json_identifies_syntax_error(self):
        self.terms.write_text('{\n"terms": [\n}', encoding="utf-8")
        self.assertIn("JSON 格式错误：第 3 行，第 1 列", self.invoke(rc=2)[1])

    def test_inferred_text_and_explicit_format(self):
        self.invoke("-o", "press.TXT")
        self.assertEqual((self.root / "press.TXT").read_bytes(), "灯\t1\n".encode())
        self.invoke("-o", "index.odd", rc=2)
        self.invoke("-o", "index.odd", "--format", "json")
        self.assertEqual(json.loads((self.root / "index.odd").read_bytes())["schema"], "marginmap/1")

    def test_existing_destination_requires_force(self):
        path = self.root / "edition.json"
        path.write_bytes(b"original")
        self.invoke("-o", path, rc=2)
        self.assertEqual(path.read_bytes(), b"original")
        self.invoke("-o", path, "--force")
        self.assertEqual(json.loads(path.read_bytes())["summary"]["hits"], 1)
        self.assertEqual(list(self.root.glob(".marginmap-*")), [])

    def test_inputs_and_hardlinks_are_protected_even_with_force(self):
        target = self.root / "alias.json"
        os.link(self.source, target)
        for path in (target, self.terms, self.source):
            prior = path.read_bytes()
            self.invoke("-f", "json", "-o", path, "--force", rc=2)
            self.assertEqual(path.read_bytes(), prior)

    def test_malformed_inputs_do_not_damage_existing_report(self):
        path = self.root / "edition.json"
        path.write_bytes(b"original")
        for invalid in (b"\xff", b"not-json", b'{"terms": []}'):
            self.terms.write_bytes(invalid)
            _, err = self.invoke("-o", path, "--force", rc=2)
            self.assertIn("marginmap:", err)
            self.assertEqual(path.read_bytes(), b"original")

    def test_missing_or_invalid_output_directory(self):
        self.invoke("-o", self.root / "missing" / "test.html", rc=2)
        self.invoke("-o", self.root, "-f", "html", "--force", rc=2)

    def test_check_is_read_only_and_replays_saved_options(self):
        target = self.root / "proof.json"
        self.invoke("--context", "0", "--first-page", "24", "-o", target)
        original = target.read_bytes()
        self.assertEqual(self.invoke("--check", target)[0].strip(), "current")
        self.source.write_bytes("灯".encode())
        self.assertEqual(self.invoke("--check", target, rc=1)[0].strip(), "stale")
        self.invoke("--check", target, "--context", "0", rc=2)
        self.invoke("--check", self.terms, rc=2)
        self.assertEqual(target.read_bytes(), original)

    def test_write_failure_removes_only_staging_file(self):
        target = self.root / "index.json"
        target.write_bytes(b"prior")
        with patch("marginmap.cli.os.replace", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                _publish(target, b"new", (self.source, self.terms), True)
        self.assertEqual(target.read_bytes(), b"prior")
        self.assertEqual(list(self.root.glob(".marginmap-*")), [])
