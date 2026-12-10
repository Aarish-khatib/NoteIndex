#!/usr/bin/env python3
"""End-to-end tests for NoteIndex. Run: python tests/test_noteindex.py -v"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "noteindex.py"
PY = sys.executable


def run_tool(
    *args: object,
    cwd: Path | None = None,
    env_extra: dict[str, str] | None = None,
    timeout: int = 240,
):
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [PY, str(SCRIPT), *[str(arg) for arg in args]],
        cwd=str(cwd or ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=timeout,
    )


class TestNoteIndex(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ni_test_"))
        self.db = self.tmp / "notes.db"

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _index(self, *paths, ext=None, max_mb=None):
        args = ["index"]
        if ext:
            for e in ext:
                args.extend(["--ext", e])
        if max_mb is not None:
            args.extend(["--max-mb", str(max_mb)])
        args.extend([str(p) for p in paths])
        args.extend(["--db", str(self.db)])
        return run_tool(*args)

    def _search(self, query, *, ext=None, limit=None, any_mode=False, json_mode=False):
        args = ["search", query, "--db", str(self.db)]
        if ext:
            for e in ext:
                args.extend(["--ext", e])
        if limit is not None:
            args.extend(["--limit", str(limit)])
        if any_mode:
            args.append("--any")
        if json_mode:
            args.append("--json")
        return run_tool(*args)

    def _recent(self, days=7, limit=20):
        return run_tool("recent", "--days", str(days), "--limit", str(limit), "--db", str(self.db))

    def _stats(self):
        return run_tool("stats", "--db", str(self.db))

    def _export(self, output):
        return run_tool("export", str(output), "--db", str(self.db))

    def test_basic_index_search_export(self):
        (self.tmp / "notes.md").write_text("alpha beta\nsecond line checkpoint\n", encoding="utf-8")
        (self.tmp / "code.py").write_text("def gamma():\n    return 'alpha'\n", encoding="utf-8")

        indexed = self._index(self.tmp)
        self.assertEqual(indexed.returncode, 0, indexed.stderr)
        self.assertIn("2 docs", indexed.stdout)

        search = self._search("alpha")
        self.assertEqual(search.returncode, 0, search.stderr)
        self.assertIn("notes.md", search.stdout)
        self.assertIn("code.py", search.stdout)

        scoped = self._search("alpha", ext=["md"])
        self.assertIn("notes.md", scoped.stdout)
        self.assertNotIn("code.py", scoped.stdout)

        again = self._index(self.tmp)
        self.assertIn("0 new, 0 changed", again.stdout)

        (self.tmp / "notes.md").write_text(
            "alpha beta\nsecond line checkpoint\ndelta\n", encoding="utf-8"
        )
        changed = self._index(self.tmp)
        self.assertIn("1 changed", changed.stdout)

        stats = self._stats()
        self.assertIn("Documents: 2", stats.stdout)

        page = self.tmp / "notes.html"
        exported = self._export(page)
        self.assertEqual(exported.returncode, 0, exported.stderr)
        html = page.read_text(encoding="utf-8")
        self.assertIn("<!doctype html>", html.lower())
        self.assertIn("alpha", html)

        reindexed = self._index(self.tmp)
        self.assertIn("0 new, 0 changed", reindexed.stdout)
        self.assertIn("2 docs", reindexed.stdout)

    def test_incremental_and_removal(self):
        (self.tmp / "a.md").write_text("alpha", encoding="utf-8")
        (self.tmp / "b.md").write_text("bravo", encoding="utf-8")
        self._index(self.tmp)

        (self.tmp / "a.md").write_text("alpha updated", encoding="utf-8")
        (self.tmp / "c.md").write_text("charlie", encoding="utf-8")
        idx = self._index(self.tmp)
        self.assertIn("1 changed", idx.stdout)
        self.assertIn("1 new", idx.stdout)

        (self.tmp / "b.md").unlink()
        removed = self._index(self.tmp)
        self.assertIn("1 removed", removed.stdout)

        stats = self._stats()
        self.assertIn("Documents: 2", stats.stdout)

    def test_filtered_reindex_preserves_other_types_and_prunes_deleted_matches(self):
        keep = self.tmp / "script.py"
        deleted = self.tmp / "old.md"
        keep.write_text("standalonewidget", encoding="utf-8")
        deleted.write_text("obsoletewidget", encoding="utf-8")
        self.assertEqual(self._index(self.tmp).returncode, 0)
        deleted.unlink()

        result = self._index(self.tmp, ext=["md"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("1 removed", result.stdout)
        self.assertIn("script.py", self._search("standalonewidget").stdout)
        self.assertNotIn("old.md", self._search("obsoletewidget").stdout)

    def test_missing_root_leaves_index_unchanged(self):
        root = self.tmp / "unmounted"
        root.mkdir()
        (root / "note.md").write_text("retainedwidget", encoding="utf-8")
        self.assertEqual(self._index(root).returncode, 0)
        root.rename(self.tmp / "moved")
        result = self._index(root)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unmounted", result.stderr)
        self.assertIn("note.md", self._search("retainedwidget").stdout)

    def test_search_all_vs_any(self):
        (self.tmp / "x.md").write_text("alpha beta gamma", encoding="utf-8")
        (self.tmp / "y.md").write_text("alpha delta", encoding="utf-8")
        (self.tmp / "z.md").write_text("epsilon zeta", encoding="utf-8")
        self._index(self.tmp)

        # default ALL: must contain every term
        all_res = self._search("alpha beta")
        self.assertIn("x.md", all_res.stdout)
        self.assertNotIn("y.md", all_res.stdout)
        self.assertNotIn("z.md", all_res.stdout)

        # --any: matches any term
        any_res = self._search("alpha gamma", any_mode=True)
        self.assertIn("x.md", any_res.stdout)
        self.assertIn("y.md", any_res.stdout)
        self.assertNotIn("z.md", any_res.stdout)

    def test_search_json_output(self):
        (self.tmp / "doc.md").write_text("needle in haystack", encoding="utf-8")
        self._index(self.tmp)

        js = self._search("needle", json_mode=True)
        self.assertEqual(js.returncode, 0, js.stderr)
        import json
        payload = json.loads(js.stdout)
        self.assertEqual(len(payload), 1)
        self.assertIn("path", payload[0])
        self.assertIn("line", payload[0])
        self.assertIn("text", payload[0])

    def test_search_ext_filter(self):
        (self.tmp / "a.md").write_text("token", encoding="utf-8")
        (self.tmp / "b.py").write_text("token", encoding="utf-8")
        (self.tmp / "c.txt").write_text("token", encoding="utf-8")
        self._index(self.tmp)

        md_only = self._search("token", ext=["md"])
        self.assertIn("a.md", md_only.stdout)
        self.assertNotIn("b.py", md_only.stdout)
        self.assertNotIn("c.txt", md_only.stdout)

    def test_search_no_results(self):
        (self.tmp / "doc.md").write_text("hello world", encoding="utf-8")
        self._index(self.tmp)

        miss = self._search("nonexistent")
        self.assertEqual(miss.returncode, 0, miss.stderr)
        self.assertIn("No matches.", miss.stdout)

    def test_empty_query_errors(self):
        (self.tmp / "doc.md").write_text("something", encoding="utf-8")
        self._index(self.tmp)

        empty = run_tool("search", "", "--db", str(self.db))
        self.assertNotEqual(empty.returncode, 0)
        self.assertIn("no searchable words", empty.stderr.lower())

    def test_recent(self):
        (self.tmp / "old.md").write_text("old", encoding="utf-8")
        (self.tmp / "new.md").write_text("new", encoding="utf-8")
        self._index(self.tmp)

        rec = self._recent(days=1, limit=10)
        self.assertIn("new.md", rec.stdout)
        self.assertIn("old.md", rec.stdout)

        # zero days should only catch files modified right now (flaky); just ensure command works
        rec0 = self._recent(days=0, limit=10)
        self.assertEqual(rec0.returncode, 0, rec0.stderr)

    def test_stats(self):
        (self.tmp / "a.md").write_text("alpha " * 1000, encoding="utf-8")
        (self.tmp / "b.py").write_text("bravo " * 500, encoding="utf-8")
        self._index(self.tmp)

        st = self._stats()
        self.assertIn("Documents: 2", st.stdout)
        self.assertIn("Search   :", st.stdout)
        self.assertIn("By extension:", st.stdout)

    def test_export_xss_escaping(self):
        # Hostile note with mixed-case closing script tag should not break the HTML
        (self.tmp / "evil.md").write_text(
            'hello world </ScRiPt><script>alert(1)</script> brainrot',
            encoding="utf-8",
        )
        (self.tmp / "ok.md").write_text("the brainrot clipper store", encoding="utf-8")
        self._index(self.tmp)

        page = self.tmp / "out.html"
        exp = self._export(page)
        self.assertEqual(exp.returncode, 0, exp.stderr)

        html = page.read_text(encoding="utf-8")
        # JSON payload must have no raw angle brackets
        import re
        m = re.search(r'<script type="application/json"[^>]*>(.*?)</script>', html, re.DOTALL)
        self.assertIsNotNone(m, "JSON script tag not found in export")
        payload = m.group(1)
        self.assertNotIn("<", payload, "raw '<' found in JSON payload")
        self.assertNotIn(">", payload, "raw '>' found in JSON payload")
        self.assertIn("\\u003c", payload)
        self.assertIn("\\u003e", payload)
        # The hostile content appears escaped
        self.assertIn("\\u003c/ScRiPt\\u003e\\u003cscript\\u003ealert(1)\\u003c/script\\u003e", payload)

    def test_export_self_contained_no_external(self):
        (self.tmp / "doc.md").write_text("content", encoding="utf-8")
        self._index(self.tmp)

        page = self.tmp / "out.html"
        self._export(page)
        html = page.read_text(encoding="utf-8")

        # No external http/https src or href
        self.assertNotRegex(html, r'src="https?:')
        self.assertNotRegex(html, r'href="https?:')
        # Must have inline CSS and JS (self-contained)
        self.assertIn("<style>", html)
        self.assertIn("<script>", html)
        self.assertIn('<label class="sr-only" for="q">Search indexed documents</label>', html)
        self.assertIn('role="status" aria-live="polite" aria-atomic="true"', html)
        self.assertIn("Showing the first 200 of ", html)

    def test_max_mb_skips_large_files(self):
        # Create a 3 MB file and a small file; default --max-mb=2 should skip the large one
        large = self.tmp / "large.md"
        large.write_text("x" * (3 * 1024 * 1024), encoding="utf-8")
        small = self.tmp / "small.md"
        small.write_text("small token", encoding="utf-8")
        self._index(self.tmp)

        # Large file should be skipped (not indexed)
        stats = self._stats()
        self.assertIn("Documents: 1", stats.stdout)
        self.assertIn("small.md", self._search("small").stdout)
        self.assertNotIn("large.md", self._search("xxxx").stdout)

        # With --max-mb=4 it should index both
        self._index(self.tmp, max_mb=4)
        stats2 = self._stats()
        self.assertIn("Documents: 2", stats2.stdout)

    def test_skip_dirs_not_indexed(self):
        # Files inside .git, node_modules, .venv, dist, build should be skipped
        (self.tmp / "real.md").write_text("visible token", encoding="utf-8")
        for d in [".git", "node_modules", ".venv", "dist", "build"]:
            (self.tmp / d / "hidden.md").parent.mkdir(parents=True, exist_ok=True)
            (self.tmp / d / "hidden.md").write_text(f"{d} token", encoding="utf-8")

        self._index(self.tmp)

        # Only the real file should be indexed
        stats = self._stats()
        self.assertIn("Documents: 1", stats.stdout)
        self.assertIn("real.md", self._search("visible").stdout)
        self.assertNotIn("git token", self._search("git").stdout)
        self.assertNotIn("npm token", self._search("npm").stdout)
        self.assertNotIn("venv token", self._search("venv").stdout)
        self.assertNotIn("dist token", self._search("dist").stdout)
        self.assertNotIn("build token", self._search("build").stdout)

    def test_file_symlinks_inside_indexed_tree_are_not_followed(self):
        root = self.tmp / "root"
        outside = self.tmp / "outside"
        root.mkdir()
        outside.mkdir()
        private_file = outside / "private.md"
        private_file.write_text("symlink-only-sensitive-phrase", encoding="utf-8")
        link = root / "linked.md"
        try:
            link.symlink_to(private_file)
        except (OSError, NotImplementedError):
            self.skipTest("file symlinks are not supported on this platform")

        indexed = self._index(root)
        self.assertEqual(indexed.returncode, 0, indexed.stderr)
        self.assertIn("0 docs", indexed.stdout)
        search = self._search("symlink-only-sensitive-phrase")
        self.assertEqual(search.returncode, 0, search.stderr)
        self.assertIn("No matches.", search.stdout)

    def test_db_file_itself_not_indexed_but_same_stem_file_is(self):
        # The database file itself must never be indexed.
        # A file whose name *starts with* the db name (e.g. notes.database.md)
        # MUST be indexed — the old startswith() bug would skip it.
        (self.tmp / "real.md").write_text("visible token", encoding="utf-8")
        (self.tmp / "notes.database.md").write_text("database stem token", encoding="utf-8")
        self._index(self.tmp)

        stats = self._stats()
        self.assertIn("Documents: 2", stats.stdout)
        self.assertIn("notes.database.md", self._search("database").stdout)
        # The actual notes.db is not a text file in DEFAULT_EXTS so it wouldn't be indexed anyway,
        # but the logic must not skip legitimate files by name prefix.


if __name__ == "__main__":
    unittest.main()
