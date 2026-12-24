# pota-qsl-workflow

PoLo / RUMLogNG のADIFから、QSLカード印刷データ（glabels差し込みCSV）とLoTWアップロード用ADIFを作る、POTA運用（日本）向けCLI群。
各スクリプトは独立した Python 3 CLI（argparse）。共有モジュール・ビルド・テスト・requirements なし。コメントとヘルプは日本語。

## Conventions
- 各スクリプトは `VERSION`（初版 `1.0.0`）と、モジュールdocstringの `変更履歴:`・`オプション:` を持つ。動作・オプションを変えたらバージョンを上げ、変更履歴を足す（手本: `rumlogng-merge-adif.py`、`split_adif_by_station_callsign.py`）。
- 各スクリプトの目的・使い方・オプションは**そのdocstringが正**。必要なものだけ読む（CLAUDEには複製しない）。

## パイプライン順（詳細は各docstring）
rumlogng-merge-adif → polo-merge-adif → build_pota_ref_csv（POTA-REF.csv更新） → polo-lotw-fill（LoTW用に補完） → split_adif_by_station_callsign（局ごとに分割）
→ build_qsl_cards / polo_build_qsl_cards（局ごとのADIF+CSV、`output/qsl_cards.csv`・`output/detail/`） → check_jarl_membership / fetch_jarl_noqsl（JARL非会員・QSL不要局） → pivot_qso_for_glabels（N QSO/ラベルに整形） → sort_pivot_list
補助: find_non_ja_calls、extract_fd_6dn（ADIFからFD期間・6DN期間のQSOを抽出しタグ付け）

## Repository
GitHub `jq1ucg/pota-qsl-workflow`（owner: jq1ucg）
