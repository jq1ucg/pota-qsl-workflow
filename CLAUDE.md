# pota-qsl-workflow

日本のPOTA運用向けCLI群。PoLo / RUMLogNG のADIFから、QSLカード印刷用CSV(glabels)とLoTW用ADIFを作る。
独立した単体Python 3スクリプトのみ(共有モジュール・ビルドなし)。コメントとCLIヘルプは日本語。

## 規約
- 動作・オプションを変えたら、版数を上げ、docstringの変更履歴とオプション説明を更新する。
- 既存スクリプトは今ある名前(`VERSION`/`__version__`、`変更履歴:`/`CHANGELOG:`)を維持。新規は `VERSION = "1.0.0"`、`変更履歴:`、`オプション:`(手本: `split_adif_by_station_callsign.py`)。
- スクリプトを変えたら `python3 tests/regression/run.py` を通す。

## スクリプト(処理順)
1. ADIF結合・正規化: `rumlogng-merge-adif.py`, `polo-merge-adif.py`
2. `POTA-REF.csv` 更新(公園→JCC/JCG/AJA): `build_pota_ref_csv.py`
3. LoTW用: `polo-lotw-fill.py`, `split_adif_by_station_callsign.py`
4. 局別CSV: `build_qsl_cards.py`, `polo_build_qsl_cards.py`
5. JARL非会員・QSL不要局: `check_jarl_membership.py`, `fetch_jarl_noqsl.py`
6. ラベル: `pivot_qso_for_glabels.py`, `sort_pivot_list.py`
7. 補助: `find_non_ja_calls.py`, `extract_fd_6dn.py`

## 必要な時だけ読む(事前に読まない)
- `docs/scripts.md`: 各スクリプトの入出力・特殊処理。オプションは各docstringが正
- `docs/regression-test.md`: 回帰試験のケース追加、期待値の更新、既知の不具合
- `docs/ic7610/civ-rtty-notes.md`: IC-7610 RTTYツール(QSL処理とは別件)の要件・調査結果・残作業

新しい知識は `docs/` に書き、ここには1行の案内だけを足す。
