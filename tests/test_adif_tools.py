"""ADIFの結合・補完・分割と POTA-REF.csv の作成"""
import json
import unittest
from datetime import date

from helpers import FIXTURES, ScriptCase, adif, load, qso

REF = FIXTURES / "pota-ref.csv"


class RumlogMerge(ScriptCase):
    S = "rumlogng-merge-adif.py"

    def test_no_eoh_and_dedupe(self):
        a = self.write("a.adi", adif(qso(), qso(call="JA1BBB"), header=""))
        b = self.write("b.adi", adif(qso(), header=""))
        self.run_script(self.S, a, b, "--dedupe", "-o", "o.adi")
        self.assertEqual([r["CALL"] for r in self.read_adif("o.adi")], ["JA1AAA", "JA1BBB"])

    def test_tags_skip_existing_unless_force(self):
        a = self.write("a.adi", adif(qso(STATION_CALLSIGN="JL1ICY"), qso(call="JA1BBB")))
        args = [self.S, a, "-s", "JL1ICY/3", "-sc", "10,AJA100108", "-o", "o.adi"]
        self.run_script(*args)
        recs = self.read_adif("o.adi")
        self.assertEqual([r["STATION_CALLSIGN"] for r in recs], ["JL1ICY", "JL1ICY/3"])
        self.assertEqual((recs[0]["MY_STATE"], recs[0]["JCCJCGAJA"]), ("10", "AJA100108"))
        self.run_script(*args, "-f")
        self.assertEqual({r["STATION_CALLSIGN"] for r in self.read_adif("o.adi")}, {"JL1ICY/3"})


class PoloMerge(ScriptCase):
    S = "polo-merge-adif.py"

    def test_dedupe_and_comment_targets(self):
        a = self.write("a.adi", adif(qso(COMMENTS="既存", QSLMSG="old")))
        for opts, tag, want in (([], "COMMENTS", "既存 TNX"), (["-qma"], "QSLMSG", "old TNX"),
                                (["-qmr"], "QSLMSG", "TNX")):
            with self.subTest(opts=opts):
                self.run_script(self.S, a, a, "--dedupe", "-c", "TNX", *opts, "-o", "o.adi")
                recs = self.read_adif("o.adi")
                self.assertEqual((len(recs), recs[0][tag]), (1, want))


class LotwFill(ScriptCase):
    S = "polo-lotw-fill.py"

    def fill(self, *recs, args=()):
        a = self.write("a.adi", adif(*recs))
        r = self.run_script(self.S, a, "-p", REF, "-o", "o.adi", *args)
        return self.read_adif("o.adi"), r.stderr

    def test_fill(self):
        recs, _ = self.fill(qso(MY_POTA_REF="JP-1338"), qso(call="JA1BBB"))
        self.assertEqual((recs[0]["MY_STATE"], recs[0]["JCCJCGAJA"]), ("09", "JCG09015"))
        self.assertNotIn("MY_STATE", recs[1])

    def test_cnty_is_plain_code(self):
        """'09,09015' の形はTQSL 2.8.6 が受け付けない。旧版の出力も --overwrite で直ること"""
        recs, _ = self.fill(qso(MY_POTA_REF="JP-1338"))
        self.assertEqual(recs[0]["MY_CNTY"], "09015")
        old = qso(MY_POTA_REF="JP-1338", MY_STATE="09", MY_CNTY="09,09015")
        recs, _ = self.fill(old, args=["--overwrite"])
        self.assertEqual(recs[0]["MY_CNTY"], "09015")

    def test_cross_border_choice_priority(self):
        plain = qso(MY_POTA_REF="JP-0012")
        recs, err = self.fill(plain)
        self.assertEqual(recs[0]["JCCJCGAJA"], "JCC0908")
        self.assertIn("先頭候補を使用", err)
        recs, _ = self.fill(plain, args=["-c", "JP-0012:2"])
        self.assertEqual(recs[0]["JCCJCGAJA"], "JCC1611")
        recs, _ = self.fill({**plain, "COMMENT": "公園 (JP-NN)"}, args=["-c", "JP-0012:2"])
        self.assertEqual(recs[0]["JCCJCGAJA"], "JCC0908")


