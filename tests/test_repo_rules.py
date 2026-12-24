"""CLAUDE.md の規約と、文書・データの整合"""
import ast
import csv
import re
import unittest

from helpers import ROOT, ScriptCase

SCRIPTS = sorted(p.name for p in ROOT.glob("*.py"))
NO_VERSION = {"extract_fd_6dn.py", "sort_pivot_list.py"}  # 版番号を持たない既存スクリプト
CHANGELOG_GAP = {"polo-merge-adif.py"}  # 1.1.0 の変更履歴が無い。次の変更時に解消して外す


class Rules(ScriptCase):
    def test_version_in_changelog(self):
        for name in SCRIPTS:
            src = (ROOT / name).read_text(encoding="utf-8")
            m = re.search(r'^(?:VERSION|__version__)\s*=\s*"([^"]+)"', src, re.M)
            with self.subTest(script=name):
                self.assertEqual(m is None, name in NO_VERSION)
                if m and name not in CHANGELOG_GAP:
                    self.assertIn(m.group(1), ast.get_docstring(ast.parse(src)))

    def test_help_runs(self):
        for name in SCRIPTS:
            if name != "extract_fd_6dn.py":  # argparse を使っていない
                with self.subTest(script=name):
                    self.run_script(name, "--help")

    def test_scripts_are_indexed(self):
        for doc in ("CLAUDE.md", "docs/claude/scripts.md"):
            text = (ROOT / doc).read_text(encoding="utf-8")
            for name in SCRIPTS:
                with self.subTest(doc=doc, script=name):
                    self.assertIn(name, text)

    def test_guide_lists_every_option(self):
        src = (ROOT / "smarthamlog_lotw_upload.py").read_text(encoding="utf-8")
        opts = set(re.findall(r'add_argument\([^)]*?"(--[a-z-]+)"', src)) - {"--version"}
        for doc in ("README-smarthamlog-lotw.md", "README-smarthamlog-lotw.html"):
            text = (ROOT / doc).read_text(encoding="utf-8")
            self.assertEqual({o for o in opts if o not in text}, set(), doc)

    def test_pota_ref_table(self):
        with open(ROOT / "POTA-REF.csv", encoding="utf-8", newline="") as f:
            rows = list(csv.reader(f))[1:]
        # 県や市をまたぐ公園は複数行になるので、行全体で重複を見る
        self.assertEqual(len(rows), len(set(map(tuple, rows))), "同じ行が重複")
        for r in rows:
            with self.subTest(row=r):
                self.assertEqual(len(r), 5)
                self.assertRegex(r[0], r"^\d$")
                self.assertRegex(r[1], r"^JP-\d{4,5}$")
                self.assertRegex(r[4], r"^((JCC|JCG|AJA)\d+)?$")  # 末尾の英字は付けない


if __name__ == "__main__":
    unittest.main()
