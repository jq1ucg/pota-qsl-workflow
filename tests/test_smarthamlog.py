"""smarthamlog_lotw_upload.py"""
import json
import os
import subprocess
import sys
import unittest
from datetime import date

from helpers import FIXTURES, ROOT, ScriptCase, adif, load, qso

SCRIPT = "smarthamlog_lotw_upload.py"


def shl(station="JQ1UCG/0", park="JP-0012", **kw):
    return qso(STATION_CALLSIGN=station, MY_SIG="POTA", MY_SIG_INFO=park, **kw)


class Base(ScriptCase):
    def go(self, *records, args=(), rc=0, env=None):
        src = self.write("in.adi", adif(*records))
        return self.run_script(SCRIPT, src, "-p", FIXTURES / "pota-ref.csv",
                               "-o", "out", "--tqsl-config", FIXTURES / "config.xml",
                               *args, rc=rc, env=env)

    def out(self, station="JQ1UCG-0"):
        return self.read_adif(f"out/{date.today():%Y%m%d}-{station}_lotw.adif")


class Normalize(Base):
    def test_park_and_location_fields(self):
        self.go(shl())
        rec = self.out()[0]
        self.assertEqual((rec["MY_POTA_REF"], rec["MY_STATE"], rec["MY_CNTY"], rec["JCCJCGAJA"]),
                         ("JP-0012", "09", "0908", "JCC0908"))

    def test_cross_border_park_follows_station_area(self):
        self.go(shl("JQ1UCG/0"), shl("JQ1UCG/1"))
        self.assertEqual(self.out("JQ1UCG-0")[0]["MY_CNTY"], "0908")
        self.assertEqual(self.out("JQ1UCG-1")[0]["MY_CNTY"], "1611")

    def test_legacy_cnty_format(self):
        self.go(shl(), args=["--cnty-format", "state"])
        self.assertEqual(self.out()[0]["MY_CNTY"], "09,0908")

    def test_existing_location_kept_unless_overwrite(self):
        self.go(shl(MY_STATE="16", MY_CNTY="1611"))
        self.assertEqual(self.out()[0]["MY_CNTY"], "1611")
        self.go(shl(MY_STATE="16", MY_CNTY="1611"), args=["--overwrite"])
        self.assertEqual(self.out()[0]["MY_CNTY"], "0908")

    def test_dstar_kept_by_default(self):
        dv = shl(mode="DIGITALVOICE", SUBMODE="DSTAR")
        self.go(dv)
        rec = self.out()[0]
        self.assertEqual((rec["MODE"], rec["SUBMODE"]), ("DIGITALVOICE", "DSTAR"))
        for opt, mode in (("dstar", "DSTAR"), ("fm", "FM")):
            self.go(dv, args=["--dv-mode", opt])
            rec = self.out()[0]
            self.assertEqual((rec["MODE"], "SUBMODE" in rec), (mode, False))

    def test_sorted_and_multibyte_safe(self):
        self.go(shl("JQ1UCG/0", call="JA1BBB", time="0200", COMMENT="長野の公園", RST_SENT="599"),
                shl(call="JA1AAA", time="0100"))
        recs = self.out()
        self.assertEqual([r["CALL"] for r in recs], ["JA1AAA", "JA1BBB"])
        self.assertEqual((recs[1]["COMMENT"], recs[1]["RST_SENT"]), ("長野の公園", "599"))

    def test_bad_record_skipped_others_kept(self):
        bad = shl(call="JA1BAD")
        del bad["BAND"]
        r = self.go(bad, shl())
        self.assertEqual([x["CALL"] for x in self.out()], ["JA1AAA"])
        self.assertIn("BAND がありません", r.stderr)

    def test_date_range_and_dedupe(self):
        self.go(shl(), shl(), shl(date="20260105"),
                args=["--dedupe", "--end-date", "20260102"])
        self.assertEqual(len(self.out()), 1)

    def test_unknown_park_and_location_warned(self):
        r = self.go(shl(park="JP-9999"), shl(MY_STATE="09", MY_CNTY="0999"))
        self.assertIn("JP-9999 がPOTA-REF.csvに見つかりません", r.stderr)
        self.assertIn("TQSLの選択肢に無い市郡区: MY_STATE=09 MY_CNTY=0999", r.stderr)

    def test_fix_freq(self):
        fix = load(SCRIPT).fix_freq
        self.assertEqual(fix("7.005.5", "40m")[0], "7.0055")
        self.assertEqual(fix("7.0055", "40m"), ("7.0055", None))
        self.assertIsNone(fix("14.05", "40m")[0])
        self.assertIsNone(fix("abc", "40m")[0])


