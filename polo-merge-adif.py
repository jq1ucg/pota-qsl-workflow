#!/usr/bin/env python3
"""
polo-merge-adif.py - 複数のADIFファイル(PoLo出力等)を1つのADIFにマージする

使い方:
    python3 polo-merge-adif.py file1.adi file2.adi ... -o merged.adi
    python3 polo-merge-adif.py *.adi -o merged.adi --dedupe
    python3 polo-merge-adif.py *.adi -o merged.adi -a
    python3 polo-merge-adif.py *.adi -o merged.adi -a -c "三重一斉移動"
    python3 polo-merge-adif.py *.adi -o merged.adi -a -c "三重一斉移動" -qma
    python3 polo-merge-adif.py *.adi -o merged.adi -a -c "三重一斉移動" -qmr

オプション:
    -o, --output   出力ファイル名 (省略時: merged.adi)
    --dedupe       STATION_CALLSIGN+CALL+QSO_DATE+TIME_ON(分まで)+BAND+MODE+SUBMODE が同一なら重複除去
    -a             各ファイルのヘッダ行 "POTA at JP-xxxx 公園名 on YYYY-MM-DD" から
                   "JP-xxxx 公園名" を抽出し、そのファイル内の各レコードに追加する
    -c COMMENT     任意の文字列を各レコードに追加する(-aの後ろに追加)
    -qma           -a/-cの内容をCOMMENTSではなくQSLMSGタグに連結して記入する
    -qmr           -a/-cの内容をCOMMENTSではなくQSLMSGタグに書き換えて記入する(既存値を置換)
    --version      バージョン番号を表示して終了

変更履歴:
    1.3.0  --dedupe がSUBMODEやSTATION_CALLSIGNの異なる別のQSOを消す不具合を修正。
           (1.2.0は統合前の別ブランチの版。その修正もすべて含む)
    1.1.4  --dedupeでTIME_ONを分まで比べる(0101と010100を同じQSOとして扱う)。
    1.1.3  出力ファイルが入力にも含まれ、それが本スクリプトの前回の出力なら
           読み飛ばす(警告だけではQSOが実行のたびに倍増するため)。
    1.1.2  COMMENTS等の長さが文字数で数えられた日本語のADIFで、-a/-cの内容が
           値の途中に入る不具合を修正。出力ファイルが入力にも含まれる場合
           (*.adi -o merged.adi の2回目など)に、QSOが二重になる恐れを警告する。
           入力が1つも見つからない場合は、出力ファイルを空で上書きせずエラー終了
           する。末尾などにあるタグの無い文字列を、QSOとして出力しない。
    1.1.1  改行・行末空白を含む値で長さがずれる不具合と、長さが文字の途中を指す
           値で異常終了する不具合を修正。
"""

import argparse
import re
import sys
from pathlib import Path

VERSION = "1.3.0"

EOR_RE = re.compile(r"<eor>", re.IGNORECASE)
EOH_RE = re.compile(r"<eoh>", re.IGNORECASE)
FIELD_RE = re.compile(r"<(\w+):(\d+)(?::[^>]*)?>", re.IGNORECASE)
POTA_HEADER_RE = re.compile(r"POTA at (.+?) on \d{4}-\d{2}-\d{2}")


def extract_pota_info(text: str):
    """ヘッダ行の 'POTA at JP-xxxx 公園名 on YYYY-MM-DD' から 'JP-xxxx 公園名' を抽出"""
    idx = text.upper().find("<EOH>")
    header = text[:idx] if idx != -1 else text
    m = POTA_HEADER_RE.search(header)
    return m.group(1).strip() if m else ""


def value_end(text: str, start: int, byte_len: int) -> int:
    """startから始まる値(長さはバイト数)の終わりの文字位置を返す"""
    head = text[start:start + byte_len].encode("utf-8")[:byte_len]
    return min(len(text), start + len(head.decode("utf-8", errors="replace")))


def trim_record(chunk: str) -> str:
    """レコード前後の空白を除く。最後の値に含まれる空白・改行は、長さの表記と
    ずれないよう残す。"""
    rec = chunk.lstrip()
    end = len(rec.rstrip())
    for m in FIELD_RE.finditer(rec):
        end = max(end, value_end(rec, m.end(), int(m.group(2))))
    return rec[:end]


def parse_records(text: str):
    """ヘッダ部を除いたQSOレコード文字列のリストを返す"""
    m = EOH_RE.search(text)
    body = text[m.end():] if m else text
    records = []
    for chunk in EOR_RE.split(body):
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


def record_fields(record: str) -> dict:
    """<TAG:len>value 形式のフィールドを {TAG: value} に変換(キー判定用)"""
    fields = {}
    for match in FIELD_RE.finditer(record):
        tag = match.group(1).upper()
        fields[tag] = record[match.end():field_value_end(record, match)]
    return fields


