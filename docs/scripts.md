# Scripts: inputs, outputs, special cases

- **`rumlogng-merge-adif.py`** — RUMLogNG exports lack `<EOH>` and may start
  mid-record; writes standard ADIF, merges files, can dedupe.
- **`polo-merge-adif.py`** — merges PoLo exports, can dedupe; can stamp the
  park ref/name from each file's header comment into every record's
  `COMMENTS` (plural, as PoLo writes it) or `QSLMSG`.
- **`build_pota_ref_csv.py`** (+ `.orig` backup) — collects
  `STATION_CALLSIGN` (JARL area) and `MY_POTA_REF` (`JP-1181`) pairs and
  updates `POTA-REF.csv` incrementally. New parks come from
  `api.pota.app/program/parks/JP`; municipality and JCC/JCG/AJA from GSI
  reverse geocoding + Geolonia addresses + the JARL list. Cross-border parks:
  only the prefecture of the park's center point gets a code; fill the rest by
  hand (a warning lists them). Reads only
  `MY_POTA_REF`: feed it Smart HAMLOG logs after a dry run of
  `smarthamlog_lotw_upload.py`, not the raw export.
- **`polo-lotw-fill.py`** — looks up `MY_POTA_REF` in `POTA-REF.csv`, fills
  `MY_STATE`, `MY_CNTY` and a JCC/JCG/AJA tag for LoTW/TQSL.
  Several rows for one park: `(JP-XX)` in `COMMENT` wins, then `-c`, then the
  row whose area equals `/n` of `STATION_CALLSIGN`; rows whose prefecture and
  municipality disagree are used only if no other exists. A blank award code
  adds nothing and warns.
- **`split_adif_by_station_callsign.py`** — splits that output per
  `STATION_CALLSIGN` (`JL1ICY/1`, `JL1ICY/2`) into
  `YYYYMMDD-STATION_CALLSIGN_lotw.adif` (run date, `/` → `-`).
- **`smarthamlog_lotw_upload.py`** — Smart HAMLOG ADIF → normalize → split per
  station → sign/upload with TQSL; replaces the two scripts above for those
  logs. Only a dry run unless `--sign-only` or `--upload`. User guide:
  `README-smarthamlog-lotw.md`.
- **`create-input-build_qsl_cards.py`** — cleans POTA app exports (also with
  CQRLOG logs mixed in) for `build_qsl_cards.py`: drops the header blocks
  repeated mid-file, CQRLOG banner lines and `APP_CQRLOG_PROFILE`; adds
  `MY_POTA_REF` from `MY_SIG`=`POTA` + `MY_SIG_INFO` (own park; `SIG_INFO` is
  the other station's on P2P); starts each record with `QSO_DATE`, `TIME_ON`,
  `CALL` and moves tags that preceded `QSO_DATE` to the end. Write with `-o`:
  `build_qsl_cards.py` cannot read stdin.
- **`build_qsl_cards.py`**, **`polo_build_qsl_cards.py`** — one ADIF + CSV per
  contacted station, treating `JQ1UCG/1` and `HL1/JK1MGC` as the base call.
  Writes `output/qsl_cards.csv` (row per station) and
  `output/detail/<CALL>.csv` (row per QSO). The `polo_` variant reads
  `polo-lotw-fill.py` output. `build_qsl_cards.py` sets `QSO_COMMENT` to
  `JQ1UCG/1 MY POTA ACT REF# JP-1306`; `#POTA番号なし` in its log only means
  the source `COMMENT` has no `JP-`, not that the park ref is missing.
  Stations left in `detail/` or a `-c` folder by an earlier run are kept and
  only warned about: delete them, or old QSOs get printed.
- **`check_jarl_membership.py`** — finds non-members on the JARL search site
  (Selenium, parallel headless Chrome); `-f` also does the next script's job.
- **`fetch_jarl_noqsl.py`** — JARL's "no QSL wanted" list, formatted for
  `pivot_qso_for_glabels.py --exclude-file`.
- **`pivot_qso_for_glabels.py`** — row-per-QSO CSVs → wide rows (default 5
  QSOs per label); takes several files/directories and an exclude list.
- **`sort_pivot_list.py`** — sorts the `pivot_qso_for_glabels.py -c` listing
  by label or QSO count.
- **`find_non_ja_calls.py`** — lists generated files whose callsign is not a
  JA prefix.
- **`extract_fd_6dn.py`** — one-off, 2026 Field Day and 6m & Down. Needs one
  record per line; takes only the input file. Writes `filterd-FD.adif` and
  `filterd-6DN.adif` with fixed `STATION_CALLSIGN`/`MY_STATE`/`MY_CNTY`/
  `JCCJCGAJA` tags; periods and tags are constants in the script.

## Label CSV from one ADIF

```
python3 build_qsl_cards.py IN.adif --csv -o WORK/output
python3 pivot_qso_for_glabels.py WORK/output/detail/ -o OUT.csv --exclude-file EXCLUDE.txt
```

- Input for `check_jarl_membership.py`: the `CALL` column of
  `WORK/output/qsl_cards.csv`, one call per line. It is not an exclude list:
  passed to `--exclude-file` it removes every station.
- `EXCLUDE.txt`: one call per line, `#` comments, `REGEX:` patterns. The user's
  list also drops special event stations: `REGEX:^8[J-N][0-9][A-Z0-9]{1,6}$`.
- ADIF tag names vary in case (`my_pota_ref`, `MY_POTA_REF`); search with `-i`.
- Check: QSO count in = `QSO_COUNT` total, and no excluded call in the output.
