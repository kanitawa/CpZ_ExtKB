# ADR-0001: 外付けキーボード入力統合およびユーザー向け UI/UX 方針

- **作成日**: 2026-12-15
- **ステータス**: `Proposed`（実機追加調査待ち）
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

## 3. 現時点の決定事項

1. **UI/UX 設計および役割分担の最終決定は保留（`Proposed`）とする。**
   - `System` アプリの Bluetooth 機能の実態が一次情報として未確認であるため、実機調査の結果をもって選択肢 A / B（または折衷案）を決定する。
2. **本格的なブリッジ実装およびアプリ実装の前に、第 4 節の追加調査計画を実施する。**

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

### フェーズ 2：物理キーボードを用いた実機調査（未実施・次フェーズ）

1. **有線 USB キーボードの実測補完**:
   - 物理接続時の `udevadm info` 属性確認、および試作ブリッジ経由での `APPLaunch` / `CLI` 入力（文字・記号・修飾キー・抜去時の挙動）を確認する。
2. **`System` アプリを用いた Bluetooth キーボード接続検証**:
   - 実機の `System` → Bluetooth から Bluetooth キーボードのスキャン・ペアリング・再起動後自動接続がどこまで成立するかを確認する。
3. **Bluetooth キーボードのデバイス属性・再接続挙動確認**:
   - 生成される `/dev/input/eventX` の `udev` プロパティ（`ID_INPUT_KEYBOARD=1` の有無、`SUBSYSTEMS`、デバイス名）およびスリープ復帰・再接続時の挙動を確認する。

### フェーズ 3：調査結果の反映と設計確定

- フェーズ 1・2 で得られた一次情報をもとに本 ADR および技術資料を更新し、以下を確定させる。
  - Bluetooth 管理の担当範囲（選択肢 A / B の決定）
  - 本プロジェクトで提供する UI の形式（`Terminal=true` TUI または GUI）と画面構成
  - 入力統合ブリッジ本体の詳細設計（`EVIOCGRAB` 方針、キーマップ／配列対応、`systemd` 起動順序）
