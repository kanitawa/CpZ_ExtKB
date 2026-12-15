# CardputerZero 外付けキーボード入力統合 技術資料

## 1. 文書情報・位置づけ

- **作成日**: 2026-12-15
- **対象機器**: M5Stack CardputerZero（Raspberry Pi Compute Module Zero 搭載 / Raspberry Pi OS：Debian GNU/Linux 13 `trixie` / Linux `6.18.39+rpt-rpi-v8` `aarch64`）
- **本文書の目的**: CardputerZero 標準ランチャー `M5CardputerZero-APPLaunch`（以下、`APPLaunch`）およびその内蔵 `CLI` ターミナル・各種アプリにおいて、有線 USB キーボードおよび Bluetooth キーボードを使用可能にする別プロジェクトを立ち上げるための基礎技術資料である。
- **一次情報の出典**: 先行プロジェクト（`CpZ_ExtCursModule`）において 2026-12-14 に実施した CardputerZero 実機調査・バイナリ確認・`/dev/uinput` 実証テストおよび物理 USB キーボード接続実測の結果に基づく。
- **記述方針**: 実機で確認された「事実（一次情報）」と、そこから導かれる「推論・未確認事項」を明示的に区別して記載する。

---

## 2. なぜ `APPLaunch` や `CLI` 等で有線 USB / Bluetooth キーボードが使えないのか

### 2.1 実機調査および実測で確認された事実（一次情報）

1. **`APPLaunch` の入力実装（バイナリおよびプロセス確認）**:
   - `M5CardputerZero-APPLaunch`（`/usr/share/APPLaunch/bin/M5CardputerZero-APPLaunch`）は、ユーザー `systemd` サービス（`/usr/lib/systemd/user/APPLaunch.service`）として稼働している。
   - バイナリは `libinput`・`libevdev`・`libudev`・`inotify` をリンクしているが、キーボード入力デバイスは環境変数 `APPLAUNCH_LINUX_KEYBOARD_DEVICE` または `LV_LINUX_KEYBOARD_DEVICE` によって **単一パスを指定する設計** となっている。
   - 環境変数が未指定の場合の既定パスは **`/dev/input/by-path/platform-3f804000.i2c-event`** であり、実機上では **`/dev/input/event3`**（デバイス名：`tca8418c`＝本体内蔵キーボード）へのシンボリックリンクとなっている。
   - 実際に `/proc/<APPLaunch_PID>/fd` を確認した結果、`APPLaunch` が開いている `/dev/input/` デバイスは `/dev/input/event3`（`tca8418c`）の **1 本のみ** であった。
2. **仮想キーボード（`/dev/uinput`）による実機検証**:
   - 実機上で `/dev/uinput` を用いてフルキーボード互換デバイス（`KEY_ESC`〜`KEY_DELETE` の 111 キーを宣言）を生成し、`udev` 上で **`ID_INPUT=1` / `ID_INPUT_KEY=1` / `ID_INPUT_KEYBOARD=1`** として `/dev/input/event5` に正規登録されたことを確認した。
   - この状態で `KEY_RIGHT` 等を送出したが、`APPLaunch` は `/dev/input/event5` を開かず、画面は完全に無反応であった。
3. **市販の有線 USB キーボードによる実機検証**:
   - 市販の PC 用有線 USB キーボードを実機へ物理接続して操作したところ、**`APPLaunch` ホーム画面、内蔵 `CLI` ターミナル（`UISTPage`）、および `Snake` のいずれにおいても完全に無反応** であることを実測確認した。

### 2.2 原因の総括および Bluetooth キーボードへの影響

- **原因**: Linux カーネルは複数のキーボードをそれぞれ独立した `/dev/input/eventX` デバイスとして露出するが、`APPLaunch`（およびその入力経路を用いる内蔵 `CLI`・各種アプリ）は、既定の単一 evdev（本体内蔵 `tca8418c`）のみを読み取る実装となっている。そのため、後から追加された別 `/dev/input/eventX` からのキーイベントは一切取り込まれない。
- **Bluetooth キーボードに関する見解（推論・実機未検証）**:
  - Bluetooth HID キーボード（`uhid` / `hid-generic` 等）も Linux カーネル上では有線 USB キーボードと同様に `tca8418c` とは別の `/dev/input/eventX`（`ID_INPUT_KEYBOARD=1`）として生成される。
  - したがって、Bluetooth キーボードも有線 USB キーボードと同一の制約を受け、標準状態では `APPLaunch`・内蔵 `CLI` 等では使用できないと判断される（実機での Bluetooth キーボードペアリング検証自体は未実施である）。
