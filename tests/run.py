#!/usr/bin/env python3
"""
tests/run.py

全スクリプトの回帰試験。架空データ(tests/data)で各スクリプトを実行し、
終了コード・標準出力・標準エラー・出力ファイルを、保存済みの期待結果
(tests/golden/<ケース名>.txt)と比較する。標準ライブラリのみ、通信なし。

期待結果との比較とは別に、出力ADIFの構造(フィールドの宣言長と値の一致)と、
create-input / split の仕様を検査する。期待結果を --update で更新しても、
これらの検査は必ず行われる。

使い方:
    python3 tests/run.py                       # 全ケースを実行
    python3 tests/run.py create-input split    # 名前に一致するケースのみ
    python3 tests/run.py --update              # 期待結果を現在の出力で更新
    python3 tests/run.py --real alladif.adif   # 手元の実データで検査
    python3 tests/run.py --real a.adif --base main  # 旧版との差も表示

オプション:
    pattern          実行するケース名の一部(複数指定可・省略時は全ケース)
    --update         期待結果を書き換える(差分は git diff tests/golden で確認する)
    --real ADIF      実データで create-input → build_qsl_cards と split を検査する。
                     出力は一時ディレクトリに置き、終了時に消す。表示は件数のみ
    --base REV       --real 時、gitのREV版のスクリプトの出力と比較する
    --version        バージョン番号を表示して終了

終了コード: 0=全て合格 / 1=不合格あり

変更履歴:
    1.1.0  俯瞰レビューで見つかった不具合の再発を検査するケースを追加。
           ADIFの前書きが<EOH>で終わることも検査する。
    1.0.0  初版。
"""

import argparse
import contextlib
import difflib
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

VERSION = "1.1.0"

TESTS = Path(__file__).resolve().parent
REPO = TESTS.parent
DATA = TESTS / "data"
GOLDEN = TESTS / "golden"

CREATE = "create-input-build_qsl_cards.py"
SPLIT = "split_adif_by_station_callsign.py"
BUILD = "build_qsl_cards.py"
POLO_BUILD = "polo_build_qsl_cards.py"
RUMLOG = "rumlogng-merge-adif.py"
POLO_MERGE = "polo-merge-adif.py"
FILL = "polo-lotw-fill.py"
REFCSV = "build_pota_ref_csv.py"
PIVOT = "pivot_qso_for_glabels.py"
HAMLOG = "smarthamlog_lotw_upload.py"
FD = "extract_fd_6dn.py"
JARL = "check_jarl_membership.py"
OFFLINE = ["--parks-json", "parks.json", "--no-muni"]

