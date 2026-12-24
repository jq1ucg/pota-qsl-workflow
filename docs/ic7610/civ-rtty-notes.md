# IC-7610 RTTY送受信ツール: 要件・調査メモ

## 状態
**受信可否が未判定。実装は未着手**(判定とユーザー承認の後に始める)。

残作業:
1. 取扱説明書 `IC-7610_JPN_IM_12a.pdf`(または英語版 `IC-7610_ENG_AM_6a.pdf`)で、USB(B)、Decode Baud Rate、External Keypad、USB SEND/Keying を確認する。
   クラウド環境では `www.icom.co.jp` / `www.icomjapan.com` が403で拒否された。許可ドメインへの追加か、ユーザーのPDF添付が必要。
2. 本体デコード文字をUSBで受け取れるか判定し、このメモを更新して報告する。
3. 承認後、最初はDTRタイミングとPTT制御だけの検証スクリプトを作る。

## 要件(ユーザー指定)
- 送受信は本体のRTTY機能を使う。制御はHamlib経由のCI-V。画面はPython。
- 受信: 本体がデコードした文字列をUSBでPCに受け取り、表示する。
- 送信: PCで入力した文字列をFSKで送る(AFSK不可)。
- 環境: Orange Pi 5 PRO、Ubuntu 26.04 LTS。不明点はユーザーに質問する。

## 判定(現時点)
- 送信FSK: 成立見込み。アプリがBaudotを生成し、DTR/RTSを直接切り替える。MMTTY/N1MM等に同方式の報告あり。
- 受信: Decode Baud Rate の出力先ポートが確認できれば、pyserialで読む方式で成立し得る。確認できなければ取得手段なし。

## CI-V(確認済み)
出典: `IC-7610_ENG_CI-V_4.pdf`(A7380-7EX-4, 2025-09)、`IC-7610_JPN_Supp_5.pdf`(A7379-2J-5, 202509)のコマンド表 p.3-12。
PDFは著作権のためgitに入れない(`.git/info/exclude` に `docs/ic7610/*.pdf`。clone毎に設定が必要)。

| 項目 | コマンド | 値 |
|---|---|---|
| モード | `06`/`26` | 04=RTTY, 08=RTTY-R(周波数は `05`/`25`) |
| PTT | `1C 00` | 00=RX, 01=TX(USB SENDのDTR/RTSでも可) |
| USB SEND | `1A 05 00 95` | 00=OFF, 01=USB1(A)DTR, 02=USB1(A)RTS, 03=USB1(B)DTR, 04=USB1(B)RTS |
| USB Keying (RTTY) | `1A 05 00 97` | 同上。USB SENDと同じ割当は不可 |
| Mark周波数 | `1A 05 00 41` | 00=1275, 01=1615, 02=2125Hz |
| Shift | `1A 05 00 42` | 00=170, 01=200, 02=425Hz |
| Keying極性 | `1A 05 00 43` | 00=Normal, 01=Reverse |
| Connectors > Decode Baud Rate | `1A 05 01 21` | 00=4800, 01=9600, 02=19200, 03=38400 |
| External Keypad > RTTY | `1A 05 01 00` | 00/01 |
| RTTYデコード設定 | `1A 05 02 33`〜`02 48` | USOS、改行コード、ディドル、TX USOS、送信時自動CR+LF、タイムスタンプ、ログ等 |
| CI-V USBエコーバック | `1A 05 01 16` | |

- USB1でCI-Vを使う条件(注7): 「CI-V USB Port」=Unlink from [REMOTE]、115200bps。
- RTTYのデコード文字を取得するコマンド、送信文字を渡すコマンドは**無い**。`17` はCW専用(注3: CWモードで送信状態かブレークインONの時のみ)、`1A 02` はCWキーヤーメモリー、`28` は音声TXメモリー。
- Decode Baud Rate と External Keypad が、どの物理/仮想COMポートに対応するかは記載なし。

## Hamlib
- `ic7610.c` はRTTY/RTTYRモード対応。`send_morse` はCW専用。RTTY文字の送信・取得APIは見当たらない(`rig.h` 後半は未読)。
- モデル番号は未確認(3078?)。`rigctl -l | grep 7610` で確認する。

## 構成案
- GUI: PySide6 または tkinter。制御: rigctldで周波数/モード/PTT。
- TX: 専用スレッド。45.45bd(1ビット22ms)、スタート1/データ5/ストップ1.5。`perf_counter_ns` の絶対時刻で切り替え、ジッタは実機Linuxで測る(目安±1〜2ms)。
- 安全: 起動時DTR/RTS=False。`Serial()` をport未指定で作り、dtr/rts=Falseにしてからopenする。例外時はmarkに戻してPTT OFF。ウォッチドッグを付ける。
- RX: Decode出力ポートをpyserialで読み、キューでGUIへ渡す。
