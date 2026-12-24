# pota-qsl-workflow

Personal CLI tooling for JA POTA activations: ADIF logs (PoLo / RUMLogNG /
Smart HAMLOG) → QSL label CSVs (glabels) and LoTW uploads. Independent,
single-file Python 3 scripts; no packaging.

## Rules
- Comments, CLI help and user-facing docs are in Japanese.
- Any behavior/option change: bump the script's version constant and update the
  changelog and options in its module docstring. Existing scripts keep their
  own names (`VERSION`/`__version__`, `変更履歴:`/`CHANGELOG:`); new ones use
  argparse, `VERSION` from `1.0.0`, `変更履歴:` and `オプション:`.
- Before committing a script, `POTA-REF.csv` or guide change, run
  `python3 -m unittest discover -s tests` (offline, seconds). Add a test with
  each fix or feature; never weaken one to get green.
- `smarthamlog_lotw_upload.py` imports functions from `polo-lotw-fill.py`
  (same folder); check both when editing the latter.
- User-supplied JCC/JCG values in `POTA-REF.csv` override geocoded ones.
- TQSL/LoTW can't be run here: ask the user to run commands and paste logs.

## Scripts (details: each docstring, or `docs/claude/scripts.md`)
- Merge/normalize: `rumlogng-merge-adif.py`, `polo-merge-adif.py`
- Park table `POTA-REF.csv`: `build_pota_ref_csv.py`
- LoTW: `smarthamlog_lotw_upload.py`, `polo-lotw-fill.py`,
  `split_adif_by_station_callsign.py`, `extract_fd_6dn.py`
- QSL cards: `build_qsl_cards.py`, `polo_build_qsl_cards.py`,
  `pivot_qso_for_glabels.py`, `sort_pivot_list.py`
- Checks: `check_jarl_membership.py`, `fetch_jarl_noqsl.py`,
  `find_non_ja_calls.py`

## Read only when needed (do not preload)
- `docs/claude/scripts.md` — choosing a script or following the pipeline
- `docs/claude/lotw-tqsl.md` — BEFORE touching LoTW/TQSL code, `MY_STATE`/
  `MY_CNTY`, `POTA-REF.csv`, Smart HAMLOG ADIF, or diagnosing TQSL errors
- `docs/claude/testing.md` — writing tests, known issues, what they can't cover
- `README-smarthamlog-lotw.md` — user guide; update it (and its `.html` twin)
  when that script's options change

Keep this file short: put new knowledge in `docs/claude/` and link it here.
