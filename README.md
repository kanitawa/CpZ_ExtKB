# CpZ_ExtKB — CardputerZero 外付けキーボード入力統合

M5Stack CardputerZero（Raspberry Pi Compute Module Zero / Raspberry Pi OS）の標準ランチャー `M5CardputerZero-APPLaunch` および内蔵 `CLI`（`UISTPage`）等において、外付けキーボードを利用可能にする入力統合ブリッジと管理 TUI アプリである。

## 主な機能

- **入力統合ブリッジ（`cpz-extkb-bridge.service`）**:
  - 非 root ユーザー（`User=1000`、`Group=1000`、`SupplementaryGroups=input`）として稼働し、本体内蔵キーボード（`tca8418c`、無変換スルー）と外部キーボード（`udev` の `ID_INPUT_KEYBOARD=1` を持つ入力機器、ホットプラグ自動追従）を仮想キーボード `/dev/input/cpz-merged-kbd` へ合流する。
  - `APPLaunch` が適用する `/usr/share/keymaps/tca8418_keypad_m5stack_keymap.map` に合わせて、外部キーボードの記号キーコード（32 記号）およびテンキー・`NumLock`（物理 NumLock LED 同期を含む）を自動変換する。
  - **JP（JIS 109）配列／US（ANSI 104）配列** の切り替えおよび **カスタムマッピング（既定マッピングへの最優先上書き・キー抑止）** に対応する（初期設定は JP）。
  - 仮想デバイスに `ENV{ID_SEAT}="seat1"` を付与し、外部キーボードに対する `EVIOCGRAB` を制御することで、Wayland（`labwc`）側との二重入力および入力漏れを防ぐ。
- **管理 TUI アプリ（`ExtKB`）**:
  - `APPLaunch` ホーム画面から起動でき、内蔵 LCD の `45 桁 × 10 行` 画面・内蔵キーボードのみで全操作が完結する。
  - モード切替（`APPLaunch (Excl)` ⇔ `OFF (Pass HDMI)`）、キー配列切替（`JP` / `US`）、カスタムマッピング管理（外付けキーの実押下キャプチャ・プリセット選択・手動キーコード入力・無効化）、接続中デバイス表示＆キー入力テスト（外付け生キーコード表示対応）、Safe Mode（内蔵キーボード直結への安全な切り戻し）を提供する。

## 対応キーボード・動作前提

- **有線 USB キーボード**: 実機にて動作確認済み（文字・修飾キー・JP 記号・テンキー／NumLock・ホットプラグ着脱・OS 再起動後の自動起動）。
- **Bluetooth キーボード**: BLE キーボード（Logicool `K250`）にて実機動作確認済み（自動アタッチ・入力・スリープ復帰・OS 再起動後の自動再接続）。ただし、CardputerZero の Linux カーネル側の既知問題により初回ペアリング時に `Settings` → `Bluetooth` から失敗する場合があるため、初回ペアリング手順は [Bluetooth キーボード接続時の既知問題と回避手順](./doc/Bluetooth%E3%82%AD%E3%83%BC%E3%83%9C%E3%83%BC%E3%83%89%E6%8E%A5%E7%B6%9A%E6%99%82%E3%81%AE%E6%97%A2%E7%9F%A5%E5%95%8F%E9%A1%8C%E3%81%A8%E5%9B%9E%E9%81%BF%E6%89%8B%E9%A0%86.md) を参照すること。
- **権限と動作前提**: `cpz-extkb-bridge.service` は非 root（UID 1000、`input` グループ所属）で動作し、`ExtKB` 管理アプリからの設定反映・終了時復帰・ユーザー単位ドロップイン（`~/.config/systemd/user/APPLaunch.service.d/99-cpz-extkb.conf`）の有効化および Safe Mode 切替は、標準の初期ユーザー環境（UID 1000、`input` グループ所属）では `sudo` 不要で完結する。UID 1000 以外の別ユーザーから操作する場合のみ、`sudo`（`NOPASSWD`）へのフォールバックを使用する。

## インストール方法（`.deb` パッケージ）

CardputerZero 公式 AppStore または GitHub Releases 等から取得した `cpz-extkb_<version>_all.deb` を CardputerZero 上でインストールする。

```bash
sudo apt install ./cpz-extkb_0.3.0_all.deb
```

導入直後は `APPLaunch.service` の設定を変更せず、既定値は `OFF (Pass HDMI)` である。初回利用時に `APPLaunch` ホーム画面から **`ExtKB`** を起動し、`Ext KB Mode` を **`APPLaunch (Excl)`** へ切り替えることでユーザー単位ドロップインが配置され、外付けキーボード統合が有効化される。

> **旧版（`0.2.0` 以前）からの移行時の注意**：旧版は `/etc/systemd/user/APPLaunch.service.d/99-cpz-extkb.conf` を配置していたため、`0.3.0` 以降へ移行する際は事前に `sudo apt remove cpz-extkb` で旧版ドロップインを撤去してから新パッケージを導入すること。

### アンインストール（標準状態への復帰）

```bash
sudo apt remove cpz-extkb
```

設定ファイル（`/etc/cpz-extkb/config.json`）も含めて完全に削除する場合は以下を実行する。

```bash
sudo apt purge cpz-extkb
```

アンインストール時は `dpkg` が `/usr/share/cpz-extkb/applaunch.env` を削除したうえで `APPLaunch.service` が再起動されるため、ユーザー単位ドロップインが残っていても `EnvironmentFile=-` が自動スキップされ、本体内蔵キーボード直結の標準状態へ安全に復帰する。

## `ExtKB` アプリの使い方

`APPLaunch` ホーム画面の **`ExtKB`** アイコンから起動する（`F`/`X` または `Up`/`Down` で選択、確認画面は `F`/`X`/`Z`/`C` でも切替可、`Enter` で実行、`Esc` で終了）。

1. **Ext KB Mode**:
   - `OFF (Pass HDMI)`: 外付けキーボードの統合と `EVIOCGRAB` を解除し、HDMI 外部出力側のデスクトップ（`labwc`）へ入力を返す（インストール直後の既定）。
   - `APPLaunch (Excl)`: 外付けキーボード入力を `APPLaunch` / `CLI` へ専有統合する。初回切替時は確認プロンプトのうえでユーザー単位ドロップイン（`~/.config/systemd/user/APPLaunch.service.d/99-cpz-extkb.conf`）を作成し、`APPLaunch` を再起動して有効化する。2 回目以降の切替はランチャー再起動なしで即時反映される。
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
# -> dist/cpz-extkb_0.3.0_all.deb が生成される
```

ソースから直接導入・削除する場合は `scripts/install.sh` / `scripts/uninstall.sh` も利用できる。

## 関連文書

- [技術資料](./doc/%E6%8A%80%E8%A1%93%E8%B3%87%E6%96%99.md)
- [Bluetooth キーボード接続時の既知問題と回避手順](./doc/Bluetooth%E3%82%AD%E3%83%BC%E3%83%9C%E3%83%BC%E3%83%89%E6%8E%A5%E7%B6%9A%E6%99%82%E3%81%AE%E6%97%A2%E7%9F%A5%E5%95%8F%E9%A1%8C%E3%81%A8%E5%9B%9E%E9%81%BF%E6%89%8B%E9%A0%86.md)

## ライセンス

[MIT License](./LICENSE)

---

本リポジトリは Gemini 4 Neon + Antigravity 2.40.1 にて開発された。
