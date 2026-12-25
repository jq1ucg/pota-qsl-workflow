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

import contextlib
import csv
import importlib.util
import io
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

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


class TestGolden(Case):
    def test_whole_outputs(self):
        """tests/run.py (出力全体を tests/golden と比較)"""
        r = subprocess.run([sys.executable, str(ROOT / "tests/run.py")], env=ENV,
                           stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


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


    def test_polo_rerun_skips_previous_output(self):
        """*.adi -o merged.adi を繰り返しても増えない"""
        a = self.adif("a.adi", qso("JA1AAA"))
        self.run_script("polo-merge-adif.py", a, "-o", "merged.adi")
        for _ in range(2):
            self.run_script("polo-merge-adif.py", a, "merged.adi", "-o", "merged.adi")
        self.assertEqual(len(self.records("merged.adi")), 1)
        # 自作でないファイルは、出力先と同じでも読み飛ばさない
        b = self.adif("b.adi", qso("JA1BBB"))
        r = self.run_script("polo-merge-adif.py", a, b, "-o", "b.adi")
        self.assertEqual(len(self.records("b.adi")), 2)
        self.assertIn("警告", r.stderr)


class TestDedupe(Case):
    def test_time_with_and_without_seconds(self):
        """0101 と 010100 は同じQSO(ログソフトにより秒の有無が違う)"""
        src = self.adif("in.adi", qso("JA1AAA", "0101"), qso("JA1AAA", "010100"), qso("JA1AAA", "0102"))
        for name in ("rumlogng-merge-adif.py", "polo-merge-adif.py", "create-input-build_qsl_cards.py"):
            with self.subTest(name):
                self.run_script(name, src, "-o", "out.adi", "--dedupe")
                self.assertEqual([x["TIME_ON"] for x in self.records("out.adi")], ["0101", "0102"])
        self.run_script("split_adif_by_station_callsign.py", src, "-o", "s", "--dedupe")
        self.assertEqual(len(self.records(next((self.dir / "s").iterdir()))), 2)


class TestLengths(Case):
    def test_values_survive_every_tool(self):
        """改行・行末の空白・日本語を含む値が、長さの表記とずれずに残る"""
        table = self.write("POTA-REF.csv", POTA_REF)
        address = "A\r\nB\r\nC\r\nD\r\n"
        src = self.dir / "in.adi"
        src.write_bytes(("test <EOH>\r\n" + qso("JA1AAA", APP_CQRLOG_PROFILE="1|長野県の自宅|x",
                         MY_STATE="長野", ADDRESS=address, NAME="架空", MY_POTA_REF="JP-9001",
                         QTH="x   ")).encode("utf-8"))
        for name, *args in (("rumlogng-merge-adif.py", src, "-f", "-sc", "10,AJA100108"),
                            ("polo-merge-adif.py", src, "-c", "memo"),
                            ("polo-lotw-fill.py", src, "-p", table),
                            ("create-input-build_qsl_cards.py", src)):
            with self.subTest(name):
                self.run_script(name, *args, "-o", "out.adi")
                rec = parse_adif((self.dir / "out.adi").read_bytes().decode("utf-8"))[0]
                got = [rec.get(k) for k in ("CALL", "ADDRESS", "NAME", "MY_POTA_REF", "QTH")]
                self.assertEqual(got, ["JA1AAA", address, "架空", "JP-9001", "x   "])
        self.run_script("split_adif_by_station_callsign.py", src, "-o", "s")
        rec = parse_adif(next((self.dir / "s").iterdir()).read_bytes().decode("utf-8"))[0]
        self.assertEqual((rec["ADDRESS"], rec["QTH"]), (address, "x   "))

    def test_polo_merge_length_inside_character(self):
        src = self.adif("in.adi", "<CALL:6>JA1AAA <COMMENTS:4>長野 <eor>\n")   # 文字の途中で切れる長さ
        self.run_script("polo-merge-adif.py", src, "-c", "memo", "-o", "out.adi")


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

    def test_fill_without_qso_adds_nothing(self):
        src = self.write("none.adi", "test\n<EOH>\n")
        self.run_script("polo-lotw-fill.py", "-p", self.table, src, "-o", "out.adi")
        self.assertEqual((self.dir / "out.adi").read_text(encoding="utf-8"), "test\n<EOH>\n")

    def test_cnty_format(self):
        # TQSL 2.8.6 は "11,1101" を受け付けない (docs/lotw-tqsl.md)
        self.assertEqual(self.fill()[0]["MY_CNTY"], "1101")
        src = self.adif("r.adi", qso("JA1AAA"))
        self.run_script("rumlogng-merge-adif.py", src, "-o", "r.out", "-sc", "09,JCG09015C")
        self.assertEqual(self.records("r.out")[0]["MY_CNTY"], "09015")

    def test_old_cnty_format_is_repaired(self):
        old = {"MY_POTA_REF": "JP-9001", "MY_STATE": "11", "MY_CNTY": "11,1101"}
        src = self.adif("in.adi", qso("JA1AAA", **old))
        self.run_script("polo-lotw-fill.py", "-p", self.table, src, "-o", "a.adi")
        self.assertEqual(self.records("a.adi")[0]["MY_CNTY"], "1101")
        for extra in ([], ["-p", self.table]):
            self.run_script("smarthamlog_lotw_upload.py", src, "-o", "l", "--tqsl-config", "none", *extra)
            self.assertEqual(self.records(next((self.dir / "l").glob("*.adif")))[0]["MY_CNTY"], "1101")

    def test_fill_picks_row_by_station_area(self):
        src = self.adif("in.adi", qso("JA1AAA", MY_POTA_REF="JP-9002"),
                        qso("JA1BBB", MY_POTA_REF="JP-9002", COMMENT="(JP-NN)"),
                        qso("JA1CCC", MY_POTA_REF="JP-9001,JP-9002"),
                        qso("JA1DDD", MY_POTA_REF="JP-9002", station="JA1ZZZ/1/P"))
        self.run_script("polo-lotw-fill.py", "-p", self.table, src, "-o", "a.adi")
        self.assertEqual([r.get("MY_STATE") for r in self.records("a.adi")], ["16", "09", "11", "16"])
        self.run_script("polo-lotw-fill.py", "-p", self.table, src, "-o", "b.adi", "-c", "JP-9002:1")
        self.assertEqual(self.records("b.adi")[0]["MY_STATE"], "09", "-c の指定が優先")

    def test_empty_values(self):
        """空の既存タグは「無い」のと同じ。JCCが空の公園には何も書かない"""
        self.write("POTA-REF.csv", POTA_REF + "1,JP-9004,JP-KN(神奈川県),,\n")
        empty = {"MY_STATE": "", "MY_CNTY": "", "JCCJCGAJA": ""}
        src = self.adif("in.adi", qso("JA1AAA", MY_POTA_REF="JP-9001", **empty),
                        qso("JA1BBB", MY_POTA_REF="JP-9004"))
        self.run_script("polo-lotw-fill.py", "-p", self.table, src, "-o", "a.adi")
        a, b = self.records("a.adi")
        self.assertEqual((a["MY_STATE"], a["MY_CNTY"], a["JCCJCGAJA"]), ("11", "1101", "JCC1101"))
        self.assertNotIn("MY_CNTY", b)
        self.run_script("smarthamlog_lotw_upload.py", "-p", self.table, src, "-o", "l", "--tqsl-config", "none")
        self.assertEqual(self.records(next((self.dir / "l").glob("*.adif")))[0]["MY_CNTY"], "1101")
        self.run_script("rumlogng-merge-adif.py", src, "-o", "r.adi", "-sc", "10,AJA100108")
        self.assertEqual(self.records("r.adi")[0]["MY_STATE"], "10")

    def test_marker_skips_row_with_another_prefecture(self):
        self.write("POTA-REF.csv", POTA_REF + "2,JP-9006,JP-AI(愛知県),愛知県架空市,JCC2001\n"
                   "2,JP-9006,JP-GF(岐阜県),愛知県架空市,JCC2001\n2,JP-9006,JP-GF(岐阜県),岐阜県架空市,JCC1901\n")
        src = self.adif("in.adi", qso("JA1AAA", MY_POTA_REF="JP-9006", COMMENTS="(JP-GF)"))
        self.run_script("polo-lotw-fill.py", "-p", self.table, src, "-o", "a.adi")
        self.assertEqual(self.records("a.adi")[0]["MY_CNTY"], "1901")

    def test_build_pota_ref_survives_dropped_connection(self):
        m = load("build_pota_ref_csv.py")
        def drop(*a, **k):
            raise ConnectionResetError
        with mock.patch.object(m.urllib.request, "urlopen", drop):
            self.assertIsNone(m.query_gsi_muni_cd(1, 1))

    def test_choice_of_contradictory_row_is_reported(self):
        """-c で、県名と市区町村の県が食い違う行を選んだら知らせる"""
        self.write("POTA-REF.csv", POTA_REF + "2,JP-9006,JP-AI(愛知県),愛知県架空市,JCC2001\n"
                   "2,JP-9006,JP-GF(岐阜県),愛知県架空市,JCC2001\n")
        src = self.adif("in.adi", qso("JA1AAA", MY_POTA_REF="JP-9006"))
        for n, count in ((1, 0), (2, 1)):
            r = self.run_script("polo-lotw-fill.py", "-p", self.table, src, "-o", "a.adi", "-c", f"JP-9006:{n}")
            self.assertEqual(r.stderr.count("食い違"), count, r.stderr)
        r = self.run_script("polo-lotw-fill.py", "-p", self.table, "-lc")
        self.assertEqual([l[:3] for l in r.stdout.splitlines() if "食い違" in l], ["  2"])

    def test_existing_state_of_another_prefecture_is_reported(self):
        """残した MY_STATE と、付けた MY_CNTY の県が違うとTQSLに拒否される"""
        src = self.adif("in.adi", qso("JA1AAA", MY_POTA_REF="JP-9001", MY_STATE="13"))
        for args in (["polo-lotw-fill.py", src, "-o", "a.adi"],
                     ["smarthamlog_lotw_upload.py", src, "-o", "l", "--tqsl-config", "none"]):
            self.assertIn("県が違います", self.run_script(args[0], *args[1:], "-p", self.table).stderr)
            self.assertNotIn("県が違います", self.run_script(args[0], *args[1:], "-p", self.table, "--overwrite").stderr)

    @unittest.skipIf(os.name == "nt", "偽TQSLはPOSIXのみ")
    def test_sign_only_keeps_earlier_tq8(self):
        # 署名済みのQSOは次から重複扱いになるので、送信前の.tq8を失うと送れなくなる
        fake = self.write("tqsl", '#!/bin/sh\nwhile [ "$1" != "-o" ]; do shift; done\n'
                                  'for a; do :; done; cat "$a" > "$2"\n')
        fake.chmod(0o755)
        for call in ("JA1AAA", "JA1BBB"):
            self.run_script("smarthamlog_lotw_upload.py", self.adif("in.adi", qso(call)), "-o", "l",
                            "--sign-only", "--tqsl", fake, "--tqsl-config", "none")
        signed = "".join(p.read_text(encoding="utf-8") for p in (self.dir / "l").glob("*.tq8"))
        self.assertIn("JA1AAA", signed)
        self.assertIn("JA1BBB", signed)

    def test_station_case_does_not_split_files(self):
        # 大小文字だけ違うファイル名は、Mac/Windowsでは片方が上書きされて消える
        src = self.adif("in.adi", qso("JA1AAA"), qso("JA1BBB", station="ja1zzz/1"))
        self.run_script("split_adif_by_station_callsign.py", src, "-o", "s")
        self.run_script("smarthamlog_lotw_upload.py", src, "-o", "l", "--tqsl-config", "none")
        for d in ("s", "l"):
            files = list((self.dir / d).iterdir())
            self.assertEqual([len(self.records(f)) for f in files], [2], d)

    def test_tqsl_precheck_and_bad_freq(self):
        config = self.write("config.xml", """<tqslconfig><field Id="JA_PREFECTURE"><enums>
            <enum value="11"/></enums></field><field Id="JA_CITY_GUN_KU"><enums dependency="11">
            <enum value="1101"/></enums></field></tqslconfig>""")
        src = self.adif("in.adi", qso("JA1AAA", MY_POTA_REF="JP-9001", FREQ=".."))
        for fmt, message in (("plain", "問題なし"), ("state", "要確認 1 組")):
            r = self.run_script("smarthamlog_lotw_upload.py", "-p", self.table, src, "-o", "l",
                                "--tqsl-config", config, "--cnty-format", fmt)
            self.assertIn(message, r.stderr)

    @unittest.skipIf(os.name == "nt", "偽TQSLはPOSIXのみ")
    def test_tqsl_output_in_another_encoding(self):
        fake = self.write("tqsl", "#!/bin/sh\nprintf '\\203\\377'\nexit 0\n")
        fake.chmod(0o755)
        self.run_script("smarthamlog_lotw_upload.py", self.adif("in.adi", qso("JA1AAA")), "-o", "l",
                        "--upload", "--tqsl", fake, "--tqsl-config", "none")

    def test_build_pota_ref_two_parks_and_border(self):
        parks = self.write("parks.json", """{"JP-9003": {"locdesc": "JP-KN", "lat": 35, "lon": 139},
            "JP-9005": {"locdesc": "JP-GM,JP-NN", "lat": 36, "lon": 138}}""")
        src = self.adif("in.adi", qso("JA1AAA", MY_POTA_REF="JP-9001,JP-9003"),
                        qso("JA1BBB", MY_POTA_REF="JP-9005"))
        self.run_script("build_pota_ref_csv.py", "-i", src, "-o", self.table,
                        "--parks-json", parks, "--no-muni")
        added = [(r["JARLエリア番号"], r["公園REF番号"], r["JP都道府県名"][:5])
                 for r in self.rows("POTA-REF.csv") if r["公園REF番号"] > "JP-9002"]
        self.assertEqual(added, [("1", "JP-9003", "JP-KN"), ("1", "JP-9005", "JP-GM")])

    def test_build_pota_ref_does_not_copy_jcc_across_prefectures(self):
        m = load("build_pota_ref_csv.py")
        parks = {"JP-9005": {"locdesc": "JP-KN,JP-TK", "lat": 1, "lon": 1}}
        muni = {"JP-9005": {"muni": "神奈川県架空市", "jarl": "JCC1101"}}
        areas = m.load_jarl_area_mapping_static()
        for rows in (m.build_new_rows({("1", "JP-9005")}, parks, areas, muni, quiet=True),
                     m.build_full_rows(parks, areas, muni, quiet=True)):
            self.assertEqual([r[2:] for r in rows], [["JP-KN(神奈川県)", "神奈川県架空市", "JCC1101"],
                                                     ["JP-TK(東京都)", "", ""]])

    def test_build_pota_ref_retries_failed_lookup(self):
        m = load("build_pota_ref_csv.py")
        m.GSI_REQUEST_INTERVAL_SEC = 0
        m.query_gsi_muni_cd = lambda *a, **k: "14999"
        cache = {"JP-9003": {"muni": None, "jarl": None}}   # 前回の通信失敗の記録
        m.resolve_all_municipalities(["JP-9003"], {"JP-9003": {"lat": 1, "lon": 1}}, cache,
                                     {"14999": "神奈川県架空市"}, {"14999": "JCC1101"}, quiet=True)
        self.assertEqual(cache["JP-9003"]["jarl"], "JCC1101")

    def test_build_pota_ref_update_keeps_original(self):
        parks = self.write("parks.json", '{"JP-9003": {"locdesc": "JP-KN", "lat": 35, "lon": 139}}')
        args = ["-s", "JA1ZZZ", "-u", "--parks-json", parks, "--no-muni", "-o", self.table]
        original = qso("JA1AAA", station="", QTH="長野県", MY_POTA_REF="JP-9003").encode().replace(b"\n", b"\r\n")
        src = self.dir / "u.adi"
        src.write_bytes(original)
        self.run_script("build_pota_ref_csv.py", "-i", src, *args, "--dry-run")
        self.assertEqual(src.read_bytes(), original, "--dry-run は書き込まない")
        self.run_script("build_pota_ref_csv.py", "-i", src, *args)
        self.assertEqual((self.dir / "u.adi.bak").read_bytes(), original)
        self.assertEqual(self.records("u.adi")[0]["STATION_CALLSIGN"], "JA1ZZZ/1")
        sjis = original.decode().encode("cp932")
        src.write_bytes(sjis)
        self.run_script("build_pota_ref_csv.py", "-i", src, *args)
        self.assertEqual(src.read_bytes(), sjis, "UTF-8でないファイルは壊さず見送る")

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

    def test_leftover_stations_are_reported(self):
        """同じ出力先を使い回すと、前回の局がラベルに混ざる"""
        for name in ("build_qsl_cards.py", "polo_build_qsl_cards.py"):
            with self.subTest(name):
                out = name[:4]
                self.run_script(name, self.adif("a.adi", qso("JA1AAA")), "-o", out)
                b = self.adif("b.adi", qso("JA1BBB"))
                self.assertIn("JA1AAA.csv", self.run_script(name, b, "-o", out).stderr)
                self.assertTrue((self.dir / out / "detail/JA1AAA.csv").exists(), "勝手に消さない")
                self.assertEqual(self.run_script(name, b, "-o", out, "--clean").stderr, "")
                self.assertEqual([p.name for p in (self.dir / out / "detail").iterdir()], ["JA1BBB.csv"])

    def test_pivot_per_call_reports_leftovers(self):
        """-c の出力先に前回の局が残ると、そのまま印刷される"""
        head = "CALL,QSO_DATE,TIME_ON,BAND,MODE,RST_SENT,RST_RCVD,QSO_COMMENT\n"
        for call, others in (("JA1AAA", []), ("JA1BBB", ["JA1AAA.5.csv"])):
            src = self.write("in.csv", f"{head}{call},20260101,0101,40m,CW,599,599,\n")
            err = self.run_script("pivot_qso_for_glabels.py", src, "-c", "per").stderr
            self.assertEqual(re.findall(r"\w+\.5\.csv", err), others)
        self.assertTrue((self.dir / "per/JA1AAA.5.csv").exists(), "勝手に消さない")

    def test_pivot_rejects_bad_per_label(self):
        src = self.write("in.csv", "CALL,QSO_DATE,TIME_ON,BAND,MODE,RST_SENT,RST_RCVD,QSO_COMMENT\n"
                                   "JA1AAA,20260101,0101,40m,CW,599,599,\n")
        for n in ("0", "-1"):
            with self.subTest(n):
                self.assertIn("--per-label", self.run_script(
                    "pivot_qso_for_glabels.py", src, "--per-label", n, rc=2).stderr)

    def test_build_reads_stdin(self):
        src = self.adif("in.adi", qso("JA1AAA"))
        with open(src, "rb") as f:
            subprocess.run([sys.executable, str(ROOT / "build_qsl_cards.py"), "-", "--csv", "-o", "o"],
                           cwd=self.dir, env=ENV, stdin=f, capture_output=True, check=True)
        self.assertEqual(self.rows("o/qsl_cards.csv")[0]["CALL"], "JA1AAA")

    def test_exclude_file_with_bom(self):
        src = self.adif("in.adi", qso("JA1AAA"), qso("JA1BBB"))
        self.run_script("build_qsl_cards.py", src, "--csv", "-o", "o")
        exclude = self.write("ex.txt", "\ufeffJA1AAA\n")   # Windowsのメモ帳で保存した場合
        self.run_script("pivot_qso_for_glabels.py", "o/detail", "-o", "l.csv", "--exclude-file", exclude)
        self.assertEqual([r["CALL1"] for r in self.rows("l.csv")], ["JA1BBB"])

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


class TestCalls(Case):
    CASES = {"JA1AAA": "JA1AAA", "ja1aaa/1": "JA1AAA", "JA1AAA/QRP": "JA1AAA", "HL1/JA1AAA": "JA1AAA",
             "HL3/NZ4E": "NZ4E", "JA1AAA/HL1": "JA1AAA", "KH0/7K1AAA": "7K1AAA", "7K1AAA/1": "7K1AAA",
             "VK9X/JA1AAA": "JA1AAA", "JA1AAA/VK9X": "JA1AAA", "F/JA1AAA/P": "JA1AAA",
             "8J1TEST/1": "8J1TEST", "DL/8N100A": "8N100A", "3D2/JA1AAA": "JA1AAA"}

    def test_every_script_agrees_on_the_base_call(self):
        jarl = load("check_jarl_membership.py")
        funcs = {"build": load("build_qsl_cards.py").base_call,
                 "polo_build": load("polo_build_qsl_cards.py").base_call,
                 "pivot": load("pivot_qso_for_glabels.py").normalize_call, "jarl": jarl.base_call}
        for name, func in funcs.items():
            for call, expected in self.CASES.items():
                with self.subTest(name, call=call):
                    self.assertEqual(func(call), expected)


class TestJarl(Case):
    def test_retry_success_is_ok(self):
        """1回失敗して再試行で成功した非会員局が、除外リストから漏れない"""
        m = load("check_jarl_membership.py")
        class Error(Exception):
            pass
        m.TimeoutException = m.WebDriverException = Error
        class Driver:
            def get(self, url): pass
            def quit(self): pass
        m.build_driver = lambda *a: Driver()
        m.time = type("T", (), {"sleep": staticmethod(lambda s: None)})
        answers = [Error(), "×"]
        def search(driver, call):
            a = answers.pop(0)
            if isinstance(a, Exception):
                raise a
            return a
        m.search_one = search
        with contextlib.redirect_stderr(io.StringIO()):
            res = m.worker(1, ["JA1AAA"], True, None, 0, 2, False, 1, 1, threading.Lock(), {"done": 0})
        self.assertEqual(res, [("JA1AAA", "×", "OK")])
        self.assertIn("JA1AAA", m.build_exclude_lines(res, "x"))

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

    def test_crashed_worker_keeps_its_calls(self):
        m = load("check_jarl_membership.py")
        m._require_selenium = lambda: None
        def crash(*a):
            raise RuntimeError("x")
        m.worker = crash
        calls = self.write("calls.txt", "JA1AAA\nJA1BBB\n")
        with mock.patch.object(sys, "argv", ["x", str(calls), "-o", str(self.dir / "o.csv")]), \
                contextlib.redirect_stderr(io.StringIO()):
            m.main()
        with open(self.dir / "o.csv", encoding="utf-8-sig") as fp:
            self.assertEqual([(r["CALL"], r["STATUS"][:5]) for r in csv.DictReader(fp)],
                             [("JA1AAA", "ERROR"), ("JA1BBB", "ERROR")])

    def test_dx_prefix(self):
        calls = self.write("calls.txt", "HL1/JA1AAA\n")
        self.assertEqual(load("check_jarl_membership.py").load_callsigns(calls, None), ["JA1AAA"])


class TestUtilities(Case):
    def test_find_non_ja(self):
        self.run_script("find_non_ja_calls.py", "--test")
        for name in ("JA1AAA.csv", "7K1AAA.csv", "KA6ZZZ.csv", "8N3TESTA.5.csv", "8J100A.csv"):
            self.write(name, "")
        self.assertEqual(self.run_script("find_non_ja_calls.py", self.dir, "-c").stdout.split(), ["KA6ZZZ"])

    def test_extract_fd_6dn_replaces_existing_tags(self):
        """同じタグが二重になると、読む側によって古い値が使われる"""
        src = self.write("in.adi", qso("JA1AAA", "0000", "20260801", "JA1ZZZ/9", NAME="山田", MY_STATE="99"))
        self.run_script("extract_fd_6dn.py", src)
        text = (self.dir / "filterd-FD.adif").read_text(encoding="utf-8")
        self.assertEqual((text.upper().count("<STATION_CALLSIGN:"), text.upper().count("<MY_STATE:")), (1, 1))
        r = self.records("filterd-FD.adif")[0]
        self.assertEqual((r["STATION_CALLSIGN"], r["MY_STATE"], r["NAME"]), ("JL1ICY/1", "10", "山田"))

    def test_extract_fd_6dn_uppercase(self):
        src = self.write("in.adi", qso("JA1AAA", "0000", "20260801", "").replace("<eor>", "<EOR>"))
        self.run_script("extract_fd_6dn.py", src)
        found = self.records("filterd-FD.adif")
        self.assertEqual([(r.get("CALL"), r.get("MY_CNTY")) for r in found], [("JA1AAA", "100123")])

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
