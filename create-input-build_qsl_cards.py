#!/usr/bin/env python3
"""
create-input-build_qsl_cards.py

POTAアプリ(POTA公式ロギングアプリ)からエクスポートしたADIF
(alladif.adif等)を、build_qsl_cards.py がそのまま処理できる形式に
整形する。

対応が必要な理由:
  1. POTAアプリのエクスポートは、アクティベーション(運用)ごとに
     "<ADIF_VER:n>...<PROGRAMID:n>...<PROGRAMVERSION:n>...<EOH>" という
     ヘッダブロックが何度も出現し(ファイル全体で1つではない)、
     しかもその後のレコードが直後に続く(空行が無い場合もある)。
     build_qsl_cards.py の load_records() は最初の<EOH>までしかヘッダ
     として扱わないため、2個目以降のヘッダブロックはレコード本文に
     混入してしまう。本スクリプトはADIF_VER/PROGRAMID/PROGRAMVERSION/
     EOHタグをファイル全体から除去し、単一の正規ヘッダを付与し直す。
  2. POTAアプリのエクスポートは、自局のPOTA運用公園を
     MY_POTA_REF タグではなく MY_SIG(値:POTA)+MY_SIG_INFO(値:JP-XXXX)
     の組で記録する(P2P交信時は相手局の公園がSIG/SIG_INFOに入るが、
     これは自局の公園ではないため無視する)。build_qsl_cards.py は
     MY_POTA_REF タグの値からQSLカードのコメント
     ("MY POTA ACT REF# JP-XXXX")を作るため、MY_SIG=POTAのレコードには
     MY_SIG_INFOの値をそのままMY_POTA_REFタグとして追加する
     (既にMY_POTA_REFタグがあるレコードは変更しない)。
  3. CQRLOGからエクスポートしたADIFが混在している場合、ヘッダ部に
     "ADIF export from CQRLOG ..."、"Copyright (C) 2024 by Petr, OK2CQR
     and Martin, OK1RR"、"Internet: http://www.cqrlog.com" というフリー
     テキストの行や、<CREATED_TIMESTAMP:n>タグが含まれる。これらは
     QSOフィールドではなく、除去しないとレコード本文に混入してしまう
     ため、該当する行(<CREATED_TIMESTAMP:n>タグは値ごと)を除去する。
  4. 同じくCQRLOGエクスポートでは、各QSOレコードに<APP_CQRLOG_PROFILE:n>
     タグ(CQRLOGのオペレータプロファイル情報)が付与されている場合が
     ある。build_qsl_cards.py側では不要な情報のため、値ごと除去する。
  5. 各レコードのタグの並び順を、QSO_DATE→TIME_ON→CALLで始まるように
     並べ替える。元のレコードでQSO_DATEより前にあったタグ(QSO_DATE/
     TIME_ON/CALL自身を除く)は、そのレコードの末尾(<eor>の直前)へ
     移動する。それ以外のタグは元の相対順序を保ったままCALLの後に続く。

各レコードのフィールド値そのもの(MY_POTA_REF追加・タグ並べ替え以外)は
変更しない(パススルー)。

使い方:
    python3 create-input-build_qsl_cards.py alladif.adif -o input_for_build_qsl_cards.adif
    python3 create-input-build_qsl_cards.py alladif.adif | python3 build_qsl_cards.py -
    python3 create-input-build_qsl_cards.py a.adif b.adif -o merged.adif --dedupe

オプション:
    input                  入力ADIFファイル(複数指定可)
    -o, --output PATH      出力先ファイルパス(省略時は標準出力)
    --sig-field NAME        自局アワード種別のタグ名 (default: my_sig)
    --sig-info-field NAME   自局アワード参照番号のタグ名 (default: my_sig_info)
    --sig-value VALUE       POTAを表すsig-fieldの値 (default: POTA。大文字小文字区別なし)
    --pota-field NAME       付与先タグ名 (default: my_pota_ref)
    -f, --force             既にpota-fieldがあるレコードも上書きする(省略時はスキップ)
    --dedupe                CALL+QSO_DATE+TIME_ON(分まで)+BAND+MODE+SUBMODEが同一のレコードを重複除去
    --version               バージョン番号を表示して終了

変更履歴:
    1.3.4  --dedupe がSUBMODEの異なる別のQSOを消す不具合を修正。
    1.3.3  --dedupeでTIME_ONを分まで比べる(0101と010100を同じQSOとして扱う)。
    1.3.2  宣言長が合わないフィールドを補正する(文字数で数えた日本語の値が
           途中で切れる、長すぎる宣言長で次のタグの"<"が値に入る、の2つ)。
           値の中の"<TAG:n>"という文字列を別のフィールドとして重複出力する
           不具合と、タグの無い文字列をレコードとして出力する不具合を修正。
    1.3.1  日本語を含むAPP_CQRLOG_PROFILEを除去すると後ろのタグまで消える
           不具合と、改行・行末空白を含む値で長さがずれる不具合を修正。
    1.3.0  レコード内タグの並べ替えに対応。QSO_DATE→TIME_ON→CALLの順で
           行を開始し、元々QSO_DATEより前にあったタグは行末(<eor>の
           直前)へ移動する。
    1.2.0  <APP_CQRLOG_PROFILE>タグ(値ごと)の除去に対応。
    1.1.0  CQRLOGエクスポートのフリーテキスト行("ADIF export from
           CQRLOG ..."、Copyright表記、"Internet: http://www.cqrlog.com")
           と<CREATED_TIMESTAMP>タグの除去に対応。
    1.0.0  初版。ADIF_VER/PROGRAMID/PROGRAMVERSION/EOHの埋め込みヘッダ
           除去と、MY_SIG=POTAレコードへのMY_POTA_REF付与に対応。
"""