- **補足（汎用デスクトップ／TTY との違い）**:
  - Wayland コンポジタ（`labwc`）上の通常 GUI アプリや Linux 仮想コンソール（TTY）では OS 標準のマルチキーボード処理が機能するため、この単一 evdev 制約は `APPLaunch` 系に特有の挙動である。

---

## 3. どうすれば使えるようにできるのか（実証済み解決方式）

### 3.1 基本アーキテクチャ：入力統合ブリッジ＋環境変数差し替え

複数の物理・仮想キーボード（本体内蔵 `tca8418c`、有線 USB キーボード、Bluetooth キーボード、および将来の `gpio-keys` 等）の evdev イベントを 1 本の仮想キーボード（`/dev/uinput`）へ合流させ、その仮想キーボードを `APPLaunch` に開かせる構成を採用する。

```text
[内蔵キーボード tca8418c (/dev/input/by-path/platform-3f804000.i2c-event)] ─┐
[有線 USB キーボード     (/dev/input/eventX, ID_INPUT_KEYBOARD=1)        ] ─┼─▶ 入力統合ブリッジ ─▶ /dev/uinput
[Bluetooth キーボード    (/dev/input/eventY, ID_INPUT_KEYBOARD=1)        ] ─┤   (systemd 常駐)       │
[その他外付けキー        (gpio-keys 等、任意)                             ] ─┘                        ▼
                                                                             /dev/input/cpz-merged-kbd (udev 固定リンク)
                                                                                                      │
                                                                                                      ▼
                                                                             APPLaunch.service (ドロップイン環境変数指定)
```

### 3.2 実機事前実証で確認された重要事項（一次情報）

2026-12-14 の実機実証（試作 Python ブリッジによる `/dev/uinput` 仮想キーボード生成および `APPLaunch.service` 再起動テスト）により、以下を確認した。

1. **動作実証結果**:
   - ブリッジ経由の仮想キー入力（`KEY_RIGHT` / `KEY_LEFT`）により `APPLaunch` ホーム画面のアイコン選択が正常に移動・復帰することを `/dev/fb0` スクリーンショットにて目視確認した。
   - 同時に、本体内蔵の物理キーボード（`tca8418c`）の操作も従来通り正常に機能することを確認した。
2. **必須となる設定条件（落とし穴の回避）**:
   - **環境変数は 2 つ両方指定すること**: `APPLAUNCH_LINUX_KEYBOARD_DEVICE` のみを設定し `/tmp/` 配下のシンボリックリンクを指した試行では、既定の `/dev/input/event3`（`tca8418c`）へフォールバックした。実デバイスパス（`/dev/input/` 配下）に対して以下の **両方の環境変数** を指定したところ、`APPLaunch` が確実に仮想キーボードを開いた。
     - `Environment=APPLAUNCH_LINUX_KEYBOARD_DEVICE=/dev/input/cpz-merged-kbd`
     - `Environment=LV_LINUX_KEYBOARD_DEVICE=/dev/input/cpz-merged-kbd`
   - **固定パスと権限の付与（`udev` ルール）**: 仮想キーボード（`/dev/uinput`）の `event` 番号は起動順序により変動するため、`udev` ルール（例：`/etc/udev/rules.d/99-cpz-kbd-bridge.rules`）にてデバイス名（例：`cpz-merged-kbd`）をマッチさせ、固定シンボリックリンク `/dev/input/cpz-merged-kbd` と権限 `GROUP="input", MODE="0660"` を付与する。

### 3.3 設計・実装上の必須考慮事項

1. **自己ループ（再帰読み込み）の確実な防止**:
   - 全キーボード（`ID_INPUT_KEYBOARD=1`）を自動収集する場合、ブリッジ自身が作成した仮想デバイス（`cpz-merged-kbd`）を誤って入力ソースとして開くと無限ループが発生する。デバイス名（`EVIOCGNAME`）または `sysfs` 属性により自身の出力デバイスを厳密に除外する。
2. **ホットプラグ（着脱）への自動追従**:
   - 有線 USB キーボードの抜き挿しや Bluetooth キーボードの接続・スリープ復帰・切断に追従するため、`inotify`（または `pyudev` / 定期スキャン）により `/dev/input/event*` の増減を監視し、動的に `select` / `epoll` 監視対象へ追加・削除する。
   - 切断時に `ENODEV` / `OSError` が発生してもブリッジ全体が落ちないよう安全にクローズ処理を行う。