# ケース名 -> 順に実行するコマンド。"> ファイル名" で終わると標準出力を保存する。
# 作業ディレクトリは tests/data のコピー。"{DIR}" はその絶対パスに置き換わる。
CASES = {
    "create-input": [[CREATE, "pota_app.adif", "cqrlog.adif", "-o", "out.adif"]],
    "create-input-force-dedupe": [
        [CREATE, "pota_app.adif", "--force", "--dedupe", "-o", "out.adif"]],
    "create-input-multibyte": [[CREATE, "cqrlog_multibyte.adif", "-o", "out.adif"]],
    "create-input-bad-length": [[CREATE, "bad_length.adif", "-o", "out.adif"]],
    "create-input-stdout": [[CREATE, "cqrlog.adif"]],
    "create-input-missing-file": [[CREATE, "nothing.adif"]],
    "create-input-to-cards": [
        [CREATE, "pota_app.adif", "cqrlog.adif", "-o", "out.adif"], [BUILD, "out.adif"]],
    "build-cards-csv-only": [[BUILD, "polo1.adi", "--csv", "-o", "cards"]],
    "split": [[SPLIT, "lotw.adif"]],
    "split-dedupe": [[SPLIT, "lotw.adif", "--dedupe", "-o", "lotw"]],
    "split-station-case": [[SPLIT, "station_case.adif"]],
    "split-no-station": [[SPLIT, "fd.adif"]],
    "rumlog-merge": [[RUMLOG, "rumlog.adi", "--dedupe"]],
    "rumlog-merge-junk": [[RUMLOG, "bad_length.adif"]],
    "rumlog-merge-tags": [
        [RUMLOG, "rumlog.adi", "-s", "JS1QSL/1", "-sc", "10,AJA100108", "-o", "keep.adi"],
        [RUMLOG, "rumlog.adi", "-s", "JS1QSL/1", "-sc", "10,AJA100108", "-f", "-o", "force.adi"]],
    "polo-merge": [
        [POLO_MERGE, "polo1.adi", "polo2.adi", "-a", "-c", "ありがとう", "--dedupe"],
        [POLO_MERGE, "polo1.adi", "-a", "-qma", "-o", "qma.adi"],
        [POLO_MERGE, "polo1.adi", "-a", "-qmr", "-o", "qmr.adi"]],
    "polo-merge-bad-length": [[POLO_MERGE, "bad_length.adif", "-a"]],
    "polo-merge-rerun": [
        [POLO_MERGE, "polo1.adi", "-o", "merged.adi"],
        [POLO_MERGE, "merged.adi", "polo1.adi", "-o", "merged.adi"],
        [POLO_MERGE, "nothing.adi", "-o", "merged.adi"]],
    "lotw-fill-no-jcc": [
        [REFCSV, "-i", "polo1.adi", "-o", "blank.csv", *OFFLINE],
        [FILL, "polo1.adi", "-p", "blank.csv", "-o", "out.adi"]],
    "lotw-fill": [
        [FILL, "polo2.adi", "-p", "POTA-REF.csv", "-c", "JP-0209:2", "-o", "choice.adi"],
        [FILL, "polo2.adi", "-p", "POTA-REF.csv", "--overwrite", "-o", "overwrite.adi"],
        [FILL, "-p", "POTA-REF.csv", "-lc"]],
    "lotw-fill-area": [
        [HAMLOG, "hamlog.adi", "-p", "area.csv", "--tqsl", "none", "--tqsl-config", "config.xml"],
        [SPLIT, "hamlog.adi", "-o", "split"],
        [FILL, "polo2.adi", "-p", "POTA-REF.csv", "--cnty-format", "state", "-o", "state.adi"],
        [FILL, "hamlog.adi", "-p", "area.csv", "--pota-field", "MY_SIG_INFO", "-o", "area.adi"]],
    "polo-to-labels": [
        [POLO_MERGE, "polo1.adi", "polo2.adi", "--dedupe"],
        [FILL, "merged.adi", "-p", "POTA-REF.csv", "-o", "filled.adi"],
        [POLO_BUILD, "filled.adi", "-s", "JS1QSL", "-a", "-L", "--parks-json", "parks.json"],
        ["fetch_jarl_noqsl.py", "--url", "file://{DIR}/noqsl.html", "-o", "exclude.txt"],
        [PIVOT, "output/detail", "--per-label", "2", "--exclude-file", "exclude.txt",
         "-o", "labels.csv"],
        [PIVOT, "output/detail", "--per-label", "2", "-c", "labels", "> list.txt"],
        ["sort_pivot_list.py", "list.txt"],
        ["sort_pivot_list.py", "list.txt", "--by", "qso", "--top", "1"],
        ["find_non_ja_calls.py", "labels"]],
    "polo-build-cards": [[POLO_BUILD, "polo1.adi"]],
    "pivot-columns": [
        [BUILD, "polo2.adi", "--csv"],
        [PIVOT, "output/detail/JF3QRD.csv", "-cn", "CALL,BAND"]],
    "pivot-calls": [[PIVOT, "calls.csv", "--per-label", "2"], [PIVOT, "empty.csv"]],
    "build-cards-stale": [
        [BUILD, "polo1.adi", "--csv"], [BUILD, "lotw.adif", "--csv"],
        [POLO_BUILD, "polo2.adi", "--csv"]],
    "ref-csv": [
        [REFCSV, "-i", "polo1.adi", "-o", "new.csv", *OFFLINE],
        [REFCSV, "-i", "polo2.adi", "-s", "JS1QSL", "-o", "new.csv", *OFFLINE],
        [REFCSV, ".", "-n", "--dry-run", *OFFLINE],
        [REFCSV, "-i", "polo2.adi", "-s", "JS1QSL", "-u", "-o", "new.csv", *OFFLINE],
        [REFCSV, "-f", *OFFLINE]],
    "jarl-noqsl": [
        ["fetch_jarl_noqsl.py", "--url", "file://{DIR}/noqsl.html"],
        [JARL, "-f", "--url", "file://{DIR}/noqsl.html", "-o", "a.txt",
         "--merge-into", "b.txt"]],
    "find-non-ja-selftest": [["find_non_ja_calls.py", "--test"]],
    "extract-fd-6dn": [[FD, "fd.adif"]],
}

