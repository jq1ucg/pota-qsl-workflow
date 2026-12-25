#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FD/6DN ADIF QSO抽出・タグ付与スクリプト
ADIF から FD期間と6DN期間のQSOレコードを抽出し、
各々に異なるSTATION_CALLSIGN/MY_STATE/MY_CNTY/JCCJCGAJAタグを付与する
(MY_CNTYに "10," などの県番号を付けるとTQSL 2.8.6に拒否される)
"""

import re
import sys

# 期間設定
FD_START = "202608010000"   # 2026/08/01 00:00
FD_END = "202608020600"     # 2026/08/02 06:00
SIX_START = "202607040000"  # 2026/07/04 00:00
SIX_END = "202607050600"    # 2026/07/05 06:00

def extract_datetime(line):
    """QSOレコードから日時を抽出"""
    # 日付抽出
    date_match = re.search(r'<qso_date:\d+(?::[a-z])?>(\d{8})', line, re.IGNORECASE)
    date = date_match.group(1) if date_match else ""
    
    # 時刻抽出
    time_match = re.search(r'<time_on:\d+(?::[a-z])?>(\d{4})', line, re.IGNORECASE)
    time = time_match.group(1)[:4] if time_match else "0000"
    
    return date + time

def add_tags(line, tags):
    """タグを付与する。同じタグが既にあれば、二重にならないよう取り除いてから付ける"""
    line = line.rstrip()
    if not line.lower().endswith('<eor>'):
        return line + '\n'

    data = line[:-5].encode('utf-8')  # <eor> を削除。ADIFの長さはバイト数で数える
    for name in tags:
        pattern = re.compile(rf'<{name}:(\d+)(?::[^>]*)?>'.encode(), re.IGNORECASE)
        while m := pattern.search(data):
            data = data[:m.start()] + data[m.end() + int(m.group(1)):]
    fields = ' '.join(f'<{name}:{len(value)}>{value}' for name, value in tags.items())
    return data.decode('utf-8', errors='replace') + ' ' + fields + ' <eor>\n'

def add_fd_tags(line):
    """FD側タグを付与"""
    return add_tags(line, {'station_callsign': 'JL1ICY/1', 'my_state': '10',
                           'my_cnty': '100123', 'jccjcgaja': 'JCC100123'})

def add_six_tags(line):
    """6DN側タグを付与"""
    return add_tags(line, {'station_callsign': 'JL1ICY/1', 'my_state': '12',
                           'my_cnty': '1224', 'jccjcgaja': 'JCC1224'})

def main():
    if len(sys.argv) < 2:
        print("使用方法: python3 extract_fd_6dn.py <input.adif>")
        sys.exit(1)
    
    input_file = sys.argv[1]
    
    fd_lines = []
    six_lines = []
    
    # 入力ファイルを読み込み
    try:
        with open(input_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.rstrip('\n\r')
                
                # 日時抽出
                datetime = extract_datetime(line)
                
                # FD/6DN判定
                is_fd = FD_START <= datetime <= FD_END
                is_six = SIX_START <= datetime <= SIX_END
                
                if is_fd:
                    fd_lines.append(line)
                
                if is_six:
                    six_lines.append(line)
    except FileNotFoundError:
        print(f"エラー: ファイルが見つかりません: {input_file}")
        sys.exit(1)
    
    # FD側ファイル出力
    fd_out = "filterd-FD.adif"
    with open(fd_out, "w", encoding="utf-8") as f:
        f.write("Generated ADIF File\n<EOH>\n")
        for line in fd_lines:
            f.write(add_fd_tags(line))
    
    # 6DN側ファイル出力
    six_out = "filterd-6DN.adif"
    with open(six_out, "w", encoding="utf-8") as f:
        f.write("Generated ADIF File\n<EOH>\n")
        for line in six_lines:
            f.write(add_six_tags(line))
    
    # 結果表示
    print(f"✓ {fd_out}: {len(fd_lines)} QSO (10/100123,JCC100123)")
    print(f"✓ {six_out}: {len(six_lines)} QSO (12/1224,JCC1224)")

if __name__ == "__main__":
    main()
