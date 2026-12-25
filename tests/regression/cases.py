"""回帰試験のケース定義。

CASES: ケース名 -> 実行するコマンドの一覧(順に実行)。先頭の語がスクリプト名、"$ " は使わない。
  - 作業フォルダには fixtures/ の中身がそのままコピーされる
  - 標準入力はパイプ "前のコマンド | 後のコマンド" で書ける
KNOWN_ISSUES: ケース名 -> 既知の不具合の説明(ADIF検査に失敗しても不合格にしない)。
  直したら、ここから消して --update する。
"""

CASES = {
    # 1. 結合・正規化
    "rumlog_basic": ["rumlogng-merge-adif.py rumlog.adi -o out.adi"],
    "rumlog_merge_dedupe": ["rumlogng-merge-adif.py rumlog.adi rumlog2.adi -o out.adi --dedupe"],
    "rumlog_tags_skip": ["rumlogng-merge-adif.py rumlog.adi -s JL1ICY/3 -sc 10,AJA100108 -o out.adi"],
    "rumlog_tags_force": ["rumlogng-merge-adif.py rumlog.adi -s JL1ICY/3 -sc 10,AJA100108 -f -o out.adi"],
    "rumlog_errors": ["rumlogng-merge-adif.py none.adi", "rumlogng-merge-adif.py rumlog.adi -sc 10"],
    "polo_merge_basic": ["polo-merge-adif.py polo1.adi polo2.adi none.adi"],
    "polo_merge_comment": ["polo-merge-adif.py polo1.adi polo2.adi polo3.adi -o out.adi --dedupe -a -c 一斉移動"],
    "polo_merge_qslmsg": ["polo-merge-adif.py polo1.adi -o add.adi -a -qma",
                          "polo-merge-adif.py polo1.adi -o replace.adi -a -qmr",
                          "polo-merge-adif.py polo1.adi -qma -qmr"],
    "rumlog_stray_header": ["rumlogng-merge-adif.py stray.adi -o out.adi"],
    "polo_merge_rerun": ["polo-merge-adif.py polo1.adi polo2.adi -o merged.adi",
                         "polo-merge-adif.py merged.adi polo1.adi polo2.adi -o merged.adi",
                         "polo-merge-adif.py none.adi -o empty.adi"],
    "polo_merge_cut_value": ["polo-merge-adif.py cut.adi -c x -o out.adi"],
    # 改行(CRLF)を含む値の長さが、どの工程でも保たれる
    "crlf": ["rumlogng-merge-adif.py crlf.adi -o 1.adi", "polo-merge-adif.py crlf.adi -o 2.adi",
             "create-input-build_qsl_cards.py crlf.adi -o 3.adi", "polo-lotw-fill.py -p POTA-REF.csv crlf.adi -o 4.adi",
             "split_adif_by_station_callsign.py crlf.adi -o 5", "build_qsl_cards.py crlf.adi --adif -o 6",
             "polo_build_qsl_cards.py crlf.adi --adif -o 7", "build_pota_ref_csv.py -i crlf.adi -s JL1ICY -u -q -o 8.csv"],
    # 2. POTA-REF.csv (外部サイトは stub/ が代役)
    "potaref_new": ["build_pota_ref_csv.py -i polo1.adi -i polo2.adi -i lotw_edge.adi -j 1 -o new.csv"],
    "potaref_append": ["build_pota_ref_csv.py -i polo1.adi -i polo2.adi -j 1 -o POTA-REF-old.csv",
                       "build_pota_ref_csv.py -i polo1.adi -i polo2.adi -j 1 -o POTA-REF-old.csv"],
    "potaref_station": ["build_pota_ref_csv.py -i nostation.adi --no-muni --dry-run",
                        "build_pota_ref_csv.py -i nostation.adi -s JL1ICY -u -j 1 -o new.csv"],
    "potaref_full": ["build_pota_ref_csv.py -f -j 1 --parks-json parks_cache.json --muni-cache muni_cache.json"],
    "potaref_names": ["build_pota_ref_csv.py -i names.adi -j 1 -o new.csv"],
    "potaref_unresolved": ["build_pota_ref_csv.py -i unknown_place.adi -j 1 -o new.csv --muni-cache muni_cache.json"],
    # 3. LoTW用
    "lotw_fill": ["polo-merge-adif.py polo1.adi polo2.adi -o merged.adi",
                  "polo-lotw-fill.py -p POTA-REF.csv merged.adi -o first.adi",
                  "polo-lotw-fill.py -p POTA-REF.csv -c JP-0209:2,JP-9999:1,JP-1181:5 merged.adi -o choice.adi",
                  "polo-lotw-fill.py -p POTA-REF.csv -lc"],
    "lotw_fill_edge": ["polo-lotw-fill.py -p POTA-REF.csv lotw_edge.adi -o keep.adi",
                       "polo-lotw-fill.py -p POTA-REF.csv --overwrite lotw_edge.adi -o overwrite.adi",
                       "polo-lotw-fill.py -p POTA-REF.csv -c bad lotw_edge.adi"],
    "lotw_fill_blank_award": ["polo-lotw-fill.py -p POTA-REF-blank.csv lotw_blank_award.adi -o out.adi"],
    "lotw_fill_area": ["polo-lotw-fill.py -p POTA-REF-area.csv area.adi -o out.adi",
                       "polo-lotw-fill.py -p POTA-REF-area.csv -c JP-0012:1,JP-0209:1 area.adi -o choice.adi",
                       "smarthamlog_lotw_upload.py -p POTA-REF-area.csv area.adi -o ham --tqsl-config none"],
    "lotw_fill_old_cnty": ["polo-lotw-fill.py -p POTA-REF-area.csv old_cnty.adi",
                           "polo-lotw-fill.py -p POTA-REF-area.csv old_cnty.adi --overwrite -o fixed.adi",
                           "smarthamlog_lotw_upload.py -p POTA-REF-area.csv old_cnty.adi -o ham --tqsl-config none"],
    "lotw_fill_none": ["polo-lotw-fill.py -p POTA-REF.csv empty.adi -o out.adi"],
    "split_case": ["split_adif_by_station_callsign.py case.adi -o split",
                   "smarthamlog_lotw_upload.py case.adi -o ham --tqsl-config none"],
    "split": ["split_adif_by_station_callsign.py polo2.adi polo1.adi polo3.adi nostation.adi -o split --dedupe",
              "split_adif_by_station_callsign.py fd.adif"],
    # 4. 局別ファイル
    "cards": ["build_qsl_cards.py rumlog.adi"],
    "cards_modes": ["build_qsl_cards.py rumlog.adi --adif -o a", "build_qsl_cards.py rumlog.adi --csv -o c"],
    "polo_cards": ["polo_build_qsl_cards.py polo1.adi"],
    "polo_cards_options": ["polo_build_qsl_cards.py nostation.adi --csv -s JL1ICY -a -o ns",
                           "polo_build_qsl_cards.py polo1.adi --csv -L -a -o ex"],
    "create_input": ["create-input-build_qsl_cards.py potaapp.adi -o out.adi"],
    "cards_dx": ["build_qsl_cards.py dx.adi --csv -o a", "polo_build_qsl_cards.py dx.adi --csv -o b",
                 "pivot_qso_for_glabels.py a/detail -c labels"],
    # 前回の局が残ったフォルダへの再実行
    "leftovers": ["build_qsl_cards.py dx.adi --csv -o a", "pivot_qso_for_glabels.py a/detail -c labels",
                  "build_qsl_cards.py polo1.adi --csv -o a", "polo_build_qsl_cards.py polo1.adi --csv -o a",
                  "pivot_qso_for_glabels.py detail_ext.csv -c labels"],
    # 5. JARL (会員検索のSelenium部分は checks.py で関数だけを試験)
    "noqsl": ["fetch_jarl_noqsl.py", "fetch_jarl_noqsl.py -o list.txt",
              "fetch_jarl_noqsl.py --url https://example.invalid/x"],
    "membership_fetch": ["check_jarl_membership.py -f -o list.txt --merge-into noqsl_old.txt"],
    # 6. ラベル
    "pivot": ["pivot_qso_for_glabels.py detail -o flat.csv", "pivot_qso_for_glabels.py detail -r --exclude-file exclude.txt",
              "pivot_qso_for_glabels.py detail_ext.csv --per-label 2 -o ext.csv",
              "pivot_qso_for_glabels.py detail_ext.csv -cn CALL,JCCJCGAJA --per-label 2",
              "pivot_qso_for_glabels.py detail -cn CALL,JCCJCGAJA"],
    "pivot_errors": ["pivot_qso_for_glabels.py blank.csv", "pivot_qso_for_glabels.py detail --per-label 0",
                     "pivot_qso_for_glabels.py detail_lower.csv --per-label 2",
                     "pivot_qso_for_glabels.py detail_ext.csv --exclude-file exclude_bom.txt"],
    "pivot_per_call_sort": ["pivot_qso_for_glabels.py detail -r -c out | sort_pivot_list.py -",
                            "pivot_qso_for_glabels.py detail -r -c out | sort_pivot_list.py - --by qso --top 1",
                            "sort_pivot_list.py exclude.txt"],
    # 7. 補助
    "non_ja": ["find_non_ja_calls.py --test", "find_non_ja_calls.py names",
               "find_non_ja_calls.py names --ext csv -c", "find_non_ja_calls.py names -ja"],
    "fd_6dn": ["extract_fd_6dn.py fd.adif"],
    "fd_6dn_upper": ["extract_fd_6dn.py fd_upper.adif"],
    # 全工程の通し
    "pipeline_polo": ["polo-merge-adif.py polo1.adi polo2.adi -o 1.adi --dedupe",
                      "build_pota_ref_csv.py -i 1.adi -j 1 -q -o ref.csv",
                      "polo-lotw-fill.py -p ref.csv 1.adi -o 2.adi",
                      "split_adif_by_station_callsign.py 2.adi -o lotw",
                      "polo_build_qsl_cards.py 2.adi -s JL1ICY -a -L -o cards",
                      "pivot_qso_for_glabels.py cards/detail -c labels | sort_pivot_list.py -"],
    "pipeline_rumlog": ["rumlogng-merge-adif.py rumlog.adi rumlog2.adi --dedupe -s JL1ICY/1 | polo-lotw-fill.py -p POTA-REF.csv -o 2.adi",
                        "build_qsl_cards.py 2.adi -o cards", "pivot_qso_for_glabels.py cards/detail -o labels.csv"],
}

KNOWN_ISSUES = {}