# 既知の不具合: ケース名 -> (検査メッセージの一部, 説明)。直したらここから消す
# (直ったのに残っていれば不合格になる)。
KNOWN_ISSUES = {}

TAG_RE = re.compile(rb"<(\w+)(?::(\d+)(?::[^>]*)?)?>")
EOH_RE = re.compile(r"<eoh>", re.IGNORECASE)
EOR_RE = re.compile(r"<eor>", re.IGNORECASE)


# --- 実行 ---------------------------------------------------------------

def script_version(name):
    m = re.search(r'^(?:VERSION|__version__) = "([^"]+)"', (REPO / name).read_text("utf-8"), re.M)
    return m.group(1) if m else None


def run_script(argv, cwd, scripts=REPO):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1", COLUMNS="100")
    return subprocess.run([sys.executable, str(scripts / argv[0]), *map(str, argv[1:])],
                          cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=120)


def normalize(text, workdir, versions, days):
    """実行のたびに変わる値(パス・日時・バージョン)を固定の文字列に置き換える"""
    text = text.replace(str(workdir), "{DIR}")
    for day in days:
        text = re.sub(rf"-{day}-\d{{4}}\.txt", "-{NOW}.txt", text)
        text = re.sub(rf"\b{day}-(?=\S*_lotw\.adif)", "{TODAY}-", text)
    for v in versions:
        text = re.sub(rf"(\.py v|version |\(v|バージョン: |<PROGRAMVERSION:\d+>){re.escape(v)}(?![\d.])",
                      r"\1{VERSION}", text)
    return text


def run_case(name):
    """ケースを実行し、(1つにまとめた出力, {相対パス: 新規/変更ファイルの中身}) を返す"""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve() / "work"
        shutil.copytree(DATA, work)
        days = {datetime.now().strftime("%Y%m%d")}
        versions = {v for v in (script_version(c[0]) for c in CASES[name]) if v}
        out = []
        for cmd in CASES[name]:
            argv = [a.replace("{DIR}", str(work)) for a in cmd]
            save = argv.pop()[2:] if argv[-1].startswith("> ") else None
            p = run_script(argv, work)
            out.append(f"$ {' '.join(cmd)}\n[exit {p.returncode}]\n")
            if save:
                (work / save).write_bytes(p.stdout)
            elif p.stdout:
                out.append("--- stdout\n" + p.stdout.decode("utf-8") + "\n")
            if p.stderr:
                out.append("--- stderr\n" + p.stderr.decode("utf-8") + "\n")
        days.add(datetime.now().strftime("%Y%m%d"))

        files = {}
        for path in sorted(work.rglob("*")):
            if path.is_file():
                rel = path.relative_to(work)
                src = DATA / rel
                if not src.exists() or src.read_bytes() != path.read_bytes():
                    files[rel.as_posix()] = path.read_bytes().decode("utf-8")
        for rel, text in files.items():
            out.append(f"=== {rel}\n{text}\n")
        text = normalize("".join(out), work, versions, days)
        return text.replace("\r", "\\r"), files


