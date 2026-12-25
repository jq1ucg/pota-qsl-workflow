#!/usr/bin/env python3
"""
QSLスクリプトの回帰試験。標準ライブラリだけで動き、外部サイトへは接続しない。
`python3 -m unittest discover tests` からも tests/test_golden.py 経由で実行される。

使い方:
  python3 tests/regression/run.py               全ケースを実行し、期待値(expected/)と比べる
  python3 tests/regression/run.py -k lotw       名前に lotw を含むケースだけ実行
  python3 tests/regression/run.py --update      今の出力を新しい期待値として保存する
                                                (保存後に git diff で必ず中身を確かめる)

終了コード: 0=合格(既知の不具合のみを含む) / 1=不合格
"""
import argparse
import contextlib
import difflib
import io
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
import checks  # noqa: E402
from cases import CASES, KNOWN_ISSUES  # noqa: E402

LOG = "_log.txt"  # 終了コード・標準出力・標準エラーの記録
VERSION_RE = re.compile(r'^(?:VERSION|__version__)\s*=\s*"([^"]+)"', re.M)
VERSIONS = {m.group(1) for p in ROOT.glob("*.py") for m in VERSION_RE.finditer(p.read_text(encoding="utf-8"))}
TAG_RE = re.compile(rb"<(\w+):(\d+)(?::[^>]*)?>")


def normalize(data, tmp, today):
    """実行ごとに変わる値(一時フォルダ・実行日時・版数)を固定の文字に置き換える"""
    s = data.decode("utf-8", errors="surrogateescape")
    s = s.replace(str(tmp), "<TMP>")
    s = re.sub(rf"{today}-\d{{4}}(?=\.txt)", "<NOW>", s).replace(f"{today}-", "<TODAY>-")
    s = re.sub(r"<PROGRAMVERSION:\d+>[\d.]+", "<PROGRAMVERSION>", s)
    for v in VERSIONS:
        s = re.sub(rf"(?<=v){re.escape(v)}(?![\d.])", "<VER>", s)
        s = re.sub(rf"((?:version|バージョン:) ){re.escape(v)}(?![\d.])", r"\1<VER>", s)
    return s.encode("utf-8", errors="surrogateescape")


def run_command(cmd, cwd, env):
    """1行分を実行する。"A | B" は A の標準出力を B に渡す"""
    out, log = b"", f"$ {cmd}\n".encode()
    for part in cmd.split(" | "):
        script, *args = shlex.split(part)
        r = subprocess.run([sys.executable, str(ROOT / script), *args], cwd=cwd, env=env,
                           input=out, capture_output=True, timeout=60)
        out = r.stdout
        log += f"[{script}] exit={r.returncode}\n".encode() + b"--- stderr\n" + r.stderr
    return log + b"--- stdout\n" + out + b"\n"


def run_case(cmds):
    """ケースを実行し {相対パス: 内容} を返す。入力のまま変わらなかったファイルは含めない"""
    today = date.today().strftime("%Y%m%d")
    env = {**os.environ, "PYTHONPATH": str(HERE / "stub"), "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1",
           "PYTHONDONTWRITEBYTECODE": "1"}
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d).resolve()
        shutil.copytree(HERE / "fixtures", tmp, dirs_exist_ok=True)
        before = {p: p.read_bytes() for p in tmp.rglob("*") if p.is_file()}
        log = b"".join(run_command(c, tmp, env) for c in cmds)
        result = {LOG: normalize(log, tmp, today)}
        for p in sorted(tmp.rglob("*")):
            if p.is_file() and before.get(p) != p.read_bytes():
                name = normalize(p.relative_to(tmp).as_posix().encode(), tmp, today).decode()
                result[name.replace("<", "").replace(">", "")] = normalize(p.read_bytes(), tmp, today)
        return result