class Review(Base):
    def test_old_cnty_format_in_input_is_normalized(self):
        self.go(shl(MY_STATE="09", MY_CNTY="09,0908"))
        self.assertEqual(self.out()[0]["MY_CNTY"], "0908")

    def test_precheck_reports_rejected_format(self):
        r = self.go(shl(), args=["--cnty-format", "state"])
        self.assertIn("TQSLの選択肢に無い市郡区", r.stderr)

    def test_broken_config_does_not_stop(self):
        bad = self.write("bad.xml", "<x")
        r = self.go(shl(), args=["--tqsl-config", bad])
        self.assertIn("事前チェックを省略", r.stderr)


@unittest.skipIf(os.name == "nt", "代役のTQSLはPOSIXのシェルスクリプト")
class Tqsl(Base):
    def setUp(self):
        super().setUp()
        self.log = self.tmp / "calls.jsonl"
        self.tqsl = self.write("tqsl", f'#!/bin/sh\nexec "{sys.executable}" '
                                       f'"{FIXTURES / "fake_tqsl.py"}" "$@"\n')
        self.tqsl.chmod(0o755)

    def tq(self, *args, rc=0, tqsl_rc=0, records=None, **env):
        return self.go(*(records or [shl()]), args=["--tqsl", self.tqsl, *args], rc=rc,
                       env={"FAKE_TQSL_LOG": str(self.log), "FAKE_TQSL_RC": str(tqsl_rc), **env})

    def calls(self):
        return [json.loads(x) for x in self.log.read_text().splitlines()]

    def test_dry_run_never_calls_tqsl(self):
        self.tq()
        self.assertFalse(self.log.exists())

    def test_upload_command(self):
        self.tq("--upload", records=[shl("JQ1UCG/0"), shl("JQ1UCG/1")])
        calls = self.calls()
        self.assertEqual([c[c.index("-l") + 1] for c in calls], ["POTA-0AREA", "POTA-1AREA"])
        for c in calls:
            self.assertEqual(c[:5], ["-d", "-x", "-q", "-a", "compliant"])
            self.assertEqual(c[c.index("-f") + 1], "update")
            self.assertIn("-u", c)
            self.assertNotIn("-o", c)

    def test_sign_only_never_uploads(self):
        self.tq("--sign-only", "--action", "all")
        c = self.calls()[0]
        self.assertNotIn("-u", c)
        self.assertEqual(c[c.index("-a") + 1], "all")

    def test_location_override(self):
        self.tq("--upload", "--location", "JQ1UCG/0=HOME")
        self.assertIn("HOME", self.calls()[0])

    def test_exit_codes(self):
        for tqsl_rc, rc in ((0, 0), (9, 0), (8, 3), (2, 2), (11, 2)):
            with self.subTest(tqsl=tqsl_rc):
                r = self.tq("--upload", tqsl_rc=tqsl_rc, rc=rc)
                self.assertEqual("[ok]" in r.stderr, rc == 0)

    def test_missing_tq8_is_failure(self):
        self.tq("--sign-only", rc=2, FAKE_TQSL_NO_TQ8="1")

    def test_stale_tq8_is_not_success(self):
        self.tq("--sign-only")
        old = next((self.tmp / "out").glob("*.tq8"))
        self.tq("--sign-only", rc=2, FAKE_TQSL_NO_TQ8="1")
        self.assertTrue(old.exists())  # 署名済みファイルは失わない

    def test_old_fill_script_is_reported(self):
        for n in ("smarthamlog_lotw_upload.py", "polo-lotw-fill.py"):
            s = (ROOT / n).read_text(encoding="utf-8")
            if n.startswith("polo"):
                s = s.replace('VERSION = "1.5.0"', 'VERSION = "1.3.0"')
            self.write(n, s)
        r = subprocess.run([sys.executable, str(self.tmp / "smarthamlog_lotw_upload.py"),
                            self.write("a.adi", adif(shl())), "-p", FIXTURES / "pota-ref.csv"], capture_output=True, text=True)
        self.assertIn("1.5.0 以降が必要", r.stderr)

    def test_password_not_shown(self):
        for opts in (["--password-env", "PW"], ["--tqsl-extra=-p s3cret"]):
            with self.subTest(opts=opts):
                r = self.tq("--upload", *opts, PW="s3cret")
                self.assertIn("s3cret", self.calls()[-1])
                logs = "".join(p.read_text() for p in (self.tmp / "out").glob("*.log"))
                self.assertNotIn("s3cret", r.stdout + r.stderr + logs)


if __name__ == "__main__":
    unittest.main()