# --- 検査 ---------------------------------------------------------------

def adif_records(text):
    m = EOH_RE.search(text)
    return [r for r in EOR_RE.split(text[m.end():] if m else text) if r.strip()]


def adif_fields(record):
    """{タグ(大文字): 値} と、宣言長が値と合わないフィールドの一覧を返す"""
    data = record.encode("utf-8")
    fields, errors, order, pos = {}, [], [], 0
    while m := TAG_RE.search(data, pos):
        pos = m.end()
        if m.group(2) is None:
            continue
        end = m.end() + int(m.group(2))
        value = data[m.end():end]
        tag = m.group(1).decode().upper()
        order.append(tag)
        fields[tag] = value.decode("utf-8", errors="replace")
        rest = data[end:].lstrip()
        if (end > len(data) or "\ufffd" in fields[tag]
                or (rest and not rest.startswith(b"<"))):
            errors.append(m.group(0).decode())
        else:
            pos = end
    return fields, order, errors


def check_lengths(label, text):
    errors = [f"{label}: 宣言長が値と合わない {e}"
              for r in adif_records(text) for e in adif_fields(r)[2]]
    if not text.lstrip().startswith("<") and not EOH_RE.search(text):
        errors.append(f"{label}: 前書きがあるのに <EOH> が無い")
    return errors


def check_create_input(inputs, output):
    """create-input の仕様(--force/--dedupe なし)。値は表示しない"""
    errors = []
    # 入力側はヘッダが途中に何度も出るため、最初のEOHで切らずにEORだけで分ける
    src = [r for text in inputs for r in EOR_RE.split(text) if TAG_RE.search(r.encode("utf-8"))
           and re.search(r"<call:", r, re.IGNORECASE)]
    dst = adif_records(output)
    if len(src) != len(dst):
        errors.append(f"件数が違う: 入力{len(src)} 出力{len(dst)}")
    for tag in ("<EOH>", "<ADIF_VER:", "<PROGRAMID:", "<PROGRAMVERSION:"):
        if (n := output.upper().count(tag)) != 1:
            errors.append(f"{tag} が{n}個ある(1個のはず)")
    for noise in ("<CREATED_TIMESTAMP", "<APP_CQRLOG_PROFILE", "ADIF EXPORT FROM CQRLOG",
                  "OK2CQR AND MARTIN", "WWW.CQRLOG.COM"):
        if n := output.upper().count(noise):
            errors.append(f"除去対象 {noise} が{n}個残っている")
    for i, (a, b) in enumerate(zip(src, dst), 1):
        before, _, broken = adif_fields(a)
        after = adif_fields(b)[0]
        order = adif_fields(b)[1]
        lead = [t for t in ("QSO_DATE", "TIME_ON", "CALL") if t in after]
        if order[:len(lead)] != lead:
            errors.append(f"レコード{i}: 先頭が QSO_DATE→TIME_ON→CALL でない")
        want = before.get("MY_POTA_REF") or (
            before.get("MY_SIG_INFO") if before.get("MY_SIG", "").upper() == "POTA" else None)
        if after.get("MY_POTA_REF") != want:
            errors.append(f"レコード{i}: MY_POTA_REF が自局の公園と違う")
        dropped = ("ADIF_VER", "PROGRAMID", "PROGRAMVERSION", "CREATED_TIMESTAMP",
                   "APP_CQRLOG_PROFILE", "MY_POTA_REF",
                   # 入力の宣言長が誤っているフィールドは、補正されるため比べない
                   *(e[1:].split(":")[0].upper() for e in broken))
        if ({k: v for k, v in before.items() if k not in dropped}
                != {k: v for k, v in after.items() if k not in dropped}):
            errors.append(f"レコード{i}: 他のフィールドの値が変わった")
    return errors


