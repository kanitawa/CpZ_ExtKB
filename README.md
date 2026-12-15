# CpZ_ExtKB — CardputerZero 外付けキーボード入力統合

M5Stack CardputerZero（Raspberry Pi CM0 / Raspberry Pi OS）の標準ランチャー `M5CardputerZero-APPLaunch` および内蔵 `CLI`（`UISTPage`）等において、有線 USB キーボード（および `ID_INPUT_KEYBOARD=1` を持つ外付けキーボード全般）を利用可能にする入力統合ブリッジと管理 TUI アプリである。

## 特徴

- **入力統合ブリッジ (`cpz-extkb-bridge.service`)**:
  - 本体内蔵キーボード（`tca8418c`、無変換スルー）と外部キーボード（`ID_INPUT_KEYBOARD=1`、ホットプラグ自動追従）を仮想キーボード `/dev/input/cpz-merged-kbd` へ統合する。
  - `APPLaunch` が適用する `/usr/share/keymaps/tca8418_keypad_m5stack_keymap.map`（32 記号定義）に合わせて、外部キーボードの記号キーコードを自動リマップする（JP / US 配列切替対応）。
  - 仮想デバイスに `ENV{ID_SEAT}="seat1"` を付与し、外部キーボードに対する `EVIOCGRAB` を制御することで、Wayland（`labwc`）側との二重入力および入力漏れを防ぐ。
- **管理 TUI アプリ (`ExtKB`)**:
  - `APPLaunch` のホーム画面から起動でき、内蔵 LCD の `45 桁 × 10 行` 画面・内蔵キーボードのみで操作完結する。
  - モード切替（`APPLaunch (Excl)` ⇔ `OFF (Pass HDMI)`）、キー配列切替（`JP` / `US`）、接続中デバイス表示＆キー入力テスト、Safe Mode（内蔵キーボード直結への切り戻し）を提供する。

## 導入方法（CardputerZero 実機上）

```bash
bash scripts/install.sh
```

## アンインストール（標準状態への原状回復）

```bash
bash scripts/uninstall.sh
```

## 関連文書

- [CardputerZero_外付けキーボード入力統合_技術資料.md](./CardputerZero_%E5%A4%96%E4%BB%98%E3%81%91%E3%82%AD%E3%83%BC%E3%83%9C%E3%83%BC%E3%83%89%E5%85%A5%E5%8A%9B%E7%B5%B1%E5%90%88_%E6%8A%80%E8%A1%93%E8%B3%87%E6%96%99.md)
- [ADR-0001_外付けキーボード入力統合およびUI-UX方針.md](./ADR-0001_%E5%A4%96%E4%BB%98%E3%81%91%E3%82%AD%E3%83%BC%E3%83%9C%E3%83%BC%E3%83%89%E5%85%A5%E5%8A%9B%E7%B5%B1%E5%90%88%E3%81%8A%E3%82%88%E3%81%B3UI-UX%E6%96%B9%E9%87%9D.md)
