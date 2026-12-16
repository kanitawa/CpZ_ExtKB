# CardputerZero における Bluetooth キーボード接続時の既知問題と回避手順

## 1. 概要と影響範囲

M5Stack CardputerZero（Raspberry Pi OS：Debian GNU/Linux 13 `trixie` / Linux `6.18.39+rpt-rpi-v8` `aarch64`）において、Bluetooth Low Energy（BLE）キーボードの初回ペアリング時に OS（Linux カーネルおよび BlueZ）側の処理に起因する認証失敗が発生することを確認している。

- **問題の所在**: 本事象は、CardputerZero 上の Linux カーネル（`net/bluetooth/smp.c`）、BlueZ（`bluetoothd`）、および標準ランチャー `M5CardputerZero-APPLaunch`（以下 `APPLaunch`）の Bluetooth 設定画面を含むシステム層で発生する問題である。
- **影響範囲**:
  - `APPLaunch` の `Settings` → `Bluetooth` 画面、SSH／`CLI` 上の `bluetoothctl`、および Wayland（`labwc`）デスクトップ側を含む **OS 全体** で同様に発生する。
  - パスキー手入力（`KeyboardOnly` による Passkey Entry）を行う **BLE キーボードおよび同方式の BLE HID 入力機器全般**（テンキー、バーコードスキャナ等）に影響し得る。
  - プロトコル仕様上、パスキー手入力を行わない Bluetooth オーディオ機器や一般的な Just Works 方式の BLE マウス等では、原則として同一のエラー（`0x0e`）は発生しないはずである（実機未検証）。

---

## 2. 確認された事象と原因（一次情報）

BLE キーボード（実機確認機種：Logicool `K250`、`046d:b397`）を用いて検証した結果、以下の 3 つの事象を確認した。

1. **`APPLaunch` の `Settings` → `Bluetooth` からのペアリング失敗（パスキー未表示）**:
   - スキャンでデバイスは検出され、無線接続自体は成立するものの、画面上にパスキーが表示されないまま約 3 秒後に `GDBus.Error:org.bluez.Error.AuthenticationCanceled: Authentication Canceled` で失敗する。
   - なお、`M5CardputerZero-APPLaunch` バイナリ自体は `org.bluez.Agent1`（`KeyboardDisplay` / `DisplayPasskey`）の定義を有しており、起動ログにもエージェント登録失敗エラーは出力されていない。実機上でパスキーが表示されずにキャンセルされる直接原因（他エージェントとの競合や UI 側コールバック未到達等）については未特定である。
2. **`bluetoothctl` 直接実行時のカーネルエラー（`unexpected SMP command 0x0e`）**:
   - `bluetoothctl`（`agent DisplayOnly`）でペアリングを実行すると 6 桁のパスキーが表示され、キーボード側も入力待機（`SMP: Pairing Keypress Notification: Passkey entry started`）へ移行する。
   - しかし、キーボード側でパスキーの数字および `Enter` を入力するたびに、CardputerZero のカーネルログ（`dmesg`）へ以下のメッセージが連続出力され、認証が完了しない。
     ```text
     Bluetooth: hci0: unexpected SMP command 0x0e from <KEYBOARD_MAC>
     ```
   - SMP コマンド `0x0e` は BLE Secure Connections（SC）における Passkey Entry 中にキーボードが 1 キー押すごとに送信する通知パケット（`Pairing Keypress Notification`）であり、対象カーネルの `net/bluetooth/smp.c` がこの `0x0e` パケットを想定外のコマンドとして拒否・破棄するため、パスキー手入力による BLE Secure Connections ペアリングが成立しない。
3. **パスキー入力猶予時間の短さ（`Connection Timeout`）**:
   - `bluetoothctl`（`agent DisplayOnly`）でのペアリング試行を `btmon` で記録したところ、パスキー生成（`Passkey Notify`）から **約 6.8 秒後**（別試行でも約 14 秒前後）に `HCI Event: Disconnect Complete`（`Reason: Connection Timeout (0x08)`）で BLE リンクが切断され、`AuthenticationCanceled` となる挙動を確認した。
   - このため、パスキー手入力方式では `0x0e` 拒否に加えて、人間が 6 桁の数字を確認して入力し終えるまでの猶予時間が極めて短いという実用上の制約も存在する。

---

## 3. 回避手順（実機検証済み）