def check_split(inputs, outputs):
    """split の仕様(--dedupe なし)。outputs は {ファイル名: 中身}"""
    errors = []
    src = [adif_fields(r)[0] for text in inputs for r in adif_records(text)]
    want = sum(1 for f in src if f.get("STATION_CALLSIGN", "").strip())
    got = sum(len(adif_records(t)) for t in outputs.values())
    if want != got:
        errors.append(f"件数が違う: STATION_CALLSIGNあり{want} 出力合計{got}")
    for name, text in outputs.items():
        rows = [adif_fields(r)[0] for r in adif_records(text)]
        calls = {f.get("STATION_CALLSIGN", "").strip().upper() for f in rows}
        m = re.fullmatch(r"\d{8}-(.+)_lotw\.adif", Path(name).name)
        if not m or calls != {m.group(1).replace("-", "/")}:
            errors.append(f"{Path(name).name}: ファイル名とSTATION_CALLSIGNが合わない")
        keys = [(f.get("QSO_DATE", ""), f.get("TIME_ON", "")) for f in rows]
        if keys != sorted(keys):
            errors.append(f"{Path(name).name}: 日時順でない")
    return errors


def check_case(name, files):
    errors = [e for n, t in files.items() if n.endswith((".adi", ".adif"))
              for e in check_lengths(n, t)]
    data = lambda n: (DATA / n).read_text("utf-8")
    if name == "create-input":
        errors += check_create_input([data("pota_app.adif"), data("cqrlog.adif")], files["out.adif"])
    if name == "create-input-multibyte":
        errors += check_create_input([data("cqrlog_multibyte.adif")], files["out.adif"])
    if name == "split":
        errors += check_split([data("lotw.adif")], files)
    return errors


