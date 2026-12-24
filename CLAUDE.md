# pota-qsl-workflow

Standalone Python 3 CLIs for POTA activations from Japan: PoLo / RUMLogNG /
POTA app ADIF → glabels QSL label CSV and LoTW upload ADIF. No shared modules
or build. Comments and help text are in Japanese.

## Scripts (pipeline order)
1. `rumlogng-merge-adif.py`, `polo-merge-adif.py` — merge and normalize ADIF
2. `build_pota_ref_csv.py` — update `POTA-REF.csv` (park → JCC/JCG/AJA)
3. `polo-lotw-fill.py`, `split_adif_by_station_callsign.py` — ADIF for LoTW
4. `create-input-build_qsl_cards.py` — POTA app / CQRLOG ADIF → input for 5
5. `build_qsl_cards.py`, `polo_build_qsl_cards.py` — ADIF + CSV per station
6. `check_jarl_membership.py`, `fetch_jarl_noqsl.py` — who cannot get QSLs
7. `pivot_qso_for_glabels.py`, `sort_pivot_list.py` — glabels label data
8. `find_non_ja_calls.py`, `extract_fd_6dn.py` (no `--help`) — utilities

## Read only when needed
- Options: run `<script> --help`; do not read the whole script for them.
- Inputs, outputs, special cases: `docs/scripts.md`.

Put new details there, not here; this file is loaded in every session.

- Skills: `.claude/settings.json` lists most by name only; invoke one to load it.

## Regression tests
Run `python3 tests/run.py` after every script change, before committing (offline,
a few seconds). An intended output change: `--update`, then review
`git diff tests/golden`. New behavior or a bug fix needs a case in `CASES`, with
made-up data in `tests/data`. With a real log: `--real FILE --base main`.

## Conventions
- When behavior or options change, bump the script's version and add a
  changelog entry in its docstring; keep `docs/scripts.md` in step.
- Existing scripts keep their own names (`VERSION`/`__version__`,
  `変更履歴:`/`CHANGELOG:`). New ones use `VERSION` from `1.0.0`, `変更履歴:`
  and `オプション:` (pattern: `split_adif_by_station_callsign.py`).
- Never commit QSO logs or generated `output/`.
