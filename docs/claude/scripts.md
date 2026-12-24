# Script reference (pipeline order)

Options and history live in each script's docstring; this is only the map.

1. `rumlogng-merge-adif.py` — RUMLogNG exports (no `<EOH>`, may start
   mid-record) → standard ADIF; merge, dedupe.
2. `polo-merge-adif.py` — merge PoLo exports; can stamp park ref/name from the
   header comment into `COMMENTS` (plural, as PoLo writes it) or `QSLMSG`; dedupe.
3. `build_pota_ref_csv.py` (`.orig` = backup) — collects `STATION_CALLSIGN` area
   + `MY_POTA_REF` from ADIF and appends new parks to `POTA-REF.csv`, using the
   POTA API, GSI reverse geocoding, Geolonia and JARL JCC/JCG/AJA lists.
   Reads `MY_POTA_REF`, so feed Smart HAMLOG logs only after normalizing them
   with `smarthamlog_lotw_upload.py` (dry-run output).
4. `polo-lotw-fill.py` — fills `MY_STATE`, `MY_CNTY`, JCC tag from
   `POTA-REF.csv`. Known issue: `MY_CNTY` format, see `lotw-tqsl.md`.
5. `split_adif_by_station_callsign.py` — splits (4)'s output per station:
   `YYYYMMDD-CALL-n_lotw.adif`.
6. `build_qsl_cards.py` / `polo_build_qsl_cards.py` (for (4)'s output) — one
   ADIF+CSV per contacted station (portable suffixes and DX prefixes unified):
   `output/qsl_cards.csv` (per station), `output/detail/<CALL>.csv` (per QSO).
7. `check_jarl_membership.py` — JARL member search via Selenium to find
   non-members; `-f` also does (8)'s job.
8. `fetch_jarl_noqsl.py` — JARL "no QSL" list, for (9)'s `--exclude-file`.
9. `pivot_qso_for_glabels.py` — per-QSO CSV → N QSOs per label row (default 5);
   merges inputs, excludes callsigns.
10. `sort_pivot_list.py` — sorts the listing from (9) `-c`.
11. `find_non_ja_calls.py` — finds output files whose callsign is not JA.
12. `smarthamlog_lotw_upload.py` — Smart HAMLOG ADIF → normalize → split per
    station → sign/upload with TQSL. Replaces 4+5 for those logs.
    Dry-run unless `--sign-only` or `--upload`.
13. `extract_fd_6dn.py` — one-off: 2026 Field Day / 6m & Down QSOs from an ADIF
    with one record per line → `filterd-FD.adif`, `filterd-6DN.adif`, adding
    fixed station/location tags. Periods and tags are constants; the input file
    is the only argument (`sys.argv`, no argparse).
