# pota-qsl-workflow

Python 3 CLIs for POTA activations from Japan: PoLo / RUMLogNG / POTA app /
Smart HAMLOG ADIF → glabels QSL label CSV and LoTW uploads. Single-file
scripts, no build. Comments, help text and user docs are in Japanese.

## Scripts (pipeline order)
1. `rumlogng-merge-adif.py`, `polo-merge-adif.py` — merge and normalize ADIF
2. `build_pota_ref_csv.py` — update `POTA-REF.csv` (park → JCC/JCG/AJA)
3. `polo-lotw-fill.py`, `split_adif_by_station_callsign.py` — ADIF for LoTW
4. `smarthamlog_lotw_upload.py` — Smart HAMLOG ADIF → LoTW via TQSL; imports
   functions from `polo-lotw-fill.py`, so check both when editing that one
5. `create-input-build_qsl_cards.py` — POTA app / CQRLOG ADIF → input for 6
6. `build_qsl_cards.py`, `polo_build_qsl_cards.py` — ADIF + CSV per station
7. `check_jarl_membership.py`, `fetch_jarl_noqsl.py` — who cannot get QSLs
8. `pivot_qso_for_glabels.py`, `sort_pivot_list.py` — glabels label data
9. `find_non_ja_calls.py`, `extract_fd_6dn.py` (no `--help`) — utilities

## Read only when needed
- Options: run `<script> --help`; do not read the whole script for them.
- Inputs, outputs, special cases, label CSV steps: `docs/scripts.md`.
- BEFORE touching LoTW/TQSL code, `MY_STATE`/`MY_CNTY`, `POTA-REF.csv` or Smart
  HAMLOG ADIF, or diagnosing a TQSL error: `docs/lotw-tqsl.md`.

Put new details there, not here; this file is loaded in every session.

- Skills: `.claude/settings.json` lists most by name only; invoke one to load it.

## Regression tests
Run `python3 tests/run.py` after every script change, before committing (offline,
a few seconds). An intended output change: `--update`, then review
`git diff tests/golden`. New behavior or a bug fix needs a case in `CASES`, with
made-up data in `tests/data`. With a real log: `--real FILE --base main`.

## Conventions
- When behavior or options change, bump the script's version and add a
  changelog entry in its docstring; keep `docs/scripts.md` in step, and for
  `smarthamlog_lotw_upload.py` also `README-smarthamlog-lotw.md` and `.html`.
- Existing scripts keep their own names (`VERSION`/`__version__`,
  `変更履歴:`/`CHANGELOG:`). New ones use `VERSION` from `1.0.0`, `変更履歴:`
  and `オプション:` (pattern: `split_adif_by_station_callsign.py`).
- JCC/JCG values the user gives for `POTA-REF.csv` override geocoded ones.
- TQSL/LoTW cannot run here: ask the user to run commands and paste logs.
- Never commit QSO logs or generated `output/`.
