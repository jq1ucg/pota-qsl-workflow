"""2026-12 の総点検で見つけた不具合の再発防止"""
import json
import threading
import types
import unittest

from helpers import FIXTURES, ScriptCase, adif, load, qso

HEAD = "JARLエリア番号,公園REF番号,JP都道府県名,都道府県名+市区/郡名,JCC/JCG/AJA\n"


class RumlogStateCnty(ScriptCase):
    def go(self, spec, rc=0):
        a = self.write("a.adi", adif(qso()))
        return self.run_script("rumlogng-merge-adif.py", a, "-sc", spec, "-o", "o.adi", rc=rc)

    def test_plain_code(self):
        self.go("10,AJA100108")
        r = self.read_adif("o.adi")[0]
        self.assertEqual((r["MY_STATE"], r["MY_CNTY"], r["JCCJCGAJA"]), ("10", "100108", "AJA100108"))

    def test_trailing_letter_dropped_from_cnty(self):
        self.go("09,JCG09015C")
        self.assertEqual(self.read_adif("o.adi")[0]["MY_CNTY"], "09015")

    def test_state_mismatch_rejected(self):
        self.go("10,JCC0908", rc=1)


class LotwFill(ScriptCase):
    def fill(self, *recs, ref=None, args=()):
        a = self.write("a.adi", adif(*recs))
        p = self.write("ref.csv", ref) if ref else FIXTURES / "pota-ref.csv"
        r = self.run_script("polo-lotw-fill.py", a, "-p", p, "-o", "o.adi", *args)
        return self.read_adif("o.adi"), r.stderr

    def test_park_without_jcc_never_writes_empty_tags(self):
        ref = HEAD + "0,JP-2000,JP-NN(長野県),,\n"
        q = qso(MY_POTA_REF="JP-2000", MY_STATE="09", MY_CNTY="0908")
        recs, _ = self.fill(q, ref=ref, args=["--overwrite"])
        self.assertEqual((recs[0]["MY_STATE"], recs[0]["MY_CNTY"]), ("09", "0908"))
        recs, _ = self.fill(qso(MY_POTA_REF="JP-2000"), ref=ref)
        self.assertNotIn("MY_STATE", recs[0])

    def test_cross_border_follows_station_area(self):
        recs, err = self.fill(qso(MY_POTA_REF="JP-0012", STATION_CALLSIGN="JQ1UCG/1"))
        self.assertEqual(recs[0]["JCCJCGAJA"], "JCC1611")
        self.assertNotIn("先頭候補", err)

    def test_ambiguous_marker_uses_choice_or_warns(self):
        ref = HEAD + ("2,JP-0209,JP-GF(岐阜県),愛知県一宮市,JCC2004\n"
                      "2,JP-0209,JP-GF(岐阜県),岐阜県海津市,JCC1921\n")
        q = qso(MY_POTA_REF="JP-0209", COMMENT="x (JP-GF)")
        _, err = self.fill(q, ref=ref)
        self.assertIn("先頭候補を使用", err)
        recs, _ = self.fill(q, ref=ref, args=["-c", "JP-0209:2"])
        self.assertEqual(recs[0]["JCCJCGAJA"], "JCC1921")

    def test_multi_park_uses_first(self):
        recs, _ = self.fill(qso(MY_POTA_REF="JP-1338,JP-9999"))
        self.assertEqual(recs[0]["JCCJCGAJA"], "JCG09015")

    def test_no_records_adds_no_eor(self):
        self.write("e.adi", "x <EOH>\n")
        r = self.run_script("polo-lotw-fill.py", "e.adi", "-p", FIXTURES / "pota-ref.csv")
        self.assertNotIn("<eor>", r.stdout.lower())


class FdSix(ScriptCase):
    def test_header_and_tag_spelling(self):
        self.write("a.adi", "<CALL:6>JA1AAA <QSO_DATE:8:D>20260801 <TIME_ON:4>0100 <EOR> \n")
        self.run_script("extract_fd_6dn.py", "a.adi")
        text = (self.tmp / "filterd-FD.adif").read_text(encoding="utf-8")
        self.assertIn("<eoh>", text.lower())
        self.assertEqual([r.get("MY_CNTY") for r in self.read_adif("filterd-FD.adif")], ["100123"])


