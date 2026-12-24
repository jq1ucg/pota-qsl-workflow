#!/usr/bin/env python3
"""
全スクリプトの回帰試験。

使い方:
    python3 -m unittest discover tests            # 全件
    python3 -m unittest discover tests -k pivot   # 名前に pivot を含むものだけ

標準ライブラリのみで動く。ネットワーク・Chrome・TQSLは使わない
(通信は塞ぎ、TQSLは偽の実行ファイルに置き換える)。
データは全て架空のもので、実ログは置かない。
"""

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
SCRIPTS = sorted(p.name for p in ROOT.glob("*.py"))
NO_HELP = {"extract_fd_6dn.py"}

sys.dont_write_bytecode = True
ENV = {**{k: v for k, v in os.environ.items() if k.lower() != "no_proxy"},
       "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8",
       "HTTP_PROXY": "http://127.0.0.1:9", "HTTPS_PROXY": "http://127.0.0.1:9",
       "http_proxy": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9"}

POTA_REF = """JARLエリア番号,公園REF番号,JP都道府県名,都道府県名+市区/郡名,JCC/JCG/AJA
1,JP-9001,JP-KN(神奈川県),神奈川県架空市,JCC1101
0,JP-9002,JP-NN(長野県),長野県架空市,JCC0908
1,JP-9002,JP-GM(群馬県),群馬県架空市,JCC1611
"""


def tag(name, value):
    return f"<{name}:{len(value.encode('utf-8'))}>{value}"


def qso(call, time="0101", date="20260101", station="JA1ZZZ/1", **extra):
    fields = {"QSO_DATE": date, "TIME_ON": time, "CALL": call}
    if station:
        fields["STATION_CALLSIGN"] = station
    fields.update({"BAND": "40m", "MODE": "CW", "RST_SENT": "599", "RST_RCVD": "599"})
    fields.update(extra)
    return " ".join(tag(k, v) for k, v in fields.items()) + " <eor>\n"


def parse_adif(text):
    """ヘッダを除く各レコードを {大文字タグ: 値} にする(長さはバイト数)。"""
    data = re.split(rb"<eoh>", text.encode("utf-8"), maxsplit=1, flags=re.I)[-1]
    records, cur, pos = [], {}, 0
    for m in iter(lambda: re.compile(rb"<(\w+)(?::(\d+)[^>]*)?>").search(data, pos), None):
        name, pos = m.group(1).decode().upper(), m.end()
        if name == "EOR":
            records.append(cur)
            cur = {}
        else:
            end = pos + int(m.group(2) or 0)
            cur[name] = data[pos:end].decode("utf-8")
            pos = end
    return records


def load(name):
    spec = importlib.util.spec_from_file_location(re.sub(r"\W", "_", name), ROOT / name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def write(self, name, text):
        path = self.dir / name
        path.write_text(text, encoding="utf-8")
        return path

    def adif(self, name, *records, header="test <EOH>\n"):
        return self.write(name, header + "".join(records))

    def run_script(self, name, *args, rc=0):
        r = subprocess.run([sys.executable, str(ROOT / name), *map(str, args)], cwd=self.dir,
                           env=ENV, stdin=subprocess.DEVNULL, capture_output=True,
                           encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, rc, f"{name}\n{r.stdout}\n{r.stderr}")
        return r

    def records(self, path):
        return parse_adif((self.dir / path).read_text(encoding="utf-8"))

    def rows(self, path):
        with open(self.dir / path, encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))


class TestAllScripts(Case):
    def test_help(self):
        for name in SCRIPTS:
            if name not in NO_HELP:
                with self.subTest(name):
                    self.assertIn("usage:", self.run_script(name, "--help").stdout)

    def test_every_script_is_covered(self):
        source = Path(__file__).read_text(encoding="utf-8")
        used = set(re.findall(r'(?:run_script|load)\("([^"]+\.py)"', source))
        self.assertEqual(set(SCRIPTS) - used, set(), "試験の無いスクリプト")


class TestMerge(Case):
    def test_rumlogng(self):
        # ヘッダ無しで始まるファイル、重複、日本語を含む値
        a = self.adif("a.adi", qso("JA1AAA", QTH="長野県"), header="")
        b = self.adif("b.adi", qso("JA1AAA"), qso("JA1BBB"), header="")
        self.run_script("rumlogng-merge-adif.py", a, b, "-o", "out.adi", "--dedupe",
                        "-s", "JA1XXX/1", "-sc", "10,AJA100108")
        self.assertIn("<EOH>", (self.dir / "out.adi").read_text(encoding="utf-8").upper())
        out = self.records("out.adi")
        self.assertEqual([r["CALL"] for r in out], ["JA1AAA", "JA1BBB"])
        self.assertEqual(out[0]["QTH"], "長野県")
        self.assertEqual(out[0]["STATION_CALLSIGN"], "JA1ZZZ/1", "-f無しでは既存値を残す")
        self.assertEqual((out[0]["MY_STATE"], out[0]["JCCJCGAJA"]), ("10", "AJA100108"))

    def test_polo(self):
        head = "JA1ZZZ: POTA at JP-9001 架空公園 on 2026-01-01\n<EOH>\n"
        a = self.adif("a.adi", qso("JA1AAA"), header=head)
        b = self.adif("b.adi", qso("JA1AAA"), qso("JA1BBB", COMMENTS="memo"), header=head)
        self.run_script("polo-merge-adif.py", a, b, "-o", "out.adi", "--dedupe", "-a")
        out = self.records("out.adi")
        self.assertEqual([r["CALL"] for r in out], ["JA1AAA", "JA1BBB"])
        self.assertEqual(out[0]["COMMENTS"], "JP-9001 架空公園")
        self.assertEqual(out[1]["COMMENTS"], "memo JP-9001 架空公園")


class TestLotw(Case):
    def setUp(self):
        super().setUp()
        self.table = self.write("POTA-REF.csv", POTA_REF)

    def fill(self):
        src = self.adif("in.adi", qso("JA1AAA", QTH="長野県", MY_POTA_REF="JP-9001"),
                        qso("JA1BBB", station="JA1ZZZ/0", MY_POTA_REF="JP-9001"))
        self.run_script("polo-lotw-fill.py", "-p", self.table, src, "-o", "filled.adi")
        return self.records("filled.adi")

    def test_fill(self):
        out = self.fill()
        self.assertEqual(out[0]["QTH"], "長野県")
        for r in out:
            self.assertEqual((r["MY_STATE"], r["JCCJCGAJA"]), ("11", "JCC1101"))

    @unittest.expectedFailure
    def test_known_issue_fill_cnty_format(self):
        # 既知の問題: "11,1101" を出力するが TQSL 2.8.6 は受け付けない (docs/lotw-tqsl.md)
        self.assertEqual(self.fill()[0]["MY_CNTY"], "1101")

    def test_split(self):
        self.fill()
        self.run_script("split_adif_by_station_callsign.py", "filled.adi", "-o", "split")
        files = {re.sub(r"^\d{8}-", "", p.name): p for p in (self.dir / "split").iterdir()}
        self.assertEqual(sorted(files), ["JA1ZZZ-0_lotw.adif", "JA1ZZZ-1_lotw.adif"])
        self.assertEqual([r["CALL"] for r in self.records(files["JA1ZZZ-0_lotw.adif"])], ["JA1BBB"])

    def hamlog(self):
        park = {"MY_SIG": "POTA", "MY_SIG_INFO": "JP-9002", "FREQ": "7.005.5"}
        return self.adif("ham.adi", qso("JA1BBB", "0102", **park), qso("JA1AAA", "0101", **park),
                         qso("JA1CCC", station="JA1ZZZ/0", **park))

    def test_smarthamlog_dry_run(self):
        r = self.run_script("smarthamlog_lotw_upload.py", "-p", self.table, self.hamlog(),
                            "-o", "lotw", "--tqsl-config", "none")
        self.assertIn("[dry-run]", r.stdout + r.stderr)
        area1 = self.records(next((self.dir / "lotw").glob("*-JA1ZZZ-1_lotw.adif")))
        area0 = self.records(next((self.dir / "lotw").glob("*-JA1ZZZ-0_lotw.adif")))
        self.assertEqual([r["CALL"] for r in area1], ["JA1AAA", "JA1BBB"], "日時順")
        self.assertEqual(area1[0]["FREQ"], "7.0055")
        # 県境の公園は、自局の /n と同じエリアの行を使う
        self.assertEqual((area1[0]["MY_STATE"], area1[0]["MY_CNTY"]), ("16", "1611"))
        self.assertEqual((area0[0]["MY_STATE"], area0[0]["MY_CNTY"]), ("09", "0908"))

    @unittest.skipIf(os.name == "nt", "偽TQSLはPOSIXのみ")
    def test_smarthamlog_upload_uses_tqsl_exit_code(self):
        for tqsl_rc, expected in ((0, 0), (8, 3)):
            with self.subTest(tqsl_rc=tqsl_rc):
                fake = self.write("tqsl", f'#!/bin/sh\necho "$@" >> "{self.dir}/calls{tqsl_rc}"\n'
                                          f"exit {tqsl_rc}\n")
                fake.chmod(0o755)
                self.run_script("smarthamlog_lotw_upload.py", "-p", self.table, self.hamlog(),
                                "-o", "lotw", "--upload", "--tqsl", fake,
                                "--tqsl-config", "none", rc=expected)
                calls = (self.dir / f"calls{tqsl_rc}").read_text(encoding="utf-8")
                self.assertIn("-l POTA-0AREA -f update -u", calls)
                self.assertIn("-l POTA-1AREA -f update -u", calls)

    def test_build_pota_ref(self):
        parks = self.write("parks.json", '{"JP-9003": {"locdesc": "JP-KN", "lat": 35, "lon": 139}}')
        src = self.adif("in.adi", qso("JA1AAA", MY_POTA_REF="JP-9001"),
                        qso("JA1BBB", MY_POTA_REF="JP-9003"))
        self.run_script("build_pota_ref_csv.py", "-i", src, "-o", self.table,
                        "--parks-json", parks, "--no-muni")
        rows = self.rows("POTA-REF.csv")
        self.assertEqual(len(rows), 4, "既存3行は残し、新しい公園だけ足す")
        added = [r for r in rows if r["公園REF番号"] == "JP-9003"]
        self.assertEqual([r["JARLエリア番号"] for r in added], ["1"])
        self.assertIn("JCC0908", [r["JCC/JCG/AJA"] for r in rows])


class TestQslCards(Case):
    def test_create_input(self):
        src = self.adif("in.adi", "<CALL:6>JA1AAA <QSO_DATE:8>20260101 <TIME_ON:4>0101 "
                        "<MY_SIG:4>POTA <MY_SIG_INFO:7>JP-9001 <SIG:4>POTA <SIG_INFO:7>JP-9002 <eor>\n",
                        qso("JA1BBB", APP_CQRLOG_PROFILE="x"))
        self.run_script("create-input-build_qsl_cards.py", src, "-o", "out.adi")
        out = self.records("out.adi")
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["MY_POTA_REF"], "JP-9001", "相手局の公園(SIG_INFO)ではない")
        self.assertEqual(list(out[0])[:3], ["QSO_DATE", "TIME_ON", "CALL"])
        self.assertNotIn("MY_POTA_REF", out[1])
        self.assertNotIn("APP_CQRLOG_PROFILE", out[1])

    def test_label_csv_pipeline(self):
        """ADIF → 局ごとCSV → 5QSO/ラベルのCSV"""
        src = self.adif("in.adi",
                        *[qso("JA1AAA", f"010{i}", COMMENT="日本語", MY_POTA_REF="JP-9001")
                          for i in range(5)],
                        qso("JA1AAA/3", "0200", my_pota_ref="JP-9002"),   # タグの大小文字は混在する
                        qso("HL1/JA1AAA", "0300", MY_POTA_REF="JP-9001"),
                        qso("JA1BBB", MY_POTA_REF="JP-9001", station=""),
                        qso("JA1CCC"),
                        qso("8J1TEST", MY_POTA_REF="JP-9001"),
                        qso("JA1RL", MY_POTA_REF="JP-9001"))
        self.run_script("build_qsl_cards.py", src, "--csv", "-o", "out")
        cards = {r["CALL"]: int(r["QSO_COUNT"]) for r in self.rows("out/qsl_cards.csv")}
        self.assertEqual(cards, {"JA1AAA": 7, "JA1BBB": 1, "JA1CCC": 1, "8J1TEST": 1, "JA1RL": 1})
        comment = lambda call: self.rows(f"out/detail/{call}.csv")[0]["QSO_COMMENT"]
        self.assertEqual(comment("JA1AAA"), "JA1ZZZ/1 MY POTA ACT REF# JP-9001")
        self.assertEqual(comment("JA1BBB"), "MY POTA ACT REF# JP-9001")
        self.assertEqual(comment("JA1CCC"), "")

        exclude = self.write("ex.txt", "# 注記\nja1rl\nREGEX:^8[J-N][0-9][A-Z0-9]{1,6}$\n")
        self.run_script("pivot_qso_for_glabels.py", "out/detail", "-o", "label.csv",
                        "--exclude-file", exclude)
        rows = self.rows("label.csv")
        self.assertEqual([r["CALL1"] for r in rows], ["JA1AAA", "JA1AAA/3", "JA1BBB", "JA1CCC"])
        self.assertEqual(len(rows[0]), 50, "10列×5QSO")
        self.assertEqual((rows[0]["QSO_DATE1"], rows[0]["TIME_ON5"]), ("2026/01/01", "01:04"))
        self.assertEqual(rows[1]["QSO_COMMENT1"], "JA1ZZZ/1 MY POTA ACT REF# JP-9002")
        self.assertEqual((rows[1]["CALL2"], rows[1]["CALL3"]), ("HL1/JA1AAA", ""))

    def test_per_call_files_and_sort(self):
        src = self.adif("in.adi", qso("JA1AAA"), qso("JA1BBB"), qso("JA1BBB", "0102"))
        self.run_script("build_qsl_cards.py", src, "--csv", "-o", "out")
        r = self.run_script("pivot_qso_for_glabels.py", "out/detail", "-c", "per", "--per-label", 1)
        self.assertEqual(sorted(p.name for p in (self.dir / "per").iterdir()),
                         ["JA1AAA.1.csv", "JA1BBB.1.csv"])
        listing = self.write("list.txt", r.stdout)
        out = self.run_script("sort_pivot_list.py", listing).stdout.split()
        self.assertEqual(out[0], "JA1BBB.1.csv")

    def test_build_from_polo(self):
        src = self.adif("in.adi", qso("JA1AAA/1", COMMENTS="JP-9001 架空公園||memo", JCCJCGAJA="JCC1101"))
        self.run_script("polo_build_qsl_cards.py", src, "--csv", "-o", "out", "-s", "JA1ZZZ",
                        "-a", "-L", "--parks-json", self.write("parks.json", "{}"))
        row = self.rows("out/detail/JA1AAA.csv")[0]
        self.assertEqual((row["STATION_CALLSIGN"], row["QSO_COMMENT"], row["JCCJCGAJA"]),
                         ("JA1ZZZ/1", "JP-9001 架空公園", "JCC1101"))