3. **`EVIOCGRAB` の扱い（要設計検証）**:
   - `APPLaunch` は `cpz-merged-kbd` のみを読むため、内蔵 `tca8418c` に対して `EVIOCGRAB` を行わなくても `APPLaunch` 上での二重入力は発生しなかった（実証済み）。
   - 一方で、Wayland（`labwc`）や Linux TTY 側では、元デバイスと仮想デバイス `cpz-merged-kbd` の両方が同時に見えると二重入力になる可能性がある（推論・要実機検証）。デスクトップ併用を考慮する場合は、`EVIOCGRAB` の要否または `udev` の `LIBINPUT_IGNORE_DEVICE` 等の制御を検討する。
4. **安全性・原状回復（アンインストール）設計**:
   - `APPLaunch.service` の本体ユニットファイル（`/usr/lib/systemd/user/APPLaunch.service`）は直接書き換えず、ユーザー `systemd` のドロップイン（`~/.config/systemd/user/APPLaunch.service.d/99-cpz-kbd-bridge.conf`）を使用する。
   - ブリッジに障害が発生しても、ドロップインファイルを削除して `systemctl --user daemon-reload && systemctl --user restart APPLaunch.service` を実行すれば、即座に内蔵キーボード直結の工場出荷状態へ復旧できる。
5. **先行プロジェクト（`CpZ_ExtCursModule`）との責務分離**:
   - 本入力統合ブリッジを独立プロジェクトとして汎用化（内蔵 `tca8418c` ＋ 任意の外部キーボード全般を合流）すれば、`CpZ_ExtCursModule` 側で生成される `gpio-keys` デバイスも自動的に取り込めるため、ブリッジの二重実装・競合を回避できる。

---

## 4. 開発および自律的な動作確認のための環境整備

AI エージェントや開発用 PC から CardputerZero 実機へアクセスし、コード配置・動作テスト・実機 LCD の目視確認までを自律的に回すための環境仕様を以下に整理する。

### 4.1 SSH 接続および権限前提

- **接続先（プレースホルダ）**: `<USER>@<HOST>`（秘密鍵：`<SSH_KEY_PATH>`、Ed25519 鍵認証＋`BatchMode=yes` 推奨）
- **実機ユーザーに必要なグループ権限（実機一次情報より）**:
  - `input`: `/dev/input/event*`（`root:input` `0660`）の読み取り
  - `video`: `/dev/fb0`（`root:video` `0660`）からのスクリーンショット読み取り
  - `sudo`（`NOPASSWD` 推奨）: `/dev/uinput` 操作（`root:root` `0600`）、`systemd` システムサービス・`udev` ルール配置
  - （参考）`i2c`・`gpio`: 拡張ハードウェア連携時に使用
- **必須ツール（CardputerZero 標準導入済みを確認）**:
  - `python3`（標準ライブラリのみで `/dev/uinput`・`evdev`・`select` を実装可能であり、追加 `pip` パッケージ不要）
  - `ffmpeg`（`/dev/fb0` → PNG 変換用）
  - `udevadm`、`systemctl`、`journalctl`
- **Windows PowerShell から SSH 経由で複数行スクリプトを送る際の留意点**:
  - Windows の `ssh` 引数渡しでは引用符・改行（`\r\n`）・パイプが壊れやすいため、UTF-8・LF 変換後に Base64 エンコードして `echo <BASE64> | base64 -d | bash` で実行する手法が最も安定する（2026-12-14 実証済み）。

### 4.2 内蔵 LCD スクリーンショット取得手順（実機実証済み）

内蔵 LCD（`st7789v_lcd`）は `/dev/fb0`（解像度 `320 × 170` px、16 bpp `rgb565le`、stride `640`）として露出しており、現在 LCD に表示されている画面（`APPLaunch` ホーム画面、内蔵 `CLI` ターミナル、各種アプリ画面全般）をそのまま PNG として取得できる。

- **実機側キャプチャコマンド**:
  ```bash
  ffmpeg -y -f rawvideo -pix_fmt rgb565le -s 320x170 -i /dev/fb0 -vframes 1 /tmp/lcd.png
  ```
- **ローカルへの転送と目視確認**:
  - `scp -i <SSH_KEY_PATH> <USER>@<HOST>:/tmp/lcd.png <LOCAL_TMP_DIR>/lcd.png` で取得後、実機側 `/tmp/lcd.png` を削除する。
  - 取得した PNG を画像として読み込むことで、メニュー移動・CLI への文字入力結果・描画崩れを自律的に目視検証できる。
