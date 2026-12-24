# pota-qsl-workflow

## Overview
Command-line tooling for the QSL-card workflow of **Parks On The Air (POTA)**
activations from Japan, bridging **PoLo** (POTA Logger) and **RUMLogNG**
ADIF exports through to print-ready QSL card data (glabels mail-merge CSV)
and LoTW upload files. All scripts are standalone Python 3 CLI programs
(argparse-based, except `extract_fd_6dn.py`, which reads `sys.argv`); there is no shared package/module structure or build
system. Comments and CLI help text are in Japanese.

## Status
Early-stage personal tooling — the repository holds a set of independent
scripts, no tests, no packaging (no `requirements.txt`/`pyproject.toml` yet).
Update this file as structure, dependencies, and conventions solidify.

## Conventions
- Most scripts keep their own version constant (`VERSION` or `__version__`)
  and a changelog section (`変更履歴:` or `CHANGELOG:`) in the module
  docstring. In an existing script keep the names it already uses. New
  scripts use `VERSION`, starting at `1.0.0`, `変更履歴:` and an
  `オプション:` section documenting each CLI flag. Bump the version and add a changelog entry whenever a script's
  behavior or options change — see `rumlogng-merge-adif.py` or
  `split_adif_by_station_callsign.py` for the pattern to follow.

## Scripts (pipeline order)
Read `docs/scripts.md` only when you need a script's inputs, outputs or
special cases; for its options read the script's docstring. Keep both in step
with the code.

1. `rumlogng-merge-adif.py`, `polo-merge-adif.py` — merge and normalize ADIF
2. `build_pota_ref_csv.py` — update `POTA-REF.csv` (park → JCC/JCG/AJA)
3. `polo-lotw-fill.py`, `split_adif_by_station_callsign.py` — ADIF for LoTW
4. `build_qsl_cards.py`, `polo_build_qsl_cards.py` — CSV per station
5. `check_jarl_membership.py`, `fetch_jarl_noqsl.py` — who cannot get QSLs
6. `pivot_qso_for_glabels.py`, `sort_pivot_list.py` — glabels label data
7. `find_non_ja_calls.py`, `extract_fd_6dn.py` — utility, one-off

## Repository
- GitHub: https://github.com/jq1ucg/pota-qsl-workflow
- Owner: jq1ucg
