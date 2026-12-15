# ADR-0001: 外付けキーボード入力統合およびユーザー向け UI/UX 方針

- **作成日**: 2026-12-15
- **ステータス**: `Accepted`（Bluetooth キーボード実機検証のみ別個体待ち・保留）
- **参照資料**: [CardputerZero_外付けキーボード入力統合_技術資料.md](./CardputerZero_%E5%A4%96%E4%BB%98%E3%81%91%E3%82%AD%E3%83%BC%E3%83%9C%E3%83%BC%E3%83%89%E5%85%A5%E5%8A%9B%E7%B5%B1%E5%90%88_%E6%8A%80%E8%A1%93%E8%B3%87%E6%96%99.md)
- **記述方針**: 一次情報で確認された「事実」と、設計上の「考察・推論」および「未確認事項」を明示的に区別して記載する。

---

## 1. コンテキスト（背景と課題）

### 1.1 技術的前提（一次情報に基づく事実）

参照資料により、CardputerZero における外付けキーボード入力の制約と解決アプローチについて、以下の事実が確認されている。

1. **単一 evdev 制約**:
   - `M5CardputerZero-APPLaunch`（`/usr/share/APPLaunch/bin/M5CardputerZero-APPLaunch`）は、既定で `/dev/input/by-path/platform-3f804000.i2c-event`（実機上は `/dev/input/event3`、`tca8418c`＝本体内蔵キーボード）の 1 本のみを開く設計である。
   - そのため、市販の有線 USB キーボードを接続しても `APPLaunch` ホーム画面、内蔵 `CLI` ターミナル（`UISTPage`）、`Snake` のいずれにおいても無反応である。
2. **入力統合ブリッジ方式の成立性**:
   - 内蔵キーボードおよび外部キーボードの evdev イベントを `/dev/uinput` 経由で 1 本の仮想キーボード（固定パス `/dev/input/cpz-merged-kbd`）へ合流させ、ユーザー `systemd` サービス（`APPLaunch.service`）のドロップインにて `APPLAUNCH_LINUX_KEYBOARD_DEVICE` および `LV_LINUX_KEYBOARD_DEVICE` の両環境変数を `/dev/input/cpz-merged-kbd` に設定することで、`APPLaunch` 上で仮想キー入力および内蔵物理キーボードがともに動作することが実証されている。
3. **表示・操作環境の制約**:
   - 内蔵 LCD（`st7789v_lcd`、`/dev/fb0`）の解像度は `320 × 170` px である。
   - 内蔵 `CLI`（`UISTPage`）上の `stty size` 実測値は縦 `10` 行 × 横 `45` 桁である。

### 1.2 技術資料に不足していた観点（UI/UX および運用設計）

参照資料は入力統合のバックエンド技術（仕組みの成立性）を中心に整理されており、**「技術的に可能であるとして、それを一般ユーザーが実機上でどう使い、どう管理するか」という UI/UX の観点**が未整理であった。

具体的には以下の課題が存在する。

1. **接続・管理・確認のユーザー導線**:
   - 有線 USB キーボードは入力統合ブリッジの常駐によりプラグ＆プレイでの利用が期待できる一方、Bluetooth キーボードはペアリング・接続・切断・再接続といったユーザー操作が不可避である。
   - また、現在認識されているキーボードの一覧確認、キー配列（US / JIS）の選択や入力テスト、万一の不具合時にブリッジを無効化して内蔵キーボード直結へ戻す復旧導線も検討対象となる。
2. **狭小画面・内蔵キーボード前提の UI 制約**:
   - 外付けキーボードを接続する「前」に操作する必要があるため、UI は本体内蔵キーボード（`tca8418c`）のみで操作完結できなければならない。
   - `320 × 170` px（TUI の場合は 45 桁 × 10 行）に収まる情報設計が必要である。
