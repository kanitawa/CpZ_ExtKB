#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

VERSION="$(python3 -c 'import re, pathlib; s = pathlib.Path("'"$REPO_ROOT"'/src/cpz_extkb/__init__.py").read_text(); print(re.search(r"__version__\s*=\s*\"([^\"]+)\"", s).group(1))')"
PKG_NAME="cpz-extkb"
ARCH="all"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

PKG_ROOT="$STAGE/${PKG_NAME}_${VERSION}_${ARCH}"
mkdir -p "$PKG_ROOT/DEBIAN"

# Python package
install -d -m 0755 "$PKG_ROOT/usr/lib/cpz-extkb/cpz_extkb"
install -m 0644 "$REPO_ROOT"/src/cpz_extkb/*.py "$PKG_ROOT/usr/lib/cpz-extkb/cpz_extkb/"

# TUI launcher wrapper
install -d -m 0755 "$PKG_ROOT/usr/bin"
cat <<'EOF' > "$PKG_ROOT/usr/bin/cpz-extkb-tui"
#!/bin/sh
exec env PYTHONPATH=/usr/lib/cpz-extkb /usr/bin/python3 -m cpz_extkb.tui "$@"
EOF
chmod 0755 "$PKG_ROOT/usr/bin/cpz-extkb-tui"

# Wait script and drop-in template
install -d -m 0755 "$PKG_ROOT/usr/libexec"
install -m 0755 "$REPO_ROOT/system/cpz-extkb-wait-device.sh" "$PKG_ROOT/usr/libexec/cpz-extkb-wait-device.sh"

install -d -m 0755 "$PKG_ROOT/usr/share/cpz-extkb"
install -m 0644 "$REPO_ROOT/system/APPLaunch.service.d/99-cpz-extkb.conf" "$PKG_ROOT/usr/share/cpz-extkb/99-cpz-extkb.conf"

# udev rule and systemd service
install -d -m 0755 "$PKG_ROOT/usr/lib/udev/rules.d"
install -m 0644 "$REPO_ROOT/system/99-cpz-extkb.rules" "$PKG_ROOT/usr/lib/udev/rules.d/99-cpz-extkb.rules"

install -d -m 0755 "$PKG_ROOT/usr/lib/systemd/system"
install -m 0644 "$REPO_ROOT/system/cpz-extkb-bridge.service" "$PKG_ROOT/usr/lib/systemd/system/cpz-extkb-bridge.service"

# APPLaunch desktop entry and icon
install -d -m 0755 "$PKG_ROOT/usr/share/APPLaunch/applications"
install -m 0644 "$REPO_ROOT/system/cpz-extkb.desktop" "$PKG_ROOT/usr/share/APPLaunch/applications/cpz-extkb.desktop"

install -d -m 0755 "$PKG_ROOT/usr/share/APPLaunch/share/images"
install -m 0644 "$REPO_ROOT/system/extkb_100.png" "$PKG_ROOT/usr/share/APPLaunch/share/images/extkb_100.png"

# Copyright / License
install -d -m 0755 "$PKG_ROOT/usr/share/doc/${PKG_NAME}"
install -m 0644 "$REPO_ROOT/LICENSE" "$PKG_ROOT/usr/share/doc/${PKG_NAME}/copyright"

# DEBIAN/control
cat <<EOF > "$PKG_ROOT/DEBIAN/control"
Package: ${PKG_NAME}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Maintainer: kanitawa <26862256+kanitawa@users.noreply.github.com>
Depends: python3, udev, systemd
Description: External keyboard input integration for M5Stack CardputerZero
 Merges the built-in CardputerZero keyboard (tca8418c) and external USB/HID
 keyboards into a single virtual uinput keyboard for M5CardputerZero-APPLaunch
 and its built-in CLI, with JP/US symbol remapping, numpad/NumLock support,
 and an APPLaunch TUI manager.
EOF

# DEBIAN/postinst
cat <<'EOF' > "$PKG_ROOT/DEBIAN/postinst"
#!/bin/sh
set -e

restart_user_applaunch() {
    for rdir in /run/user/*; do
        [ -d "$rdir" ] || continue
        uid="$(basename "$rdir")"
        case "$uid" in
            *[!0-9]*|"") continue ;;
        esac
        if [ "$uid" -lt 1000 ]; then
            continue
        fi
        uname="$(getent passwd "$uid" | cut -d: -f1 || true)"
        [ -n "$uname" ] || continue
        if [ -S "$rdir/bus" ]; then
            runuser -u "$uname" -- env XDG_RUNTIME_DIR="$rdir" DBUS_SESSION_BUS_ADDRESS="unix:path=$rdir/bus" \
                systemctl --user daemon-reload >/dev/null 2>&1 || true
            runuser -u "$uname" -- env XDG_RUNTIME_DIR="$rdir" DBUS_SESSION_BUS_ADDRESS="unix:path=$rdir/bus" \
                systemctl --user restart APPLaunch.service >/dev/null 2>&1 || true
        fi
    done
}

case "$1" in
    configure)
        install -d -m 0775 -o root -g input /etc/cpz-extkb
        if [ ! -f /etc/cpz-extkb/config.json ]; then
            cat <<'CFG' > /etc/cpz-extkb/config.json
{
  "enabled": true,
  "layout": "jp",
  "grab": true,
  "custom_map_enabled": true,
  "custom_map": {}
}
CFG
            chown root:input /etc/cpz-extkb/config.json
            chmod 0664 /etc/cpz-extkb/config.json
        fi

        install -d -m 0755 /etc/systemd/user/APPLaunch.service.d
        install -m 0644 /usr/share/cpz-extkb/99-cpz-extkb.conf \
            /etc/systemd/user/APPLaunch.service.d/99-cpz-extkb.conf

        udevadm control --reload-rules || true
        systemctl daemon-reload || true
        systemctl enable cpz-extkb-bridge.service || true
        systemctl restart cpz-extkb-bridge.service || true
        /usr/libexec/cpz-extkb-wait-device.sh || true

        restart_user_applaunch
        ;;
esac

exit 0
EOF
chmod 0755 "$PKG_ROOT/DEBIAN/postinst"

# DEBIAN/prerm
cat <<'EOF' > "$PKG_ROOT/DEBIAN/prerm"
#!/bin/sh
set -e

restart_user_applaunch() {
    for rdir in /run/user/*; do
        [ -d "$rdir" ] || continue
        uid="$(basename "$rdir")"
        case "$uid" in
            *[!0-9]*|"") continue ;;
        esac
        if [ "$uid" -lt 1000 ]; then
            continue
        fi
        uname="$(getent passwd "$uid" | cut -d: -f1 || true)"
        [ -n "$uname" ] || continue
        if [ -S "$rdir/bus" ]; then
            runuser -u "$uname" -- env XDG_RUNTIME_DIR="$rdir" DBUS_SESSION_BUS_ADDRESS="unix:path=$rdir/bus" \
                systemctl --user daemon-reload >/dev/null 2>&1 || true
            runuser -u "$uname" -- env XDG_RUNTIME_DIR="$rdir" DBUS_SESSION_BUS_ADDRESS="unix:path=$rdir/bus" \
                systemctl --user restart APPLaunch.service >/dev/null 2>&1 || true
        fi
    done
}

case "$1" in
    remove)
        rm -f /etc/systemd/user/APPLaunch.service.d/99-cpz-extkb.conf
        restart_user_applaunch
        systemctl disable --now cpz-extkb-bridge.service >/dev/null 2>&1 || true
        ;;
esac

exit 0
EOF
chmod 0755 "$PKG_ROOT/DEBIAN/prerm"

# DEBIAN/postrm
cat <<'EOF' > "$PKG_ROOT/DEBIAN/postrm"
#!/bin/sh
set -e

case "$1" in
    remove|purge)
        udevadm control --reload-rules >/dev/null 2>&1 || true
        systemctl daemon-reload >/dev/null 2>&1 || true
        ;;
esac

if [ "$1" = "purge" ]; then
    rm -rf /etc/cpz-extkb
    rmdir /etc/systemd/user/APPLaunch.service.d 2>/dev/null || true
fi

exit 0
EOF
chmod 0755 "$PKG_ROOT/DEBIAN/postrm"

mkdir -p "$REPO_ROOT/dist"
OUT_DEB="$REPO_ROOT/dist/${PKG_NAME}_${VERSION}_${ARCH}.deb"
dpkg-deb --root-owner-group --build "$PKG_ROOT" "$OUT_DEB"
echo "[cpz-extkb] Built $OUT_DEB"
