#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "[cpz-extkb] Installing Python package..."
sudo install -d -m 0755 /usr/local/lib/cpz-extkb/cpz_extkb
sudo install -m 0644 "$REPO_ROOT"/src/cpz_extkb/*.py /usr/local/lib/cpz-extkb/cpz_extkb/

echo "[cpz-extkb] Installing launcher wrapper and wait script..."
sudo tee /usr/local/bin/cpz-extkb-tui >/dev/null <<'EOF'
#!/bin/sh
exec env PYTHONPATH=/usr/local/lib/cpz-extkb /usr/bin/python3 -m cpz_extkb.tui "$@"
EOF
sudo chmod 0755 /usr/local/bin/cpz-extkb-tui

sudo install -d -m 0755 /usr/local/libexec
sudo install -m 0755 "$REPO_ROOT/system/cpz-extkb-wait-device.sh" /usr/local/libexec/cpz-extkb-wait-device.sh

sudo install -d -m 0755 /usr/local/share/cpz-extkb
sudo install -m 0644 "$REPO_ROOT/system/APPLaunch.service.d/99-cpz-extkb.conf" /usr/local/share/cpz-extkb/99-cpz-extkb.conf

echo "[cpz-extkb] Preparing configuration directory..."
sudo install -d -m 0775 -o root -g input /etc/cpz-extkb
if [ ! -f /etc/cpz-extkb/config.json ]; then
    sudo tee /etc/cpz-extkb/config.json >/dev/null <<'EOF'
{
  "enabled": true,
  "layout": "jp",
  "grab": true
}
EOF
    sudo chown root:input /etc/cpz-extkb/config.json
    sudo chmod 0664 /etc/cpz-extkb/config.json
fi

echo "[cpz-extkb] Installing udev rule..."
sudo install -m 0644 "$REPO_ROOT/system/99-cpz-extkb.rules" /etc/udev/rules.d/99-cpz-extkb.rules
sudo udevadm control --reload-rules

echo "[cpz-extkb] Installing and starting systemd service..."
sudo install -m 0644 "$REPO_ROOT/system/cpz-extkb-bridge.service" /etc/systemd/system/cpz-extkb-bridge.service
sudo systemctl daemon-reload
sudo systemctl enable cpz-extkb-bridge.service
sudo systemctl restart cpz-extkb-bridge.service

/usr/local/libexec/cpz-extkb-wait-device.sh
if [ ! -e /dev/input/cpz-merged-kbd ]; then
    echo "[cpz-extkb] ERROR: /dev/input/cpz-merged-kbd did not appear." >&2
    exit 1
fi
ls -l /dev/input/cpz-merged-kbd

echo "[cpz-extkb] Installing APPLaunch desktop entry and icon..."
sudo install -m 0644 "$REPO_ROOT/system/extkb_100.png" /usr/share/APPLaunch/share/images/extkb_100.png
sudo install -m 0644 "$REPO_ROOT/system/cpz-extkb.desktop" /usr/share/APPLaunch/applications/cpz-extkb.desktop

echo "[cpz-extkb] Configuring APPLaunch.service user drop-in..."
mkdir -p "$HOME/.config/systemd/user/APPLaunch.service.d"
install -m 0644 "$REPO_ROOT/system/APPLaunch.service.d/99-cpz-extkb.conf" \
    "$HOME/.config/systemd/user/APPLaunch.service.d/99-cpz-extkb.conf"

export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
systemctl --user daemon-reload
systemctl --user restart APPLaunch.service

echo "[cpz-extkb] Installation complete."
