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
  reverse geocoding + Geolonia addresses + the JARL list. Existing rows are
  never changed: rebuild with `-n` when a conversion fix affects them.
- **`polo-lotw-fill.py`** — looks up `MY_POTA_REF` in `POTA-REF.csv`, fills
  `MY_STATE`, `MY_CNTY` and a JCC/JCG/AJA tag for LoTW/TQSL. Parks without a
  code in the CSV are left untagged, with a warning.
- **`split_adif_by_station_callsign.py`** — splits that output per
  `STATION_CALLSIGN` (`JL1ICY/1`, `JL1ICY/2`) into
  `YYYYMMDD-STATION_CALLSIGN_lotw.adif` (run date, `/` → `-`).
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
  `output/detail/<CALL>.csv` (row per QSO); warns about CSVs left there by an
  earlier run, since `pivot_qso_for_glabels.py` would print them too. The `polo_` variant reads
  `polo-lotw-fill.py` output. `build_qsl_cards.py` sets `QSO_COMMENT` from
  `MY_POTA_REF` only; `#POTA番号なし` in its log only means the source
  `COMMENT` has no `JP-`, not that the park ref is missing.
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