class TestJarl(Case):
    HTML = ("<div class='date'>2026年1月 現在</div><span class='callsign'>JA1AAA</span>"
            "<span class='callsign'>&nbsp;</span><span class='callsign'>JA1BBB</span>")

    def test_fetch_noqsl(self):
        m = load("fetch_jarl_noqsl.py")
        self.assertEqual(m.parse_callsigns(self.HTML), ["JA1AAA", "JA1BBB"])
        text = m.build_exclude_file_content(["JA1AAA"], m.parse_date(self.HTML), "test")
        lines = [x for x in text.splitlines() if not x.startswith("#")]
        self.assertEqual((lines[0], len(lines)), ("JA1AAA", 21), "個別1件+JARL開設局20件")
        self.assertIn("2026年1月", text)

    def test_membership_lists(self):
        m = load("check_jarl_membership.py")
        self.assertEqual(m.parse_noqsl_callsigns(self.HTML), ["JA1AAA", "JA1BBB"])
        calls = self.write("calls.txt", "ja1aaa/1\n\nJA1AAA\nJA1BBB\n")
        self.assertEqual(m.load_callsigns(calls, None), ["JA1AAA", "JA1BBB"])
        self.assertEqual(m.chunk_list([1, 2, 3], 2), [[1, 2], [3]])

        merged = self.write("ex.txt", "# 既存\nJA1AAA\n")
        self.assertEqual(m.merge_into_exclude_file(merged, ["# x", "JA1AAA", "JA1BBB"]), 1)
        text = merged.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# 既存\nJA1AAA\n"))
        self.assertEqual((text.count("JA1AAA"), text.count("JA1BBB")), (1, 1))

    @unittest.expectedFailure
    def test_known_issue_dx_prefix(self):
        # 既知の問題: HL1/JA1AAA を "HL1" として検索する。qsl_cards.csv のCALL列なら影響なし
        calls = self.write("calls.txt", "HL1/JA1AAA\n")
        self.assertEqual(load("check_jarl_membership.py").load_callsigns(calls, None), ["JA1AAA"])


class TestUtilities(Case):
    def test_find_non_ja(self):
        self.run_script("find_non_ja_calls.py", "--test")
        for name in ("JA1AAA.csv", "7K1AAA.csv", "KA6ZZZ.csv"):
            self.write(name, "")
        self.assertEqual(self.run_script("find_non_ja_calls.py", self.dir, "-c").stdout.split(), ["KA6ZZZ"])

    def test_extract_fd_6dn(self):
        lines = [qso("JA1AAA", "0000", "20260801", ""), qso("JA1BBB", "0000", "20260704", ""),
                 qso("JA1CCC", "0601", "20260802", "")]
        src = self.write("in.adi", "".join(lines).replace("QSO_DATE", "qso_date").replace("TIME_ON", "time_on"))
        self.run_script("extract_fd_6dn.py", src)
        for name, call, jcc in (("filterd-FD.adif", "JA1AAA", "JCC100123"),
                                ("filterd-6DN.adif", "JA1BBB", "JCC1224")):
            found = [r for r in self.records(name) if r]
            self.assertEqual([(r["CALL"], r["JCCJCGAJA"]) for r in found], [(call, jcc)])


if __name__ == "__main__":
    unittest.main()