def adif_problems(files):
    """期待値とは別に、出力ADIFが規格どおりかを確かめる(期待値自体の誤りに気づくため)"""
    for name, data in files.items():
        if not name.lower().endswith((".adi", ".adif")):
            continue
        body = re.split(rb"<eoh>", data, maxsplit=1, flags=re.I)[-1]
        for m in TAG_RE.finditer(body):
            tag, end = m.group(1).decode().lower(), m.end() + int(m.group(2))
            value = body[m.end():end].decode("utf-8", errors="replace")
            if body[end:end + 1] not in (b"", b" ", b"\r", b"\n", b"<"):
                yield f"{name}: <{tag}> の長さと値が合わない: {value!r}"
            if tag == "my_cnty" and not re.fullmatch(r"\d{4,6}", value):
                yield f"{name}: MY_CNTY が不正: {value!r}"


def compare(want, got):
    for name in sorted(want.keys() | got.keys()):
        a, b = want.get(name), got.get(name)
        if a == b:
            continue
        if a is None or b is None:
            yield f"{name}: {'余分なファイル' if a is None else '出力されない'}"
            continue
        lines = [x.decode("utf-8", errors="replace").splitlines(keepends=True) for x in (a, b)]
        diff = list(difflib.unified_diff(*lines, f"期待値/{name}", f"実際/{name}", n=1))
        yield "".join(s if s.endswith("\n") else s + "\n" for s in diff[:40]).rstrip()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-k", metavar="文字列", default="", help="名前にこの文字列を含むケースだけ実行")
    ap.add_argument("--update", action="store_true", help="今の出力を期待値として保存する")
    args = ap.parse_args()
    count = {"合格": 0, "不合格": 0, "既知": 0, "更新": 0}

    def report(kind, name, detail=()):
        count[kind] += 1
        print(f"[{kind}] {name}")
        for d in detail:
            print("    " + d.replace("\n", "\n    "))

    names = [n for n in CASES if args.k in n]
    with ThreadPoolExecutor(max_workers=os.cpu_count()) as ex:
        outputs = list(ex.map(lambda n: run_case(CASES[n]), names))
    for name, got in zip(names, outputs):
        exp = HERE / "expected" / name
        want = {p.relative_to(exp).as_posix(): p.read_bytes() for p in exp.rglob("*") if p.is_file()}
        bad, diff = list(adif_problems(got)), list(compare(want, got))
        known = KNOWN_ISSUES.get(name)
        if known and not bad:
            report("不合格", name, ["既知の不具合が直っています。cases.py の KNOWN_ISSUES から消してください"])
        elif bad and not known:
            report("不合格", name, bad)
        elif diff and args.update:
            shutil.rmtree(exp, ignore_errors=True)
            for rel, data in got.items():
                (exp / rel).parent.mkdir(parents=True, exist_ok=True)
                (exp / rel).write_bytes(data)
            report("更新", name)
        elif diff:
            report("不合格", name, diff)
        elif known:
            report("既知", name, [known])
        else:
            report("合格", name)

    if not args.k:
        with contextlib.redirect_stderr(io.StringIO()):
            results = list(checks.run(ROOT))
        for name, got, want, known in results:
            if got == want:
                report("不合格" if known else "合格", name,
                       ["既知の不具合が直っています。checks.py の説明を None にしてください"] if known else [])
            else:
                report("既知" if known else "不合格", name, [known] if known else [f"期待値 {want!r}", f"実際   {got!r}"])
        text = " ".join(c for cmds in CASES.values() for c in cmds)
        missing = [p.name for p in sorted(ROOT.glob("*.py")) if p.name not in text and p.name not in checks.SCRIPTS]
        report("不合格" if missing else "合格", "全スクリプトに試験がある", [f"試験なし: {m}" for m in missing])

    print(" / ".join(f"{k} {v}" for k, v in count.items() if v))
    sys.exit(1 if count["不合格"] or not sum(count.values()) else 0)


if __name__ == "__main__":
    main()