def load_module(name):
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("target", REPO / name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_units():
    """CLIからは通信なしで試せない関数など。1つが例外で落ちても残りは続ける"""
    errors = []

    def expect(label, got, want):
        if got != want:
            errors.append(f"{label}: {got!r} (期待 {want!r})")

    for check in (check_options, check_calls, check_jarl, check_ref):
        try:
            check(expect)
        except Exception as e:
            errors.append(f"{check.__name__}: 例外 {e.__class__.__name__}: {e}")
    return errors


def check_options(expect):
    for path in sorted(REPO.glob("*.py")):
        if path.name != FD:  # FDはargparseを使わず --help が無い
            for opt in ("--help", "--version"):
                if opt == "--version" and not script_version(path.name):
                    continue
                expect(f"{path.name} {opt}", run_script([path.name, opt], REPO).returncode, 0)


def check_calls(expect):
    # コールサインの正規化は4本に同じ実装がある
    for script, func in [(BUILD, "base_call"), (POLO_BUILD, "base_call"),
                         (PIVOT, "normalize_call"), (JARL, "normalize_call")]:
        normalize_call = getattr(load_module(script), func)
        for call, want in [("JA1QRA/1", "JA1QRA"), ("JA1QRA/QRP", "JA1QRA"), ("HL1/JK1QRC", "JK1QRC"),
                           ("HL1/7K4QRC", "7K4QRC"), ("KH0/8J1RL", "8J1RL"), ("7K4QRC/1", "7K4QRC"),
                           ("JK1QRC/HL1", "JK1QRC"), ("hl1/jk1qrc", "JK1QRC"), ("HL3/N4E", "N4E")]:
            expect(f"{script} {func}({call})", normalize_call(call), want)


def check_jarl(expect):
    """JARL会員検索。Seleniumを偽物に置き換え、結果が遅れて差し替わるページを再現する"""
    cjm = load_module(JARL)
    for text, want in [("○ YES", False), ("○ NO", True), ("×", True), ("", False),
                       ("○ YES via JA1QRA", False)]:
        expect(f"is_nonforwardable({text})", cjm.is_nonforwardable(text), want)

    class Page:
        """検索ボタンの後、2回待つまでは前の局の結果が残るページ"""
        def __init__(self):
            self.shown = self.pending = None
            self.typed, self.ticks = "", 0
        def tick(self):
            self.ticks += 1
            if self.pending and self.ticks >= 2:
                self.shown, self.pending = self.pending, None
        def element(self, name):
            page = self
            return SimpleNamespace(
                name=name, text=f"{self.shown} ×", clear=lambda: None,
                send_keys=lambda v: setattr(page, "typed", v),
                click=lambda: (setattr(page, "pending", page.typed), setattr(page, "ticks", 0)))
        def find_element(self, _by, name):
            return self.element(name)
        def find_elements(self, _by, name):
            return [self.element(name)] if self.shown else []
        def get(self, _url):
            pass
        def quit(self):
            pass

    class Wait:
        def __init__(self, page, _timeout):
            self.page = page
        def until(self, condition):
            for _ in range(10):
                if got := condition(self.page):
                    return got
                self.page.tick()
            raise RuntimeError("timeout")

    def present(locator):
        return lambda page: (page.element(locator[1])
                             if locator[1] != cjm.RESULT_ELEMENT_ID or page.shown else None)

    cjm.By = SimpleNamespace(ID="id")
    cjm.WebDriverWait = Wait
    cjm.StaleElementReferenceException = LookupError
    cjm.EC = SimpleNamespace(presence_of_element_located=present,
                             staleness_of=lambda el: lambda page: f"{page.shown} ×" != el.text)
    cjm.build_driver = lambda *_: Page()
    cjm.time = SimpleNamespace(sleep=lambda _: None)

    def search(calls):
        with contextlib.redirect_stderr(io.StringIO()):
            return cjm.worker(1, calls, True, None, 0, 1, False, 1, len(calls),
                              threading.Lock(), {"done": 0})

    calls = ["JA1QRA", "JA1QRB", "JA1QRC"]
    expect("JARL連続検索", search(calls), [(c, f"{c} ×", "OK") for c in calls])
    real, count = cjm.search_one, iter(range(9))

    def fail_once(driver, call):
        if next(count) == 0:
            raise RuntimeError
        return real(driver, call)
    cjm.search_one = fail_once
    expect("JARL再試行で成功", search(["JA1QRA"]), [("JA1QRA", "JA1QRA ×", "OK")])


def check_ref(expect):
    """市区町村→JCC/JCG/AJA番号の変換、キャッシュ、-u の書き込み"""
    ref = load_module(REFCSV)
    muni = {"1": ("石川県", "能登町"), "2": ("愛知県", "蒲郡市"), "3": ("兵庫県", "上郡町"),
            "4": ("東京都", "八丈町")}
    cities = {"石川県": ["鹿島郡中能登町", "鳳珠郡能登町"], "愛知県": ["蒲郡市"],
              "兵庫県": ["赤穂郡上郡町"], "東京都": ["八丈島八丈町"]}
    master = {"pref_to_area": {"石川": "30", "愛知": "20", "兵庫": "27", "東京": "10"},
              "jcc_master": {("20", "蒲郡市"): "2015"}, "aja_master": {},
              "jcg_children": {("10", "八丈町"): "10006"},
              "jcg_base": {("30", "鹿島"): "30003", ("30", "鳳珠"): "30009", ("27", "赤穂"): "27001"}}
    names, codes = ref.build_muni_award_unit_map(muni, cities, master)
    expect("郡名", names, {"1": "石川県鳳珠郡", "2": "愛知県蒲郡市", "3": "兵庫県赤穂郡",
                           "4": "東京都八丈島八丈町"})
    expect("番号", codes, {"1": "JCG30009", "2": "JCC2015", "3": "JCG27001", "4": "JCG10006"})

    ref.time = SimpleNamespace(sleep=lambda _: None)
    parks = {"JP-1": {"lat": 1, "lon": 1}}
    old = {"muni": "石川県鹿島郡", "jarl": "JCG30003"}  # 1.8.0以前のキャッシュ
    for muni_cd, cache, want in [
            (None, {}, {"muni": None, "jarl": None}), (None, {"JP-1": old}, old),
            ("1", {"JP-1": old}, {"muni": "石川県鳳珠郡", "jarl": "JCG30009",
                                  "rev": ref.MUNI_CACHE_REV})]:
        ref.query_gsi_muni_cd = lambda *_a, **_k: muni_cd
        ref.resolve_all_municipalities(["JP-1"], parks, cache, names, codes, quiet=True)
        expect(f"キャッシュ(応答 {muni_cd})", cache["JP-1"], want)
    ref.query_gsi_muni_cd = lambda *_a, **_k: "1"
    failed = {"JP-1": {"muni": None, "jarl": None}}
    ref.resolve_all_municipalities(["JP-1"], parks, failed, names, codes, quiet=True)
    expect("失敗後の再取得", failed["JP-1"]["jarl"], "JCG30009")

    # Shift_JISの値とCRLFを含むファイルが、追加するタグ以外は1バイトも変わらないこと
    head = b"x<EOH>\r\n<COMMENT:4>\x93\xfa\x96\x7b<MY_POTA_REF:7>JP-1181"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shutil.copy(DATA / "parks.json", tmp)
        adif = tmp / "a.adi"
        adif.write_bytes(head + b"<EOR>\r\n")
        cmd = [REFCSV, "-i", "a.adi", "-s", "JS1QSL", "-u", "-q", *OFFLINE]
        run_script([*cmd, "--dry-run"], tmp)
        expect("-u --dry-run", (adif.read_bytes(), (tmp / "a.adi.bak").exists()),
               (head + b"<EOR>\r\n", False))
        run_script(cmd, tmp)
        expect("-u", adif.read_bytes(), head + b" <station_callsign:8>JS1QSL/1 <EOR>\r\n")
        expect("-u の .bak", (tmp / "a.adi.bak").read_bytes(), head + b"<EOR>\r\n")


# --- 実データ -----------------------------------------------------------

def run_real(path, base):
    text = path.read_text("utf-8", errors="replace")
    errors, results, missing = [], {}, set()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp).resolve()
        versions = {"new": REPO}
        if base:
            versions["old"] = tmp / "scripts"
            versions["old"].mkdir()
            for s in (CREATE, BUILD, SPLIT):
                p = subprocess.run(["git", "show", f"{base}:{s}"], cwd=REPO, capture_output=True)
                if p.returncode:
                    missing.add(s)
                    print(f"  {base} に {s} が無いため、旧版との比較では省く")
                else:
                    (versions["old"] / s).write_bytes(p.stdout)
        for label, scripts in versions.items():
            work = tmp / label
            work.mkdir()
            shutil.copy(path, work / "in.adif")
            for argv in ([CREATE, "in.adif", "-o", "out.adif"], [BUILD, "out.adif", "-o", "cards"],
                         [SPLIT, "in.adif", "-o", "lotw"]):
                if not (scripts / argv[0]).exists() or not (work / argv[1]).exists():
                    continue
                p = run_script(argv, work, scripts)
                no_station = argv[0] == SPLIT and "<station_callsign:" not in text.lower()
                if p.returncode and label == "new" and not no_station:
                    errors.append(f"{argv[0]} が終了コード{p.returncode}")
            results[label] = {f.relative_to(work).as_posix(): f.read_bytes().decode("utf-8", "replace")
                              for f in sorted(work.rglob("*")) if f.is_file()}
    new = results["new"]
    lotw = {n: t for n, t in new.items() if n.startswith("lotw/")}
    detail = [n for n in new if n.startswith("cards/detail/")]
    if "out.adif" in new:
        errors += check_create_input([text], new["out.adif"])
        print(f"  create-input: 出力 {len(adif_records(new['out.adif']))}件 / 明細 {len(detail)}局")
    if lotw:
        errors += check_split([text], lotw)
        print(f"  split: {len(lotw)}ファイル / {[len(adif_records(t)) for t in lotw.values()]}件")
    if warn := check_lengths("入力", text):
        print(f"  参考: 入力データに、宣言長が値と合わないフィールドが{len(warn)}個ある")
    if base:
        old = results["old"]
        # 旧版に無いスクリプトの出力は比べない
        made_by = lambda n: SPLIT if n.startswith("lotw/") else CREATE
        names = sorted(n for n in set(old) | set(new) if "-Summary-" not in n and n != "in.adif"
                       and made_by(n) not in missing)
        changed = [n for n in names if re.sub(r"PROGRAMVERSION:\d+>\S+|\.py v\S+", "", old.get(n, ""))
                   != re.sub(r"PROGRAMVERSION:\d+>\S+|\.py v\S+", "", new.get(n, ""))]
        groups = {}
        for n in changed:
            key = "/".join(n.split("/")[:-1]) or n
            groups[key] = groups.get(key, 0) + 1
        print(f"  {base} との差: {len(changed)}/{len(names)}ファイル {groups or ''}")
    return errors


