# LoTW / TQSL knowledge

Verified by the user on TQSL 2.8.6 (Linux, Orange Pi) unless marked otherwise.
User's live copies: `~/pota-parks/bin/` (scripts), `~/pota-parks/data/POTA-REF.csv`.
They are updated by hand, so check the version printed in a pasted log first.

## Upload
`python3 smarthamlog_lotw_upload.py -p POTA-REF.csv *.adi -o output --upload`
- 2026-11-07..09: 329 QSOs (/0 247, /1 82) uploaded, exit 0.
- `--sign-only` already records QSOs as signed, so a later `--upload` finds none
  (exit 8). So an existing `.tq8` is never overwritten (`-2`, `-3` … is added).
  Upload directly, or add `--action all` (confirmed to work).
- Station Locations: `POTA-nAREA` from the `/n` suffix (0, 1, 2 exist);
  plain `JQ1UCG` has a separate home location.

## Location fields
- `MY_STATE=09`, `MY_CNTY=0908`: plain code, NO `09,` prefix. In TQSL's
  `config.xml` (`/usr/local/share/TrustedQSL/`), `JA_PREFECTURE` is 2 digits
  (JCC numbering: 09 Nagano, 10 Tokyo, 16 Gunma) and `JA_CITY_GUN_KU` lists codes
  per prefecture (`0908`, `09015`, `100120`). The script pre-checks against it.
- `polo-lotw-fill.py` (from 1.3.0) and `rumlogng-merge-adif.py -sc` (from 1.5.1)
  write the plain code too; older output is repaired by re-running `polo-lotw-fill.py`.
- Parks differ in JCC but share one Station Location, so TQSL needs `-f update`
  (script default) to let ADIF values win.

## Errors
| Message / code | Cause → fix |
|---|---|
| `'US County State' ... '09' ... 正しくありません` | prefixed `MY_CNTY` → `--cnty-format plain` (default) |
| `局の所在地は QSO データの詳細と一致していない` | missing `-f update` |
| `以前に署名されたQSOを検出` | already signed → `--action all` |
| exit 8 | nothing signed: duplicates, out of date range, OR invalid QSO data; read `*.tqsl.log` before guessing |
| exit 9 | partly duplicate/out of range (from memory, not observed) |

## D-STAR
`MODE=DIGITALVOICE` + `SUBMODE=DSTAR` signs and uploads fine; user chose to keep
it (`--dv-mode keep`). How LoTW classifies it (PHONE/DATA) is unverified.

## Smart HAMLOG ADIF
Own park is in `MY_SIG_INFO` (no `MY_POTA_REF`, `MY_STATE`, `MY_CNTY`); other
station's park in `SIG_INFO`; `FREQ` may be malformed (`7.005.5` = 7.0055);
times are UTC; records are not sorted.

## POTA-REF.csv
- Area column = JARL area operated from (`/n`), not derived from the park.
- Several rows for cross-border parks. Pick order (`select_ref_entry`): `(JP-XX)`
  in COMMENT, `-c`, `/n`, else the first row with a warning.
  JP-0012: area 0 = JP-NN JCC0908, area 1 = JP-GM JCC1611.
- Geocoded JCC comes from the park's center point and can be wrong for the actual
  site (it was for JP-0012, 0123, 1341): confirm with the user.
- JP-0209 has one row each for Aichi, Gifu and Mie, all in area 2, so `/2` cannot
  pick one: use the COMMENT marker or `-c JP-0209:n`.
- Drop trailing letters of JCG codes (`09015C` → `JCG09015`), per the user.

## Waiting for the user (as of 2026-12-25; delete each line when done)
- If output of the old `extract_fd_6dn.py` (`MY_CNTY` `10,100123`) went to LoTW:
  rebuild it from the original log and check the LoTW entries.
- Re-run JARL lookups made with `check_jarl_membership.py` 1.2.1 or older; this
  is also the first test of the new version on the real site.
- `POTA-REF.csv` JP-0209: the GF and ME rows with `愛知県一宮市,JCC2004` look
  wrong. Ask before deleting them.
- Copy the current scripts to `~/pota-parks/bin/` on the Orange Pi.
