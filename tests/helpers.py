"""回帰試験の共通部品。交信データはすべて架空。実ログをここに置かないこと。"""
import csv
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"

# ネットワークに出ようとしたら必ず失敗させる(試験はオフラインで完結させる)
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8",
       "http_proxy": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9",
       "HTTP_PROXY": "http://127.0.0.1:9", "HTTPS_PROXY": "http://127.0.0.1:9",
       "no_proxy": "", "NO_PROXY": ""}


def load(script):
    """ハイフン入りの名前も含め、スクリプトをモジュールとして読み込む"""
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(
        re.sub(r"\W", "_", Path(script).stem), ROOT / script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def adif(*records, header="test\n<EOH>\n", eor="<EOR>"):
    """dictの並びからADIF文字列を作る(長さはUTF-8バイト数)"""
    return header + "".join(
        " ".join(f"<{k}:{len(v.encode())}>{v}" for k, v in r.items()) + f" {eor}\n"
        for r in records)


def parse(text):
    """ADIF文字列を [{TAG: 値}] に戻す。試験対象とは独立した実装にしてある"""
    data = text.encode()
    m = re.search(rb"<eoh>", data, re.I)
    pos, out, cur = (m.end() if m else 0), [], {}
    for_tag = re.compile(rb"<(?:(eor)|(\w+):(\d+)(?::\w+)?)>", re.I)
    while m := for_tag.search(data, pos):
        pos = m.end()
        if m.group(1):
            out.append(cur)
            cur = {}
        else:
            n = int(m.group(3))
            cur[m.group(2).decode().upper()] = data[pos:pos + n].decode()
            pos += n
    return out


def qso(call="JA1AAA", date="20260101", time="0100", band="40m", mode="CW", **extra):
    return {"CALL": call, "QSO_DATE": date, "TIME_ON": time, "BAND": band,
            "MODE": mode, **extra}


class ScriptCase(unittest.TestCase):
    """1試験ごとに一時ディレクトリで動く。リポジトリ内には何も書かない"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def write(self, name, text):
        p = self.tmp / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def run_script(self, script, *args, rc=0, stdin="", env=None):
        r = subprocess.run([sys.executable, str(ROOT / script), *map(str, args)],
                           cwd=self.tmp, env={**ENV, **(env or {})}, input=stdin,
                           capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, rc, f"{script}\n{r.stdout}\n{r.stderr}")
        return r

    def read_adif(self, name):
        return parse((self.tmp / name).read_text(encoding="utf-8"))

    def read_csv(self, name):
        with open(self.tmp / name, encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
