#!/usr/bin/env bash
set -euo pipefail

echo "[cpz-extkb] Removing APPLaunch.service drop-in..."
rm -f "$HOME/.config/systemd/user/APPLaunch.service.d/99-cpz-extkb.conf"
sudo rm -f /etc/systemd/user/APPLaunch.service.d/99-cpz-extkb.conf

export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
systemctl --user daemon-reload
systemctl --user restart APPLaunch.service || true

echo "[cpz-extkb] Removing APPLaunch desktop entry and icon..."
sudo rm -f /usr/share/APPLaunch/applications/cpz-extkb.desktop
sudo rm -f /usr/share/APPLaunch/share/images/cpz-extkb_100.png /usr/share/APPLaunch/share/images/extkb_100.png

echo "[cpz-extkb] Stopping and removing systemd service..."
sudo systemctl disable --now cpz-extkb-bridge.service 2>/dev/null || true
sudo rm -f /etc/systemd/system/cpz-extkb-bridge.service /usr/lib/systemd/system/cpz-extkb-bridge.service
sudo systemctl daemon-reload

echo "[cpz-extkb] Removing udev rule..."
sudo rm -f /etc/udev/rules.d/99-cpz-extkb.rules /usr/lib/udev/rules.d/99-cpz-extkb.rules
sudo udevadm control --reload-rules

echo "[cpz-extkb] Removing installed files..."
sudo rm -rf /usr/local/lib/cpz-extkb /usr/lib/cpz-extkb
sudo rm -f /usr/local/bin/cpz-extkb-tui /usr/bin/cpz-extkb-tui
sudo rm -f /usr/local/libexec/cpz-extkb-wait-device.sh /usr/libexec/cpz-extkb-wait-device.sh
sudo rm -rf /usr/local/share/cpz-extkb /usr/share/cpz-extkb
sudo rm -rf /etc/cpz-extkb

echo "[cpz-extkb] Uninstall complete (restored to built-in keyboard)."