class Callsign(ScriptCase):
    def test_ja_calls_with_digit_prefix(self):
        for script, name in (("build_qsl_cards.py", "base_call"),
                             ("polo_build_qsl_cards.py", "base_call"),
                             ("pivot_qso_for_glabels.py", "normalize_call")):
            f = getattr(load(script), name)
            for call, want in (("HL1/7K4XYZ", "7K4XYZ"), ("KH2/8J1RL", "8J1RL"),
                               ("7K4XYZ/1", "7K4XYZ"), ("9V1/JA1ABC", "JA1ABC"),
                               ("ja1abc/2", "JA1ABC")):
                with self.subTest(script=script, call=call):
                    self.assertEqual(f(call), want)

    def test_membership_search_uses_home_call(self):
        p = self.write("c.txt", "HL1/JK1MGC\nJA1AAA/1\nJA1AAA\n")
        self.assertEqual(load("check_jarl_membership.py").load_callsigns(p, None),
                         ["JK1MGC", "JA1AAA"])


class Membership(ScriptCase):
    def test_success_after_retry_is_ok(self):
        c = load("check_jarl_membership.py")

        class Boom(Exception):
            pass
        c.TimeoutException = c.WebDriverException = Boom
        c.time = types.SimpleNamespace(sleep=lambda s: None)
        c.build_driver = lambda *a: types.SimpleNamespace(get=lambda u: None, quit=lambda: None)
        tries = []

        def search(driver, call):
            tries.append(call)
            if len(tries) == 1:
                raise Boom()
            return "×"
        c.search_one = search
        res = c.worker(1, ["JA1AAA"], True, None, 0, 2, False, 1, 1, threading.Lock(), {"done": 0})
        self.assertEqual(res, [("JA1AAA", "×", "OK")])


class PotaRef(ScriptCase):
    S = "build_pota_ref_csv.py"

    def test_multi_park_field(self):
        a = self.write("a.adi", adif(qso(STATION_CALLSIGN="JQ1UCG/0", MY_POTA_REF="JP-0001,JP-0002")))
        self.assertEqual(load(self.S).extract_pairs_from_adif(str(a), []),
                         {("0", "JP-0001"), ("0", "JP-0002")})

    def rows(self, area, codes, muni, jarl):
        b = load(self.S)
        return b.build_new_rows({(area, "JP-1")}, {"JP-1": {"locdesc": codes}},
                                b.load_jarl_area_mapping_static(),
                                {"JP-1": {"muni": muni, "jarl": jarl}}, quiet=True)

    def test_cross_border_row_matches_area(self):
        self.assertEqual(self.rows("0", "JP-NN,JP-GM", "長野県小諸市", "JCC0908"),
                         [["0", "JP-1", "JP-NN(長野県)", "長野県小諸市", "JCC0908"]])

    def test_city_of_other_prefecture_not_attached(self):
        self.assertEqual(self.rows("2", "JP-GF,JP-ME", "岐阜県海津市", "JCC1921"),
                         [["2", "JP-1", "JP-GF(岐阜県)", "岐阜県海津市", "JCC1921"],
                          ["2", "JP-1", "JP-ME(三重県)", "", ""]])

    def test_failed_lookup_is_retried(self):
        b = load(self.S)
        b.time = types.SimpleNamespace(sleep=lambda s: None)
        b.query_gsi_muni_cd = lambda *a, **k: "20208"
        cache = {"JP-1": {"muni": None, "jarl": None}}
        b.resolve_all_municipalities(["JP-1"], {"JP-1": {"lat": 1, "lon": 1}}, cache,
                                     {"20208": "長野県小諸市"}, {"20208": "JCC0908"}, quiet=True)
        self.assertEqual(cache["JP-1"]["jarl"], "JCC0908")

    def test_update_keeps_original_bytes(self):
        raw = (b"h <EOH>\r\n<CALL:6>JA1AAA <MY_POTA_REF:7>JP-1338 <COMMENT:4>"
               + "公園".encode("cp932") + b" <EOR>\r\n")
        a = self.tmp / "a.adi"
        a.write_bytes(raw)
        parks = self.write("p.json", json.dumps({"JP-1338": {"locdesc": "JP-NN"}}))
        self.run_script(self.S, "-i", a, "-s", "JQ1UCG", "-u", "--parks-json", parks,
                        "--no-muni", "-o", "r.csv")
        self.assertEqual((self.tmp / "a.adi.bak").read_bytes(), raw)
        self.assertEqual(a.read_bytes().replace(b"<station_callsign:8>JQ1UCG/0 ", b""), raw)


if __name__ == "__main__":
    unittest.main()