3. **既存 `System` アプリとの役割分担**:
   - `APPLaunch` には標準の `System` アプリがあり、その中に Bluetooth 設定項目が存在する。
   - Bluetooth キーボードのスキャン・ペアリング・再起動時自動接続等の管理を既存の `System` アプリに委ねるべきか、本プロジェクトで作成するアプリ側で実装（または補完）すべきかが未決定である（`System` アプリの Bluetooth 機能の実装・挙動が未確認であるため）。

---

## 2. 検討中の選択肢（Bluetooth 管理および UI/UX の役割分担）

Bluetooth 機器管理の所在と本プロジェクト側 UI の責務について、以下の選択肢を検討している。

### 選択肢 A：Bluetooth 管理は既存の `System` アプリに委ね、本プロジェクトは入力統合ブリッジ＋最小限の状態確認・設定 UI に専念する

- **成立条件**:
  - `System` アプリの Bluetooth 設定が、HID キーボードのスキャン・ペアリング（必要に応じたパスキー表示／入力を含む）および BlueZ 上での `trust`（再起動・スリープ復帰後の自動再接続）まで正常に処理できること。
- **利点**:
  - 既存 UI との機能重複を避けられ、ユーザーの「Bluetooth 設定は `System` で行う」という操作体系と整合する。
  - BlueZ 制御やペアリング UI の実装・保守コストを削減できる。
- **懸念点**:
  - `System` アプリがパスキー入力や `trust` 設定に対応していない場合、実運用に耐えない。

### 選択肢 B：本プロジェクトのアプリで Bluetooth キーボード管理まで行う（または不足分を補完する）

- **採用条件**:
  - `System` アプリで HID キーボードのペアリングや自動再接続が完結しない場合、あるいは接続から入力テスト・配列設定までを単一アプリ内で完結させる UX を優先する場合。
- **利点**:
  - HID キーボードに特化した導線（自動 `trust`、パスキー表示、接続直後の入力テスト）を確実に実装できる。
- **懸念点**:
  - `System` アプリと機能が重複し、UI および BlueZ 制御の実装・テスト負荷が増大する。

---

## 3. 決定事項

1. **役割分担（選択肢 A を暫定採用）**:
   - Bluetooth 機器のスキャン・ペアリング管理は、当面 `APPLaunch` 標準の `System` アプリ（`LvSettingBluetoothPage3`：パスキー／PIN・`Trusted` 管理を実装済み）に委ねる。
   - 本プロジェクトは **「入力統合ブリッジ（`systemd` 常駐サービス）」** および **「外付けキーボード管理・設定アプリ（`APPLaunch` 登録・内蔵キーボード操作完結）」** の開発に専念する。
   - ※後日、別個体の Bluetooth キーボードにて `System` アプリで不足が確認された場合は、本 ADR を改訂して補完機能の追加を検討する。
2. **入力統合ブリッジの設計方針**:
   - **対象デバイス選別**: 内蔵キーボード（`tca8418c`）を明示的に取り込み（リマップせずそのまま転送）、外部キーボードは `ID_INPUT_KEYBOARD=1` を持つ `/dev/input/event*` を自動検出・ホットプラグ追従する（有線 USB・将来の Bluetooth キーボードに共通対応）。
   - **記号キーコードのリマップ（JP / US 配列切替対応）**: `APPLaunch` が `/usr/share/keymaps/tca8418_keypad_m5stack_keymap.map`（32 記号定義）を適用するため、外部キーボードからの記号入力を同キーマップの対応キーコードへ変換する機能を実装し、JP（JIS 109）および US 配列の切り替えに対応する。
   - **Wayland（`labwc`）分離と `EVIOCGRAB`**: 仮想デバイス `/dev/input/cpz-merged-kbd` に `ENV{ID_SEAT}="seat1"` を付与して `labwc`（`seat0`）での二重入力を防止する。あわせて、外部キーボード操作が裏側の `labwc` へ漏れないよう、外部キーボードに対する `EVIOCGRAB`（設定／管理アプリから有効・無効を切替可能）を実装する。
