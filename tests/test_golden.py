"""tests/regression/ の期待値比較を unittest から実行する。詳しくは docs/regression-test.md。"""
import os
import subprocess
import sys
import unittest
from pathlib import Path


class TestGolden(unittest.TestCase):
    def test_outputs_match_expected(self):
        run = Path(__file__).resolve().parent / "regression" / "run.py"
        r = subprocess.run([sys.executable, str(run)], capture_output=True, encoding="utf-8",
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