class Split(ScriptCase):
    def test_split_sorted(self):
        a = self.write("a.adi", adif(
            qso(time="0200", STATION_CALLSIGN="JQ1UCG/1"),
            qso(time="0100", STATION_CALLSIGN="JQ1UCG/1"),
            qso(STATION_CALLSIGN="JQ1UCG/2"), qso()))
        r = self.run_script("split_adif_by_station_callsign.py", a, "-o", "out")
        today = f"{date.today():%Y%m%d}"
        self.assertEqual(sorted(p.name for p in (self.tmp / "out").iterdir()),
                         [f"{today}-JQ1UCG-1_lotw.adif", f"{today}-JQ1UCG-2_lotw.adif"])
        self.assertEqual([x["TIME_ON"] for x in self.read_adif(f"out/{today}-JQ1UCG-1_lotw.adif")],
                         ["0100", "0200"])
        self.assertIn("STATION_CALLSIGNなし(スキップ) 1 件", r.stderr)


class FdSix(ScriptCase):
    def extract(self):
        low = lambda **k: {a.lower(): b for a, b in qso(**k).items()}
        a = self.write("a.adi", adif(low(date="20260801"), low(date="20260704"),
                                     low(date="20260901"), eor="<eor>"))
        self.run_script("extract_fd_6dn.py", a)
        # 先頭の "Generated ADIF File <eor>" は空レコードになるので除く
        return [[r for r in self.read_adif(f"filterd-{n}.adif") if r] for n in ("FD", "6DN")]

    def test_periods(self):
        fd, six = self.extract()
        self.assertEqual([[r["QSO_DATE"] for r in x] for x in (fd, six)],
                         [["20260801"], ["20260704"]])

    def test_added_tags_read_back_whole(self):
        """長さの指定が値と合わず、MY_CNTYの末尾が欠けていたことがある"""
        tags = ("STATION_CALLSIGN", "MY_STATE", "MY_CNTY", "JCCJCGAJA")
        fd, six = self.extract()
        self.assertEqual([fd[0][t] for t in tags], ["JL1ICY/1", "10", "100123", "JCC100123"])
        self.assertEqual([six[0][t] for t in tags], ["JL1ICY/1", "12", "1224", "JCC1224"])


class PotaRef(ScriptCase):
    S = "build_pota_ref_csv.py"

    def setUp(self):
        super().setUp()
        self.adi = self.write("logs/a.adi", adif(
            qso(STATION_CALLSIGN="JQ1UCG/0", MY_POTA_REF="JP-0012"),
            qso(STATION_CALLSIGN="JQ1UCG/0", MY_POTA_REF="JP-2000")))
        self.parks = self.write("parks.json", json.dumps(
            {"JP-2000": {"locdesc": "JP-NN", "lat": 36, "lon": 138}}))
        self.table = self.write("ref.csv", REF.read_text(encoding="utf-8"))

    def build(self, *args):
        return self.run_script(self.S, "-i", self.adi, "-o", self.table,
                               "--parks-json", self.parks, "--no-muni", *args)

    def test_append_keeps_existing_rows(self):
        before = self.read_csv("ref.csv")
        self.build()
        after = self.read_csv("ref.csv")
        self.assertEqual(len(after), len(before) + 1)
        for row in before:  # ユーザー指定のJCC等が書き換わらないこと
            self.assertIn(row, after)
        self.assertIn(("0", "JP-2000", "JP-NN(長野県)"), [tuple(r.values())[:3] for r in after])

    def test_second_run_and_dry_run_change_nothing(self):
        orig = self.table.read_bytes()
        self.build("--dry-run")
        self.assertEqual(self.table.read_bytes(), orig)
        self.build()
        once = self.table.read_bytes()
        self.build()
        self.assertEqual(self.table.read_bytes(), once)

    def test_area(self):
        f = load(self.S).area_from_station_callsign
        self.assertEqual([f(c) for c in ("JQ1UCG/2", "JQ1UCG/2/P", "JQ1UCG")], ["2", "2", None])


if __name__ == "__main__":
    unittest.main()