初回ペアリング時のみ **LE Secure Connections を一時的に無効化（`btmgmt sc off`）** し、`bluetoothctl` の **`agent NoInputNoOutput`（Just Works）** を用いてペアリングを行うことで、パスキー手入力そのものを省略し、**`0x0e` パケット拒否と短い入力猶予時間の両方を一挙に回避** できる。

> [!NOTE]
> `btmgmt sc off` は一時設定であり、OS 再起動後は既定の `secure-conn` 有効状態へ自動的に戻る。一度ペアリングおよび `trust` が完了すれば、OS 再起動後（`secure-conn` 復帰後）もそのまま自動再接続・入力できることを実機で確認済みである。

### 手順（SSH または CardputerZero の `CLI` 上で実行）

1. LE Secure Connections を一時無効化する。
   ```bash
   sudo btmgmt power off
   sudo btmgmt sc off
   sudo btmgmt power on
   ```
2. `bluetoothctl` を起動する。
   ```bash
   bluetoothctl
   ```
3. `bluetoothctl` 内でエージェントを `NoInputNoOutput` へ切り替え、BLE スキャンを開始する（このタイミングでキーボードをペアリング待機・LED 点滅状態にする）。
   ```text
   agent off
   agent NoInputNoOutput
   default-agent
   scan le
   ```
4. 目的のキーボードの MAC アドレス（例：`XX:XX:XX:XX:XX:XX`）が表示されたらスキャンを停止し、**`trust` より先に `pair`** を実行する。
   ```text
   scan off
   pair XX:XX:XX:XX:XX:XX
   ```
   （※未ペアリング状態で先に `trust` を設定すると、`bluetoothd` による自動再接続が先に走って `pair` と競合し `Authentication Failure (0x05)` で失敗する場合があるため、必ず `pair` 成功後に `trust` を実行すること）
5. `Pairing successful` が表示されたら、`trust` および `connect` を実行して終了する。
   ```text
   trust XX:XX:XX:XX:XX:XX
   connect XX:XX:XX:XX:XX:XX
   quit
   ```

ペアリングおよび接続が完了すると、Linux カーネル上に `/dev/input/eventX`（`ID_INPUT_KEYBOARD=1`、`ID_BUS=bluetooth`）が生成され、ペアリング情報はシステム全体の BlueZ（`/var/lib/bluetooth/`）へ保存される。これにより、`APPLaunch` 側・Wayland（`labwc`）側の双方から同一のペアリング済み機器として利用可能となる。

### 実機検証済みの挙動（Logicool K250）

- 上記手順によりパスキー入力なしで `Paired: yes` / `Bonded: yes` / `Trusted: yes` / `Connected: yes` となることを確認した。
- `/dev/input/event6`（`Logi K250 Keyboard`、`ID_INPUT_KEYBOARD=1`、`ID_BUS=bluetooth`）としてカーネルへ登録され、省電力による切断・再打鍵時の自動再接続が正常に機能することを確認した。
- CardputerZero の OS 再起動後（`btmgmt` が標準の `secure-conn` 有効状態へ戻った後）も、キーボードのキー押下のみで自動再接続することを確認した。

※キーボード側が Just Works（`NoInputNoOutput`）を許可せず MITM 保護を必須とする機種の場合は、上記手順 3 で `agent DisplayOnly` を使用し、`sc off`（BLE Legacy Pairing）下でのパスキー入力を試す必要がある（当該パターンは実機未検証）。

---

## 4. その他の留意点（参考情報）

- **2.4 GHz Wi-Fi 共存および省電力設定（`CYW4343A2`）**:
  - CardputerZero の無線モジュール `CYW4343A2`（Murata Type-1YN）は 2.4 GHz Wi-Fi と Bluetooth でチップおよびアンテナを共用しており、既定では `brcmfmac` の Wi-Fi 省電力（`power_save on`）が有効となっている。
  - 環境や機器によっては Wi-Fi 共存干渉により Bluetooth の入力遅延・一時的なキー連打や、古い BR/EDR（クラシック Bluetooth）機器での接続タイムアウト（`Page Timeout`）が発生する場合がある。
  - 入力遅延や連打が頻発する場合は、切り分けとして `sudo iw dev wlan0 set power_save off`（一時設定）を試すか、Bluetooth 5.0 / BLE 対応のキーボードを使用することが有効である。
