# pota-qsl-workflow

Stand-alone Python 3 command-line scripts (no package, no build system, no tests) for the QSL cards of **Parks On The Air (POTA)** activations from Japan: PoLo and RUMLogNG ADIF exports -> LoTW upload files and glabels mail-merge CSV. Comments and help text are in Japanese.

## Conventions
- Keep each script's version constant (`VERSION` or `__version__`) and changelog section (`変更履歴:` or `CHANGELOG:`) as named. Bump the version and add an entry whenever behaviour or options change.
- New scripts: argparse, `VERSION` from `1.0.0`, `変更履歴:` and an `オプション:` section for each CLI flag; pattern: `rumlogng-merge-adif.py`.

## Scripts (pipeline order; read the entry in `docs/scripts.md` before changing one)
`rumlogng-merge-adif.py`, `polo-merge-adif.py` -> `build_pota_ref_csv.py` (POTA-REF.csv) -> `polo-lotw-fill.py` -> `split_adif_by_station_callsign.py` (LoTW) / `build_qsl_cards.py`, `polo_build_qsl_cards.py` -> `check_jarl_membership.py`, `fetch_jarl_noqsl.py` -> `pivot_qso_for_glabels.py` -> `sort_pivot_list.py`. Utilities: `find_non_ja_calls.py`, `extract_fd_6dn.py` (2026 only, `sys.argv`).