import argparse
import re
import sys
from pathlib import Path

VERSION = "1.3.4"

EOR_RE = re.compile(r"<eor>", re.IGNORECASE)
FIELD_RE = re.compile(r"<(\w+):(\d+)(?::[^>]*)?>", re.IGNORECASE)
# ヘッダタグに限らず、ファイル/レコード中のどこに出現しても除去したい
# (QSOフィールドとして無意味な)タグ。位置を問わず全出現箇所を除去する。
STRIP_TAGS = ("ADIF_VER", "PROGRAMID", "PROGRAMVERSION", "CREATED_TIMESTAMP",
              "APP_CQRLOG_PROFILE")
NOISE_LINE_SUBSTRINGS = (
    "ADIF export from CQRLOG",
    "Copyright (C) 2024 by Petr, OK2CQR and Martin, OK1RR",
    "Internet: http://www.cqrlog.com",
)


def value_end(text: str, start: int, byte_len: int) -> int:
    """startから始まる値(長さはバイト数)の終わりの文字位置を返す"""
    head = text[start:start + byte_len].encode("utf-8")[:byte_len]
    return min(len(text), start + len(head.decode("utf-8", errors="replace")))


def remove_field(text: str, tag: str) -> str:
    """指定タグのフィールドを(値ごと)テキスト全体から除去する(全出現箇所)。"""
    pattern = re.compile(rf"<{re.escape(tag)}:(\d+)(?::[^>]*)?>", re.IGNORECASE)
    out, pos = [], 0
    while True:
        m = pattern.search(text, pos)
        if not m:
            break
        out.append(text[pos:m.start()])
        pos = value_end(text, m.end(), int(m.group(1)))
    return "".join(out) + text[pos:]


def strip_noise_lines(text: str) -> str:
    """CQRLOGエクスポートのヘッダに含まれるフリーテキスト行
    (NOISE_LINE_SUBSTRINGSのいずれかを含む行)を除去する。"""
    lines = text.splitlines(keepends=True)
    return "".join(ln for ln in lines if not any(s in ln for s in NOISE_LINE_SUBSTRINGS))


def strip_embedded_headers(text: str) -> str:
    """ファイル全体からSTRIP_TAGSの各タグ(値ごと)とEOHタグ、CQRLOGの
    フリーテキストヘッダ行を除去し、QSOレコードとして必要なフィールドの
    みを残す(ヘッダブロックが複数埋め込まれていても、レコード本文中に
    混在していても、出現位置に関わらずすべて除去する)。"""
    out = strip_noise_lines(text)
    for tag in STRIP_TAGS:
        out = remove_field(out, tag)
    out = re.sub(r"<eoh>", "", out, flags=re.IGNORECASE)
    return out