3. **管理・設定アプリの機能範囲**:
   - `APPLaunch` の `.desktop` 仕様（`Terminal=true` の軽量 TUI 等）に基づき、内蔵キーボードのみで操作完結できる管理アプリを提供する。
   - 主な機能：接続中キーボード一覧表示、ブリッジ有効／無効切替、`EVIOCGRAB` 有効／無効切替、キー配列（JP / US）切替、キー入力テスト、安全な標準状態復帰。

---

## 4. 追加調査計画（実装前フェーズ）

### フェーズ 0：前提条件の確認（完了）

1. **SSH 接続情報および権限の確認（完了）**: `kanitawa@10.77.0.202`（秘密鍵：`id_ed25519_cpz`）にて接続を確認。`input` / `video` グループ所属および `sudo NOPASSWD` が有効である。
2. **実機環境の現状確認（完了）**: `APPLaunch.service` のユーザー側ドロップインはなく、標準状態で稼働している（`/proc/<APPLaunch_PID>/fd` は `/dev/input/event3` のみを開いている）。

### フェーズ 1：SSH 経由で完結する調査（完了）

1. **`System` アプリの Bluetooth 実装および `APPLaunch` アプリ登録仕様の確認（完了）**:
   - `M5CardputerZero-APPLaunch` バイナリ内に `LvSettingBluetoothPage3`、`BtDiscoveryStart` / `BtPair` / `BtConnect` / `Trusted` / `AgentPromptRequest`（`Bluetooth Passkey` / `Bluetooth PIN Code` / `Confirm Bluetooth pairing`）が実装されていることを確認した。
   - `/usr/share/APPLaunch/applications/*.desktop` に標準 `[Desktop Entry]` 形式（`Name`, `Exec`, `Terminal=true|false`, `Icon`, `Type=Application`）でアプリが登録されていることを確認した。
2. **Wayland 分離・キーマップおよびサービス起動順序の確認（完了）**:
   - `/etc/udev/rules.d/99-cardputer-zero-keyboard.rules` により内蔵 `tca8418c` に `ENV{ID_SEAT}="seat-cardputer-zero"` が付与されており、Wayland（`seat0`）から分離されていることを確認した。仮想デバイス `/dev/input/cpz-merged-kbd` にも `ENV{ID_SEAT}="seat-cardputer-zero"` を付与する方針が有効である。
   - `/usr/share/keymaps/tca8418_keypad_m5stack_keymap.map`（44 行）の定義、および `/usr/lib/systemd/user/APPLaunch.service`（`After=pipewire-pulse.service`）の定義を確認した。
