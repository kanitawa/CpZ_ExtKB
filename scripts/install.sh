#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "[cpz-extkb] Installing Python package and wait script..."
sudo install -d -m 0755 /usr/lib/cpz-extkb/cpz_extkb
sudo install -m 0644 "$REPO_ROOT"/src/cpz_extkb/*.py /usr/lib/cpz-extkb/cpz_extkb/
sudo install -m 0755 "$REPO_ROOT/system/cpz-extkb-wait-device.sh" /usr/lib/cpz-extkb/cpz-extkb-wait-device.sh

echo "[cpz-extkb] Installing launcher wrapper and drop-in templates..."
sudo tee /usr/bin/cpz-extkb-tui >/dev/null <<'EOF'
#!/bin/sh
exec env PYTHONPATH=/usr/lib/cpz-extkb /usr/bin/python3 -m cpz_extkb.tui "$@"
EOF
sudo chmod 0755 /usr/bin/cpz-extkb-tui

sudo install -d -m 0755 /usr/share/cpz-extkb
sudo install -m 0644 "$REPO_ROOT/system/APPLaunch.service.d/99-cpz-extkb.conf" /usr/share/cpz-extkb/99-cpz-extkb.conf
sudo install -m 0644 "$REPO_ROOT/system/applaunch.env" /usr/share/cpz-extkb/applaunch.env

echo "[cpz-extkb] Preparing configuration directory..."
sudo install -d -m 0775 -o root -g input /etc/cpz-extkb
if [ ! -f /etc/cpz-extkb/config.json ]; then
    sudo install -m 0664 -o root -g input "$REPO_ROOT/system/config.json" /etc/cpz-extkb/config.json
fi

echo "[cpz-extkb] Installing udev rule..."
sudo install -m 0644 "$REPO_ROOT/system/99-cpz-extkb.rules" /usr/lib/udev/rules.d/99-cpz-extkb.rules
sudo udevadm control --reload-rules
sudo modprobe uinput 2>/dev/null || true
sudo udevadm trigger --action=change --subsystem-match=misc --sysname-match=uinput || true
if [ -c /dev/uinput ]; then
    sudo chgrp input /dev/uinput && sudo chmod 0660 /dev/uinput || true
fi

echo "[cpz-extkb] Installing and starting non-root systemd service..."
sudo install -m 0644 "$REPO_ROOT/system/cpz-extkb-bridge.service" /usr/lib/systemd/system/cpz-extkb-bridge.service
sudo systemctl daemon-reload
sudo systemctl enable cpz-extkb-bridge.service
sudo systemctl restart cpz-extkb-bridge.service

/usr/lib/cpz-extkb/cpz-extkb-wait-device.sh
if [ ! -e /dev/input/cpz-merged-kbd ]; then
    echo "[cpz-extkb] ERROR: /dev/input/cpz-merged-kbd did not appear." >&2
    exit 1
fi
ls -l /dev/input/cpz-merged-kbd

echo "[cpz-extkb] Installing APPLaunch desktop entry and icon..."
sudo install -m 0644 "$REPO_ROOT/assets/cpz_extkb_100.png" /usr/share/APPLaunch/share/images/cpz-extkb_100.png
sudo install -m 0644 "$REPO_ROOT/system/cpz-extkb.desktop" /usr/share/APPLaunch/applications/cpz-extkb.desktop

echo "[cpz-extkb] Installation complete."
echo "[cpz-extkb] Open ExtKB from APPLaunch and switch Ext KB Mode to 'APPLaunch (Excl)' to enable."