def trim_record(chunk: str) -> str:
    """レコード前後の空白を除く。最後の値に含まれる空白・改行は、長さの表記と
    ずれないよう残す。"""
    rec = chunk.lstrip()
    end = len(rec.rstrip())
    for m in FIELD_RE.finditer(rec):
        end = max(end, value_end(rec, m.end(), int(m.group(2))))
    return rec[:end]


def parse_records(text: str):
    """<EOR>区切りのQSOレコード文字列のリストを返す(空要素は除外)"""
    records = []
    for chunk in EOR_RE.split(text):
        if FIELD_RE.search(chunk):  # タグの無い文字列はQSOではない
            records.append(trim_record(chunk))
    return records


def field_value_end(record: str, m) -> int:
    """FIELD_REのマッチmの値が終わる位置を返す。ADIFの長さはバイト数だが、
    次の2つの誤った宣言長は、正しい値の終わりに補正する。
      - 文字数で数えている(日本語の値で、バイト数より短い)
      - 長すぎて、次のタグの"<"まで含んでいる"""
    start = m.end()
    length = int(m.group(2))
    nxt = FIELD_RE.search(record, start)
    actual = record[start:nxt.start() if nxt else len(record)].rstrip()
    if len(actual) == length != len(actual.encode("utf-8")):
        return start + length
    end = value_end(record, start, length)
    if nxt and nxt.start() < end < nxt.end():
        return nxt.start()
    return end


def split_record_fields(record: str):
    """レコードを出現順のタグ単位に分割する。戻り値は
    [(タグ名, 値, "<tag:len>value"形式のフィールド全体のテキスト, 宣言長を補正したか), ...]
    のリスト(出現順、重複タグもすべて保持する)。"""
    fields = []
    pos = 0
    while m := FIELD_RE.search(record, pos):
        pos = field_value_end(record, m)
        value = record[m.end():pos]
        length = len(value.encode("utf-8"))
        fixed = length != int(m.group(2))
        tag_text = m.group(0)
        if fixed:
            tag_text = re.sub(r":\d+", f":{length}", tag_text, count=1)
        fields.append((m.group(1).upper(), value, tag_text + value, fixed))
    return fields


def record_fields(record: str) -> dict:
    """<TAG:len>value 形式のフィールドを {TAG: value} に変換する。"""
    return {tag: value for tag, value, _, _ in split_record_fields(record)}


LEAD_TAGS = ("QSO_DATE", "TIME_ON", "CALL")


def reorder_record_fields(record: str) -> str:
    """レコード内のタグをQSO_DATE→TIME_ON→CALLの順で先頭に並べ替える。
    元々QSO_DATEより前にあったタグ(QSO_DATE/TIME_ON/CALL自身を除く)は
    末尾(呼び出し側で付与する<eor>の直前)へ移動する。それ以外のタグは
    元の相対順序を保つ。"""
    fields = split_record_fields(record)
    if not fields:
        return record

    qso_date_idx = next((i for i, (tag, *_) in enumerate(fields) if tag == "QSO_DATE"), None)

    lead = []
    used = set()
    for lead_tag in LEAD_TAGS:
        for i, (tag, _, text, _) in enumerate(fields):
            if i not in used and tag == lead_tag:
                lead.append(text)
                used.add(i)
                break

    middle = []
    trailing = []
    for i, (tag, _, text, _) in enumerate(fields):
        if i in used:
            continue
        if qso_date_idx is not None and i < qso_date_idx:
            trailing.append(text)
        else:
            middle.append(text)

    return " ".join(lead + middle + trailing)


def dedupe_key(record: str):
    f = record_fields(record)
    return (
        f.get("CALL", "").upper(),
        f.get("QSO_DATE", ""),
        f.get("TIME_ON", "")[:4],  # 秒の有無はログソフトにより違う
        f.get("BAND", "").upper(),
        f.get("MODE", "").upper(),
        f.get("SUBMODE", "").upper(),
    )


def build_field(tag: str, value: str) -> str:
    return f"<{tag.lower()}:{len(value.encode('utf-8'))}>{value}"


