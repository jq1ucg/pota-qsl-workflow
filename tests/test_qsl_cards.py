"""QSLカード用CSVと確認ツール"""
import csv
import json
import unittest

from helpers import ScriptCase, adif, load, qso

CALLS = {"JQ1UCG": "JQ1UCG", "JQ1UCG/1": "JQ1UCG", "JQ1UCG/QRP": "JQ1UCG",
         "HL1/JK1MGC": "JK1MGC", "HL3/AK1A": "AK1A", "NZ4E": "NZ4E"}


class Cards(ScriptCase):
    def test_same_callsign_rule_in_three_scripts(self):
        for script, name in (("build_qsl_cards.py", "base_call"),
                             ("polo_build_qsl_cards.py", "base_call"),
                             ("pivot_qso_for_glabels.py", "normalize_call")):
            for call, want in CALLS.items():
                with self.subTest(script=script, call=call):
                    self.assertEqual(getattr(load(script), name)(call), want)

    def test_build(self):
        a = self.write("a.adi", adif(
            qso(call="JA1AAA/1", time="0200", COMMENT="日本語", MY_POTA_REF="JP-0012", RST_SENT="599"),
            qso(time="0100"), qso(call="K1A")))
        self.run_script("build_qsl_cards.py", a, "-o", "out")
        cards = {r["CALL"]: r for r in self.read_csv("out/qsl_cards.csv")}
        self.assertEqual({k: v["QSO_COUNT"] for k, v in cards.items()}, {"JA1AAA": "2", "K1A": "1"})
        detail = self.read_csv("out/detail/JA1AAA.csv")
        self.assertEqual([r["TIME_ON"] for r in detail], ["0100", "0200"])
        self.assertEqual((detail[1]["RST_SENT"], detail[1]["QSO_COMMENT"]),
                         ("599", "MY POTA ACT REF# JP-0012"))
        self.assertEqual(len(self.read_adif("out/JA1AAA.adif")), 2)

    def test_polo_build(self):
        a = self.write("a.adi", adif(
            qso(COMMENTS="TNX JP-0012 ACT ! || CU", MY_POTA_REF="JP-0012", JCCJCGAJA="JCC0908"),
            qso(time="0200", STATION_CALLSIGN="JL1ICY/5")))
        parks = self.write("p.json", json.dumps({"JP-0012": {"locdesc": "JP-NN,JP-GM"}}))
        self.run_script("polo_build_qsl_cards.py", a, "--csv", "-o", "out", "-a", "-L",
                        "-s", "JL1ICY", "--parks-json", parks)
        d = self.read_csv("out/detail/JA1AAA.csv")
        self.assertEqual((d[0]["STATION_CALLSIGN"], d[0]["QSO_COMMENT"], d[0]["JCCJCGAJA"]),
                         ("JL1ICY/0", "TNX JP-0012 ACT!", "JCC0908"))
        self.assertEqual(d[1]["STATION_CALLSIGN"], "JL1ICY/5")
        self.run_script("polo_build_qsl_cards.py", a, "--csv", "-o", "out")
        self.assertEqual(self.read_csv("out/detail/JA1AAA.csv")[0]["QSO_COMMENT"],
                         "My POTA Act Ref# TNX JP-0012 ACT ! || CU")


class Pivot(ScriptCase):
    def setUp(self):
        super().setUp()
        cols = ["CALL", "QSO_DATE", "TIME_ON", "BAND", "MODE", "RST_SENT", "RST_RCVD", "QSO_COMMENT"]
        with open(self.tmp / "in.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cols)
            for i in range(6, 0, -1):
                w.writerow(["JA1AAA", "20260101", f"0{i}00", "40m", "CW", "599", "599", "x"])
            w.writerow(["JA1RL", "20260101", "0100", "40m", "CW", "599", "599", "x"])
            w.writerow(["K1ABC/7", "20260101", "0100", "40m", "CW", "599", "599", "x"])
        self.excl = self.write("ex.txt", "# c\nk1abc\nREGEX:^JA[0-9]RL$\n")

    def test_wide_rows(self):
        self.run_script("pivot_qso_for_glabels.py", "in.csv", "-o", "o.csv",
                        "--exclude-file", self.excl)
        rows = self.read_csv("o.csv")
        self.assertEqual(len(rows), 2)
        self.assertEqual((rows[0]["QSO_DATE1"], rows[0]["TIME_ON1"], rows[0]["TIME_ON5"]),
                         ("2026/01/01", "01:00", "05:00"))
        self.assertEqual((rows[1]["TIME_ON1"], rows[1]["CALL2"]), ("06:00", ""))

    def test_per_call_output_feeds_sort_list(self):
        r = self.run_script("pivot_qso_for_glabels.py", "in.csv", "-c", "out")
        self.assertEqual(sorted(p.name for p in (self.tmp / "out").iterdir()),
                         ["JA1AAA.5.csv", "JA1RL.5.csv", "K1ABC.5.csv"])
        s = self.run_script("sort_pivot_list.py", "-", "--top", "1", stdin=r.stdout)
        self.assertEqual(s.stdout.split(), ["JA1AAA.5.csv", "(2ラベル)(6QSO)"])


class Checks(ScriptCase):
    HTML = ("<div class='date'>2026年1月1日</div><span class='callsign'>JA1AAA</span>"
            "<span class='callsign'>&nbsp;</span>")

    def test_find_non_ja_self_test(self):
        self.run_script("find_non_ja_calls.py", "--test")

    def test_noqsl_list_readable_by_pivot(self):
        pivot = load("pivot_qso_for_glabels.py")
        f, c = load("fetch_jarl_noqsl.py"), load("check_jarl_membership.py")
        for calls, text in (
                (f.parse_callsigns(self.HTML), f.build_exclude_file_content(["JA1AAA"], "d", "u")),
                (c.parse_noqsl_callsigns(self.HTML), c.build_noqsl_exclude_content(["JA1AAA"], "d", "u"))):
            self.assertEqual(calls, ["JA1AAA"])
            exact, pats = pivot.load_exclude_file(self.write("x.txt", text))
            self.assertEqual([pivot.is_excluded(x, exact, pats)
                              for x in ("JA1AAA", "JA1RL", "JA9YRL", "JA1BBB")],
                             [True, True, True, False])

    def test_membership_result_and_merge(self):
        c = load("check_jarl_membership.py")
        for text, want in (("○ YES", False), ("○ NO", True), ("×", True),
                           ("○ YES via JA1AAA", False), ("", False)):
            with self.subTest(text=text):
                self.assertEqual(c.is_nonforwardable(text), want)
        p = self.write("ex.txt", "JA1AAA\n")
        self.assertEqual(c.merge_into_exclude_file(p, ["# x", "ja1aaa", "JA1BBB"]), 1)
        self.assertEqual(c.chunk_list(list(range(5)), 2), [[0, 1], [2, 3, 4]])


if __name__ == "__main__":
    unittest.main()
