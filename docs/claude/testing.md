# Regression tests

`python3 -m unittest discover -s tests` — standard library only, offline
(proxies point at a dead port), writes only to temp dirs. One test:
`python3 -m unittest discover -s tests -k test_exit_codes`.

- `helpers.py` — `ScriptCase.run_script()` (checks the exit code), `adif()`,
  `qso()`, and a `parse()` kept independent of the scripts' own parsers.
- `test_smarthamlog.py` (with `fixtures/fake_tqsl.py`), `test_adif_tools.py`,
  `test_qsl_cards.py`, `test_repo_rules.py` (versions, script index, guide
  options, `POTA-REF.csv` format).

## Rules
- Bug fix: first write a test that fails, then fix.
- Invented QSOs only. Never commit real logs: they hold other people's data.
- Known, unfixed bugs are `expectedFailure` tests named `test_known_issue_*`.
  Once fixed the run reports "unexpected success": remove the decorator.
  Now: `polo-lotw-fill.py` `MY_CNTY` format; `extract_fd_6dn.py` writes
  `<my_cnty:8>` for a 9-byte value.
- `CHANGELOG_GAP` in `test_repo_rules.py`: `polo-merge-adif.py` lacks its 1.1.0
  entry; add it at the next change and drop the exception.

## Not covered (the user must check)
Real TQSL/LoTW behaviour (the fake only returns exit codes), live JARL / POTA /
GSI pages, Selenium search, glabels printing.

## Session settings
`.claude/settings.json` lists unrelated skills as `name-only`: the description
is not loaded, but the skill still runs when called by name.