def build_header() -> str:
    program_id = "create-input-build_qsl_cards"
    adif_ver = "3.1.4"
    return (
        f"ADIF Export converted by {program_id}.py v{VERSION}\n"
        f"<PROGRAMID:{len(program_id)}>{program_id}\n"
        f"<PROGRAMVERSION:{len(VERSION)}>{VERSION}\n"
        f"<ADIF_VER:{len(adif_ver)}>{adif_ver}\n"
        "<EOH>\n\n"
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('input', nargs='+', help='入力ADIFファイル(複数指定可)')
    ap.add_argument('-o', '--output', metavar="PATH", help='出力先ファイルパス(省略時は標準出力)')
    ap.add_argument('--sig-field', default='my_sig', metavar='NAME',
                     help='自局アワード種別のタグ名 (default: my_sig)')
    ap.add_argument('--sig-info-field', default='my_sig_info', metavar='NAME',
                     help='自局アワード参照番号のタグ名 (default: my_sig_info)')
    ap.add_argument('--sig-value', default='POTA', metavar='VALUE',
                     help='POTAを表すsig-fieldの値 (default: POTA。大文字小文字区別なし)')
    ap.add_argument('--pota-field', default='my_pota_ref', metavar='NAME',
                     help='付与先タグ名 (default: my_pota_ref)')
    ap.add_argument('-f', '--force', action='store_true',
                     help='既にpota-fieldがあるレコードも上書きする(省略時はスキップ)')
    ap.add_argument('--dedupe', action='store_true',
                     help='CALL+QSO_DATE+TIME_ON(分まで)+BAND+MODE+SUBMODEが同一のレコードを重複除去')
    ap.add_argument('--version', action='version',
                     version=f'create-input-build_qsl_cards.py {VERSION}')
    args = ap.parse_args()

    sig_tag = args.sig_field.upper()
    sig_info_tag = args.sig_info_field.upper()
    pota_tag = args.pota_field.upper()
    sig_value = args.sig_value.strip().upper()

    sources = []
    for fname in args.input:
        path = Path(fname)
        if not path.exists():
            print(f"[error] ファイルが見つかりません: {fname}", file=sys.stderr)
            sys.exit(1)
        sources.append((fname, path.read_bytes().decode('utf-8', errors='replace')))

    all_records = []
    seen = set()
    total_before = 0
    added = 0
    already_present = 0
    overwritten = 0
    no_sig = 0
    fixed_lengths = 0

    for fname, text in sources:
        body = strip_embedded_headers(text)
        records = parse_records(body)
        total_before += len(records)

        kept_this_file = 0
        for rec in records:
            fields = record_fields(rec)
            has_pota = pota_tag in fields and fields[pota_tag].strip()

            if has_pota and not args.force:
                already_present += 1
            elif fields.get(sig_tag, "").strip().upper() == sig_value and fields.get(sig_info_tag, "").strip():
                if has_pota:
                    overwritten += 1
                else:
                    added += 1
                rec = remove_field(rec, pota_tag)
                rec = rec + " " + build_field(pota_tag, fields[sig_info_tag].strip())
            elif not has_pota:
                no_sig += 1

            fixed_lengths += sum(fixed for *_, fixed in split_record_fields(rec))
            rec = reorder_record_fields(rec)

            if args.dedupe:
                key = dedupe_key(rec)
                if key in seen:
                    continue
                seen.add(key)

            all_records.append(rec)
            kept_this_file += 1

        print(f"  読込: {fname} ({len(records)}件 / 採用{kept_this_file}件)", file=sys.stderr)

    result = build_header()
    for rec in all_records:
        result += rec + " <eor>\n\n"

    dupes = total_before - len(all_records)
    print(f"完了(v{VERSION}): 総レコード数 {total_before} 件 / 出力 {len(all_records)} 件"
          f"{f' (重複除去 {dupes} 件)' if args.dedupe else ''}", file=sys.stderr)
    print(f"  {args.pota_field}: 追加 {added} 件 / 上書き {overwritten} 件 / "
          f"既存のためスキップ {already_present} 件 / "
          f"{args.sig_field}={args.sig_value}でないため付与せず {no_sig} 件", file=sys.stderr)
    if fixed_lengths:
        print(f"  宣言長が値と合わないフィールドを補正: {fixed_lengths} 個", file=sys.stderr)

    if args.output:
        with open(args.output, "w", encoding="utf-8", newline="") as f:
            f.write(result)
        print(f"[info] 出力ファイルに書き込み完了: {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(result)


if __name__ == "__main__":
    main()
