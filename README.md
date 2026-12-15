# CpZ_ExtKB — CardputerZero 外付けキーボード入力統合

M5Stack CardputerZero（Raspberry Pi Compute Module Zero / Raspberry Pi OS）の標準ランチャー `M5CardputerZero-APPLaunch` および内蔵 `CLI`（`UISTPage`）等において、外付けキーボードを利用可能にする入力統合ブリッジと管理 TUI アプリである。

## 主な機能

- **入力統合ブリッジ（`cpz-extkb-bridge.service`）**:
  - 本体内蔵キーボード（`tca8418c`、無変換スルー）と外部キーボード（`udev` の `ID_INPUT_KEYBOARD=1` を持つ入力機器、ホットプラグ自動追従）を仮想キーボード `/dev/input/cpz-merged-kbd` へ合流する。
  - `APPLaunch` が適用する `/usr/share/keymaps/tca8418_keypad_m5stack_keymap.map` に合わせて、外部キーボードの記号キーコード（32 記号）およびテンキー・`NumLock`（物理 NumLock LED 同期を含む）を自動変換する。
  - **JP（JIS 109）配列／US（ANSI 104）配列** の切り替えに対応する（初期設定は JP）。
  - 仮想デバイスに `ENV{ID_SEAT}="seat1"` を付与し、外部キーボードに対する `EVIOCGRAB` を制御することで、Wayland（`labwc`）側との二重入力および入力漏れを防ぐ。
- **管理 TUI アプリ（`ExtKB`）**:
  - `APPLaunch` ホーム画面から起動でき、内蔵 LCD の `45 桁 × 10 行` 画面・内蔵キーボードのみで全操作が完結する。
  - モード切替（`APPLaunch (Excl)` ⇔ `OFF (Pass HDMI)`）、キー配列切替（`JP` / `US`）、接続中デバイス表示＆キー入力テスト、Safe Mode（内蔵キーボード直結への安全な切り戻し）を提供する。

## 対応キーボード・動作前提

- **有線 USB キーボード**: 実機にて動作確認済み（文字・修飾キー・JP 記号・テンキー／NumLock・ホットプラグ着脱・OS 再起動後の自動起動）。
- **Bluetooth キーボード**: `System` → `Bluetooth` で接続した機器が Linux 上で `ID_INPUT_KEYBOARD=1` として露出されれば、同様に自動認識・入力できる設計となっているが、**Bluetooth キーボード実機での動作は未検証** である。
- **`sudo`（`NOPASSWD`）に関する注意**: `ExtKB` 管理アプリからの設定即時反映、終了時の自動復帰処理、および Safe Mode 切替は、実行ユーザーがパスワードなし `sudo`（`NOPASSWD`）および `input` グループ権限を持つことを前提としている（M5Imager 等で構築した標準の初期ユーザー環境では既定で有効）。`NOPASSWD` を無効化している環境では、`ExtKB` アプリからの設定反映・Safe Mode 切替が機能しないため、必要に応じて `sudoers` を設定するか、コマンドラインから `/etc/cpz-extkb/config.json` の編集および `sudo systemctl reload cpz-extkb-bridge.service` を実行すること。

## インストール方法（`.deb` パッケージ）

GitHub Releases 等から取得した `cpz-extkb_<version>_all.deb` を CardputerZero 上でインストールする。

```bash
sudo apt install ./cpz-extkb_0.1.0_all.deb
```

導入と同時に `cpz-extkb-bridge.service` の有効化・起動、および `APPLaunch.service` の設定反映と再起動が自動で行われる。

### アンインストール（標準状態への復帰）

```bash
sudo apt remove cpz-extkb
```

設定ファイル（`/etc/cpz-extkb/config.json`）も含めて完全に削除する場合は以下を実行する。

```bash
sudo apt purge cpz-extkb
```

アンインストール時に `APPLaunch.service` のドロップインは自動撤去され、本体内蔵キーボード直結の標準状態へ復帰する。

## `ExtKB` アプリの使い方

`APPLaunch` ホーム画面の **`ExtKB`** アイコンから起動する（`Up`/`Down` で選択、`Enter` で実行、`Esc` で終了）。

1. **Ext KB Mode**:
   - `APPLaunch (Excl)`: 外付けキーボード入力を `APPLaunch` / `CLI` へ専有統合する（既定）。
   - `OFF (Pass HDMI)`: 外付けキーボードの統合と `EVIOCGRAB` を一時解除し、HDMI 外部出力側のデスクトップ（`labwc`）へ入力を返す。
2. **Key Layout**: `JP (JIS 109)` と `US (ANSI 104)` を即時切り替える。
3. **Devices & Key Test**: 現在認識中のキーボード一覧確認と、文字・記号・カーソルキー等の入力テストを行う（`Esc` 2 回連打で戻る）。
4. **Safe Mode (Direct Built-in)**: 仮想キーボード用ドロップインを一時無効化し、内蔵キーボード直結で `APPLaunch` を再起動する（同アプリから再有効化可能）。

## 開発者向け（ソースからのビルド・導入）

CardputerZero 実機（または Debian 系環境）上で `.deb` パッケージをビルドする場合：

```bash
bash scripts/build_deb.sh
# -> dist/cpz-extkb_0.1.0_all.deb が生成される
```

ソースから直接導入・削除する場合は `scripts/install.sh` / `scripts/uninstall.sh` も利用できる。

## 関連文書

- [技術資料](./doc/%E6%8A%80%E8%A1%93%E8%B3%87%E6%96%99.md)

## ライセンス

[MIT License](./LICENSE)

---

本リポジトリは Gemini 4 Neon + Antigravity 2.40.1 にて開発された。
