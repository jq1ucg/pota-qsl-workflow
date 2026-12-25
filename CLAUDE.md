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
- IC-7610 RTTY tool (separate from QSL work): `docs/ic7610/civ-rtty-notes.md`.
- BEFORE touching LoTW/TQSL code, `MY_STATE`/`MY_CNTY`, `POTA-REF.csv` or Smart
  HAMLOG ADIF, or diagnosing a TQSL error: `docs/lotw-tqsl.md`.

Put new details there, not here; this file is loaded in every session.

Skills are listed by name only to save tokens (`skillOverrides` in
`.claude/settings.json`); load one by name when the task matches it.

## Regression tests
`python3 -m unittest discover tests` — offline, standard library only, seconds.
- Run it before every commit that touches a script; do not commit on failure.
- Behavior change or bug fix: add or update a test first and see it fail. A new
  script needs a test, or the suite fails.
- Expected failures are known issues; when one is fixed, drop the decorator.
- It also runs `tests/run.py`, which compares whole outputs with `tests/golden`.
  Intended output change: `python3 tests/run.py --update`, then review
  `git diff tests/golden`. With a real log: `--real FILE --base main`.
- Unit tests: `tests/test_*.py`; the newer ones share `tests/helpers.py`.
- Made-up callsigns and parks only. A change that needs TQSL, Chrome or the
  network is not covered: say so.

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