# --- 本体 ---------------------------------------------------------------

def report(name, errors):
    print(f"{'NG' if errors else 'ok'}  {name}")
    for e in errors:
        print("    " + e.replace("\n", "\n    "))
    return bool(errors)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pattern", nargs="*", help="実行するケース名の一部(省略時は全ケース)")
    ap.add_argument("--update", action="store_true", help="期待結果を現在の出力で更新する")
    ap.add_argument("--real", metavar="ADIF", type=Path, help="手元の実データで検査する")
    ap.add_argument("--base", metavar="REV", help="--real時、gitのREV版の出力と比較する")
    ap.add_argument("--version", action="version", version=f"tests/run.py {VERSION}")
    args = ap.parse_args()
    if args.base and not args.real:
        ap.error("--base は --real と一緒に指定してください")
    if args.real:
        if not args.real.is_file():
            ap.error(f"ファイルが見つかりません: {args.real}")
        if args.base and subprocess.run(["git", "rev-parse", "-q", "--verify", args.base + "^{commit}"],
                                        cwd=REPO, capture_output=True).returncode:
            ap.error(f"gitのREVが見つかりません: {args.base}")
        sys.exit(report(f"実データ {args.real.name}", run_real(args.real, args.base)))

    wanted = lambda n: not args.pattern or any(p in n for p in args.pattern)
    names = [n for n in CASES if wanted(n)]
    failed = total = 0
    if wanted("units"):
        total += 1
        failed += report("units", check_units())
    for name in names:
        total += 1
        got, files = run_case(name)
        golden = GOLDEN / f"{name}.txt"
        errors = check_case(name, files)
        if name in KNOWN_ISSUES:
            key, note = KNOWN_ISSUES[name]
            rest = [e for e in errors if key not in e]
            if len(rest) == len(errors):
                rest.append(f"既知の不具合が直っている。KNOWN_ISSUES から消すこと: {note}")
            else:
                print(f"    既知の不具合: {note}")
            errors = rest
        if args.update:
            golden.write_text(got, encoding="utf-8")
        else:
            want = golden.read_text("utf-8") if golden.exists() else ""
            if got != want:
                diff = list(difflib.unified_diff(want.splitlines(), got.splitlines(),
                                                 "期待", "実際", lineterm="", n=1))
                errors.append("\n".join(["期待結果と違う:"] + diff[:40]
                                        + ([f"... 他{len(diff) - 40}行"] if len(diff) > 40 else [])))
        failed += report(name, errors)
    if not total:
        ap.error(f"一致するケースがありません: {args.pattern}")
    print(f"\n{total - failed}/{total} 合格" + (" (期待結果を更新しました)" if args.update else ""))
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
