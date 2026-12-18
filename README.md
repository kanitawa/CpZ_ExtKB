# CpZ_ExtKB — CardputerZero 外付けキーボード入力統合

M5Stack CardputerZero（Raspberry Pi Compute Module Zero / Raspberry Pi OS）の標準ランチャー `M5CardputerZero-APPLaunch` および内蔵 `CLI`（`UISTPage`）等において、外付けキーボードを利用可能にする入力統合ブリッジと管理 TUI アプリである。

## 主な機能

- **入力統合ブリッジ（`cpz-extkb-bridge.service`）**:
  - 本体内蔵キーボード（`tca8418c`、無変換スルー）と外部キーボード（`udev` の `ID_INPUT_KEYBOARD=1` を持つ入力機器、ホットプラグ自動追従）を仮想キーボード `/dev/input/cpz-merged-kbd` へ合流する。
  - `APPLaunch` が適用する `/usr/share/keymaps/tca8418_keypad_m5stack_keymap.map` に合わせて、外部キーボードの記号キーコード（32 記号）およびテンキー・`NumLock`（物理 NumLock LED 同期を含む）を自動変換する。
  - **JP（JIS 109）配列／US（ANSI 104）配列** の切り替えおよび **カスタムマッピング（既定マッピングへの最優先上書き・キー抑止）** に対応する（初期設定は JP）。
  - 仮想デバイスに `ENV{ID_SEAT}="seat1"` を付与し、外部キーボードに対する `EVIOCGRAB` を制御することで、Wayland（`labwc`）側との二重入力および入力漏れを防ぐ。
- **管理 TUI アプリ（`ExtKB`）**:
  - `APPLaunch` ホーム画面から起動でき、内蔵 LCD の `45 桁 × 10 行` 画面・内蔵キーボードのみで全操作が完結する。
  - モード切替（`APPLaunch (Excl)` ⇔ `OFF (Pass HDMI)`）、キー配列切替（`JP` / `US`）、カスタムマッピング管理（外付けキーの実押下キャプチャ・プリセット選択・手動キーコード入力・無効化）、接続中デバイス表示＆キー入力テスト（外付け生キーコード表示対応）、Safe Mode（内蔵キーボード直結への安全な切り戻し）を提供する。

## 対応キーボード・動作前提

- **有線 USB キーボード**: 実機にて動作確認済み（文字・修飾キー・JP 記号・テンキー／NumLock・ホットプラグ着脱・OS 再起動後の自動起動）。
- **Bluetooth キーボード**: BLE キーボード（Logicool `K250`）にて実機動作確認済み（自動アタッチ・入力・スリープ復帰・OS 再起動後の自動再接続）。ただし、CardputerZero の Linux カーネル側の既知問題により初回ペアリング時に `Settings` → `Bluetooth` から失敗する場合があるため、初回ペアリング手順は [Bluetooth キーボード接続時の既知問題と回避手順](./doc/Bluetooth%E3%82%AD%E3%83%BC%E3%83%9C%E3%83%BC%E3%83%89%E6%8E%A5%E7%B6%9A%E6%99%82%E3%81%AE%E6%97%A2%E7%9F%A5%E5%95%8F%E9%A1%8C%E3%81%A8%E5%9B%9E%E9%81%BF%E6%89%8B%E9%A0%86.md) を参照すること。
- **`sudo`（`NOPASSWD`）に関する注意**: `ExtKB` 管理アプリからの設定即時反映、終了時の自動復帰処理、および Safe Mode 切替は、実行ユーザーがパスワードなし `sudo`（`NOPASSWD`）および `input` グループ権限を持つことを前提としている（M5Imager 等で構築した標準の初期ユーザー環境では既定で有効）。`NOPASSWD` を無効化している環境では、`ExtKB` アプリからの設定反映・Safe Mode 切替が機能しないため、必要に応じて `sudoers` を設定するか、コマンドラインから `/etc/cpz-extkb/config.json` の編集および `sudo systemctl reload cpz-extkb-bridge.service` を実行すること。

## インストール方法（`.deb` パッケージ）

GitHub Releases 等から取得した `cpz-extkb_<version>_all.deb` を CardputerZero 上でインストールする。

```bash
sudo apt install ./cpz-extkb_0.2.0_all.deb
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
3. **Custom Map**: 外付けキーボード専用のカスタムキーマッピング（既定のテンキー・配列変換より優先）を管理する。
   - 一覧画面からルールの追加・編集（`Enter`）、削除（`d`）、カスタムマッピング全体の有効／無効切替（`t`）を行える。
   - 追加時は外付けキーボードのキーを実際に押して変換元キーコードを自動検出し（`m` で数値直接入力も可）、変換先をプリセット一覧（`KEY_ESC`、`DISABLE`、`KEY_TAB` 等 15 項目）または手動キーコード入力（`1`〜`248`、`0` で無効化）から指定できる。
   - 例：`Esc` キーを持たないタブレット向け Bluetooth キーボードにおいて、左上のホームキー（`KEY_HOMEPAGE` = `172`）を `KEY_ESC`（`1`）へ割り当てる、ロックキー（`KEY_POWER` = `116`）を `DISABLE` にする等。
4. **Devices & Key Test**: 現在認識中のキーボード一覧確認と、文字・記号・カーソルキー等の入力テスト（および直近の外付け生キーコード表示）を行う（`Esc` 2 回連打で戻る）。
5. **Safe Mode (Direct Built-in)**: 仮想キーボード用ドロップインを一時無効化し、内蔵キーボード直結で `APPLaunch` を再起動する（同アプリから再有効化可能）。

## 開発者向け（ソースからのビルド・導入）

CardputerZero 実機（または Debian 系環境）上で `.deb` パッケージをビルドする場合：

```bash
bash scripts/build_deb.sh
# -> dist/cpz-extkb_0.2.0_all.deb が生成される
```

ソースから直接導入・削除する場合は `scripts/install.sh` / `scripts/uninstall.sh` も利用できる。

## 関連文書

- [技術資料](./doc/%E6%8A%80%E8%A1%93%E8%B3%87%E6%96%99.md)
- [Bluetooth キーボード接続時の既知問題と回避手順](./doc/Bluetooth%E3%82%AD%E3%83%BC%E3%83%9C%E3%83%BC%E3%83%89%E6%8E%A5%E7%B6%9A%E6%99%82%E3%81%AE%E6%97%A2%E7%9F%A5%E5%95%8F%E9%A1%8C%E3%81%A8%E5%9B%9E%E9%81%BF%E6%89%8B%E9%A0%86.md)

## ライセンス

[MIT License](./LICENSE)

---

本リポジトリは Gemini 4 Neon + Antigravity 2.40.1 にて開発された。