- **補足**: Wayland 用の `grim`（`WAYLAND_DISPLAY=wayland-1`）も実機に存在するが、こちらは 2 MB 超のデスクトップ／外部出力側画像となるため、内蔵 LCD の検証には `/dev/fb0` を用いること。

### 4.3 `APPLaunch` サービス制御・ログ確認・内蔵ターミナル仕様

- **ユーザー `systemd` の SSH 経由操作**:
  - SSH セッションから `systemctl --user` や `journalctl --user` を実行する場合は `XDG_RUNTIME_DIR` の明示が必要である。
  ```bash
  XDG_RUNTIME_DIR=/run/user/$(id -u) systemctl --user daemon-reload
  XDG_RUNTIME_DIR=/run/user/$(id -u) systemctl --user restart APPLaunch.service
  XDG_RUNTIME_DIR=/run/user/$(id -u) journalctl --user -u APPLaunch.service --no-pager -n 30
  ```
- **オープン中入力デバイスの確認**:
  ```bash
  APID=$(pgrep -f M5CardputerZero-APPLaunch | head -n 1)
  sudo ls -l /proc/$APID/fd | grep input
  ```
- **`APPLaunch` 内蔵ターミナル（`CLI`）仕様（一次情報）**:
  - `Terminal=true` のアプリおよび `CLI` は `APPLaunch` 内蔵ターミナル（`UISTPage`、`TERM=st-256color`、`COLORTERM=truecolor`）で動作する。
  - 内蔵 LCD 上での `stty size` 実測値は **縦 10 行 × 横 45 桁** である。

### 4.4 自律的な E2E 動作確認フロー（リモート操作＋目視検証）

実機の物理キーボードに触れずに動作確認を行う場合、以下の手順が成立する（2026-12-14 実証済み）。

1. **テスト用仮想外部キーボードの生成**: 別の `/dev/uinput` デバイス（`ID_INPUT_KEYBOARD=1` を付与した仮の外部キーボード）を実機上で起動し、入力統合ブリッジが自動検出・合流することを確認する。
2. **操作前スクショ撮影**: `/dev/fb0` から `before.png` を取得する。
3. **仮想キーイベント送出**: テスト用仮想外部キーボードから `KEY_RIGHT` / `KEY_ENTER` / 英数字 / 修飾キー等（`EV_KEY` + `EV_SYN`）を送出する。
4. **操作後スクショ撮影・目視検証**: `/dev/fb0` から `after.png` を取得し、期待通りにランチャー移動や `CLI` への文字入力が行われたことを目視確認する。
5. **原状回復**: 元の画面状態へ戻し、テスト用仮想デバイスおよび `/tmp` の一時ファイルを削除する。

---

## 5. 未確認事項・新プロジェクトで最初に検証すべき項目

以下は現時点で一次情報が未確認であり、新プロジェクトの初期フェーズで実機検証を行う必要がある。

1. **Bluetooth キーボード実機接続時のデバイス属性確認**:
   - ペアリング・接続時に生成される `/dev/input/eventX` の `udev` プロパティ（`ID_INPUT_KEYBOARD=1` の有無、`SUBSYSTEMS`、デバイス名）およびスリープ復帰・再接続時の挙動を確認する。
2. **修飾キー同時押し・キーリピート・キーマップの挙動確認**:
   - `Shift` / `Ctrl` / `Alt` 等の修飾キー同時押し（例：`Ctrl+C`、大文字・記号入力）やキー長押しリピート（`EV_KEY` value `2` / `EV_REP`）が、ブリッジ経由で `APPLaunch` 内蔵 `CLI` へ正しく伝わるか検証する。
   - `APPLaunch` が読み込む `/usr/share/keymaps/tca8418_keypad_m5stack_keymap.map`（内蔵 `tca8418c` 用キーマップ）が、標準 USB / Bluetooth キーボードのキーコード（特に `Fn` や記号キー配列）へ意図しない変換を行わないか確認する。
3. **Wayland（`labwc`）および Linux TTY での二重入力有無の確認**:
   - `EVIOCGRAB` なしで運用した場合に、外部ディスプレイ出力（`labwc`）や仮想コンソール（TTY）側で二重入力が発生するか確認し、必要に応じて `EVIOCGRAB` または `udev` 除外ルールを設計する。
4. **OS 再起動時の起動順序（レースコンディション対策）**:
   - ユーザー `systemd` の `APPLaunch.service` 起動より前に、システム `systemd` の入力統合ブリッジが `/dev/input/cpz-merged-kbd` を生成完了していることを保証する起動順序・待機条件を検証する。