def add_field(record: str, tag_name: str, text: str, replace: bool = False) -> str:
    """レコードの指定タグにtextを追加(またはreplace=Trueなら置換)する"""
    if not text:
        return record

    tag_re = re.compile(rf"<({tag_name}):(\d+)(?::[^>]*)?>", re.IGNORECASE)
    m = tag_re.search(record)
    if m:
        end = field_value_end(record, m)
        old_value = record[m.end():end]
        new_value = text if replace or not old_value else f"{old_value} {text}"
        new_tag = f"<{tag_name}:{len(new_value.encode('utf-8'))}>{new_value}"
        return record[:m.start()] + new_tag + record[end:]
    else:
        sep = "" if record.endswith(" ") else " "
        return record + f"{sep}<{tag_name}:{len(text.encode('utf-8'))}>{text} "


def dedupe_key(record: str):
    f = record_fields(record)
    return (
        f.get("CALL", "").upper(),
        f.get("QSO_DATE", ""),
        f.get("TIME_ON", "")[:4],  # 秒の有無はログソフトにより違う
        f.get("BAND", "").upper(),
        f.get("MODE", "").upper(),
        f.get("SUBMODE", "").upper(),
        f.get("STATION_CALLSIGN", "").upper(),
    )


def main():
    ap = argparse.ArgumentParser(description="複数のADIFファイルを1つにマージする")
    ap.add_argument("files", nargs="+", help="入力ADIFファイル(複数指定可)")
    ap.add_argument("-o", "--output", default="merged.adi", help="出力ファイル名")
    ap.add_argument("--dedupe", action="store_true", help="重複QSOを除去する")
    ap.add_argument("-a", action="store_true",
                     help="ヘッダの'POTA at JP-xxxx 公園名'をCOMMENTSタグに追加する")
    ap.add_argument("-c", "--comment", default="",
                     help="任意のコメントを追加する(-aの後ろに挿入)")
    ap.add_argument("-qma", action="store_true",
                     help="-a/-cの内容をQSLMSGタグに連結して記入する(COMMENTSには記入しない)")
    ap.add_argument("-qmr", action="store_true",
                     help="-a/-cの内容をQSLMSGタグに書き換えて記入する(COMMENTSには記入しない)")
    ap.add_argument("--version", action="version", version=f"polo-merge-adif.py {VERSION}")
    args = ap.parse_args()

    if args.qma and args.qmr:
        ap.error("-qma と -qmr は同時に指定できません")

    target_tag = "QSLMSG" if (args.qma or args.qmr) else "COMMENTS"
    replace_mode = args.qmr

    all_records = []
    seen = set()
    total_before = 0
    skipped_files = []

    for fname in args.files:
        path = Path(fname)
        if not path.exists():
            skipped_files.append(fname)
            continue
        text = path.read_bytes().decode('utf-8', errors='replace')
        if len(args.files) > 1 and path.resolve() == Path(args.output).resolve():
            if text.startswith("ADIF Export merged by polo-merge-adif.py"):
                print(f"警告: {fname} は前回の出力のため読み飛ばします", file=sys.stderr)
                continue
            print(f"警告: 入力の {fname} は出力ファイルでもあるため、結果で上書きします", file=sys.stderr)

        comment_parts = []
        if args.a:
            pota_info = extract_pota_info(text)
            if pota_info:
                comment_parts.append(pota_info)
            else:
                print(f"警告: {fname} のヘッダからPOTA情報を抽出できませんでした", file=sys.stderr)
        if args.comment:
            comment_parts.append(args.comment)
        comment_text = " ".join(comment_parts)

        records = parse_records(text)
        total_before += len(records)
        for rec in records:
            if comment_text:
                rec = add_field(rec, target_tag, comment_text, replace=replace_mode)
            if args.dedupe:
                key = dedupe_key(rec)
                if key in seen:
                    continue
                seen.add(key)
            all_records.append(rec)
        print(f"  読込: {fname} ({len(records)}件)"
              f"{f' [{target_tag}: {comment_text}]' if comment_text else ''}", file=sys.stderr)

    if len(skipped_files) == len(args.files):
        sys.exit(f"エラー: 入力ファイルが見つかりません: {skipped_files}")
    if skipped_files:
        print(f"警告: 見つからないファイルをスキップしました: {skipped_files}", file=sys.stderr)

    header = (
        f"ADIF Export merged by polo-merge-adif.py v{VERSION}\n"
        f"<PROGRAMID:10>merge_adif\n"
        f"<PROGRAMVERSION:{len(VERSION)}>{VERSION}\n"
        "<ADIF_VER:5>3.1.4\n"
        "<EOH>\n\n"
    )

    with open(args.output, "w", encoding="utf-8", newline="") as f:
        f.write(header)
        for rec in all_records:
            f.write(rec + "\n<EOR>\n\n")

    dupes = total_before - len(all_records)
    print(f"\n完了: {args.output} に {len(all_records)}件を出力しました"
          f"{f'(重複 {dupes}件を除去)' if args.dedupe else ''}", file=sys.stderr)


if __name__ == "__main__":
    main()