3. **仮想キーボードによる修飾キー・記号・リピート・二重入力の検証（完了・重大な設計要件が判明）**:
   - テスト用 `/dev/uinput` デバイスおよび試作ブリッジを用い、内蔵 `CLI`（`UISTPage`）上で `/dev/fb0` スクリーンショットによる実測を行った。
   - `Shift` による大文字入力（`A`）および `Ctrl+C`（`^C` による `sleep 5` 中断）は正常に動作した。
   - 一方、`APPLaunch` 起動ログに `[KBD] loaded 32 TCA8418 keymap entries from /usr/share/keymaps/tca8418_keypad_m5stack_keymap.map` が出力されており、仮想キーボードから `a A ; , . / [ ] - =` を送出した結果、画面には **`aA#&*(!@-=`** と出力された。標準キーコード `26, 27, 39, 40, 41, 43, 51, 52, 53`（`[ ] ; ' ` \ , . /`）が記号に化けるため、**入力統合ブリッジには外付けキーボードの記号キーコードを `tca8418_keypad_m5stack_keymap.map` 上の対応キーコードへ変換するリマップ機能が必須**であることが判明した。
   - キーリピート（`EV_KEY` value `2`）については、50ms 間隔で 2 回送出したテストでは `x` が 1 文字のみ出力された（`APPLaunch` 側で独自タイマー判定している可能性がある）。
   - 検証後、実機上のテスト用設定はすべて撤去し、原状回復を完了した。

### フェーズ 2：物理キーボードを用いた実機調査（有線 USB 完了・Bluetooth 保留）

1. **有線 USB キーボードの実測補完（完了）**:
   - 実機へ市販の有線 USB キーボード（`04d9:2011 Holtek Semiconductor, Inc. Keyboard [Diatec Filco Majestouch 1]`・JP 配列）を接続して確認した。
   - `/dev/input/event5`（キーボード本体）のみに `ID_INPUT_KEYBOARD=1` が付与され、`event6`（Consumer Control）・`event7`（System Control）は `ID_INPUT_KEY=1` のみであった。内蔵 `event3`（`tca8418c`）も `ID_INPUT_KEY=1` のみかつ `ID_SEAT=seat1`（`99-ignore-i2c-key.rules` による）であった。
   - `labwc`（Wayland コンポジタ）が `/dev/input/event5` を自動で開くことを確認した。仮想デバイスへ `ID_SEAT=seat1` を付与することで `labwc` 側二重入力を防ぎ、外部キーボードへ `EVIOCGRAB` を行うことで `APPLaunch` 操作中の `labwc` 側への入力漏れを防止できる。
   - JP 配列リマップ＋`EVIOCGRAB` 付きの試作ブリッジ（`/tmp/cpz_trial_bridge.py`）により、ランチャーおよび `System` アプリ内のカーソル・Enter・Esc 操作、英数字・`Shift` 大文字、`CLI` 上での `top`＋`Ctrl+C` 中断、JP 配列の記号入力、文字キーおよび `BackSpace` の長押しリピート、内蔵キーボード併用、ならびに USB 抜去・再接続（ホットプラグ復帰）のすべてが正常動作することを実測確認した。
   - 要観察事項：`Delete` キーの長押しリピートについては挙動に違和感が見られたため、本実装時に必要に応じて挙動を確認する。
2. **`System` アプリおよび `bluetoothctl` による Bluetooth キーボード接続検証（保留）**:
   - 手元の Bluetooth キーボード（MAC: `20:20:01:3F:D8:03`、`Bluetooth Keyboard`、BR/EDR HID、Windows PC では正常ペアリング・入力可能）を用いて検証した。
   - `System` アプリ経由・SSH の `bluetoothctl` 直接実行（`remove`・`power off/on`・`pageto 16000`・`scan bredr` を含む）のいずれにおいても、スキャン検出（`RSSI: -53`）直後の `pair` / `connect` が `org.bluez.Error.ConnectionAttemptFailed`（`btmon` 上は HCI `Create Connection` に対する `Status: Page Timeout (0x04)`）で失敗した。
   - 同キーボードは過去に Raspberry Pi 3（同系統の Broadcom/Cypress Wi-Fi/BT 共用チップ）でも接続が不安定であった経緯があるため、当該個体と `CYW4343A2`（Murata Type-1YN）の相性または 2.4 GHz Wi-Fi 共存干渉の影響とみられる（推論）。
   - Bluetooth キーボード実機の `udev` 属性確認および再接続挙動確認は、別個体が入手できた段階で追加検証を行うこととし、一旦保留とする。
3. **実機環境の原状回復（完了）**:
   - 検証用試作ブリッジおよび一時的な `udev` ルール・`APPLaunch.service` ドロップインを撤去し、実機が標準状態（`/dev/input/event3`）へ復帰したことを確認した。

### フェーズ 3：詳細設計および本実装（次フェーズ）

- 第 3 節の決定事項に基づき、以下の詳細設計・実装へ進む。
  - 入力統合ブリッジ本体（Python 標準ライブラリ構成、JP / US 配列リマップ、ホットプラグ監視、`EVIOCGRAB` 制御、設定ファイル管理）
  - システム `systemd` サービス化・`udev` ルール・OS 再起動時の起動順序保証（`APPLaunch.service` ドロップイン連携）
  - `APPLaunch` 登録用の管理・設定アプリ（`Terminal=true` による 45 桁 × 10 行最適化 TUI）
  - インストーラ／アンインストーラ（安全な原状回復手順を含む）および実機 E2E 検証
