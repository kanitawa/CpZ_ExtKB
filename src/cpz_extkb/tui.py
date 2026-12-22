"""ExtKB Manager TUI for CardputerZero APPLaunch built-in terminal (45x10).

Uses a high-contrast raspi-config inspired palette (blue header/footer,
light-gray panel with black text, bold white on red for the active row)
so that it remains clearly legible on the 320x170 LCD.
"""

from __future__ import annotations

import fcntl
import json
import os
import select
import signal
import struct
import subprocess
import sys
import termios
import time
import tty
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .config import (
    CONFIG_PATH,
    LAST_KEY_PATH,
    STATUS_PATH,
    load_config,
    load_last_key,
    load_status,
    normalize_config,
    save_config,
)
from .keymaps import (
    EV_KEY,
    EV_SYN,
    KEY_LEFTSHIFT,
    KEY_RIGHTSHIFT,
    MAX_SOURCE_KEYCODE,
    MAX_TARGET_KEYCODE,
    SYN_REPORT,
    canonical_key_spec,
    key_name,
    parse_custom_map,
)

WIDTH = 45

TARGET_PRESETS: List[Tuple[Optional[int], str]] = [
    (1, "Escape"),
    (None, "Suppress key"),
    (15, "Tab"),
    (14, "Backspace"),
    (111, "Delete"),
    (102, "Home"),
    (107, "End"),
    (104, "Page Up"),
    (109, "Page Down"),
    (110, "Insert"),
    (29, "Left Ctrl"),
    (56, "Left Alt"),
    (28, "Enter"),
    (57, "Space"),
    (58, "Caps Lock"),
]
USER_DROPIN_DIR = Path.home() / ".config/systemd/user/APPLaunch.service.d"
USER_DROPIN_FILE = USER_DROPIN_DIR / "99-cpz-extkb.conf"
SYS_DROPIN_DIR = Path("/etc/systemd/user/APPLaunch.service.d")
SYS_DROPIN_FILE = SYS_DROPIN_DIR / "99-cpz-extkb.conf"
DROPIN_TEMPLATE = Path("/usr/share/cpz-extkb/99-cpz-extkb.conf")
SERVICE_NAME = "cpz-extkb-bridge.service"
INTERNAL_DEVICE_NAME = "tca8418c"
EVENT_FORMAT = "llHHi"
KEY_MAX = 0x2FF
EVIOCGKEY_LEN = (KEY_MAX // 8) + 1
EVIOCGKEY = 0x80004518 | (EVIOCGKEY_LEN << 16)

# ANSI styles (raspi-config inspired)
RST = "\x1b[0m"
BAR_STYLE = "\x1b[44;97;1m"         # Blue bg, bright white bold
FOOT_STYLE = "\x1b[44;93;1m"        # Blue bg, bright yellow bold
PANEL_STYLE = "\x1b[47;30m"         # Light gray bg, black text
PANEL_DIM = "\x1b[47;90m"           # Light gray bg, dark gray text
PANEL_ACCENT = "\x1b[47;38;5;18;1m" # Light gray bg, dark navy bold
PANEL_OK = "\x1b[47;38;5;22;1m"     # Light gray bg, dark green bold
PANEL_WARN = "\x1b[47;38;5;124;1m"  # Light gray bg, dark red bold
SEL_STYLE = "\x1b[41;97;1m"         # Red bg, bright white bold
INPUT_STYLE = "\x1b[40;97;1m"       # Black bg, bright white bold


def fit(text: str, width: int = WIDTH) -> str:
    if len(text) > width:
        return text[:width]
    return text.ljust(width)


def write_screen(lines: List[str]) -> None:
    """Render exactly 10 lines onto the 45x10 terminal without trailing scroll."""
    buf = ["\x1b[H"]
    for idx, line in enumerate(lines[:10]):
        if idx < 9:
            buf.append(line + RST + "\r\n")
        else:
            buf.append(line + RST)
    sys.stdout.write("".join(buf))
    sys.stdout.flush()


def is_bridge_running(status: Dict[str, Any]) -> bool:
    pid = status.get("pid")
    if isinstance(pid, int) and pid > 0:
        if os.path.exists(f"/proc/{pid}"):
            return True
    try:
        res = subprocess.run(
            ["systemctl", "is-active", "--quiet", SERVICE_NAME],
            check=False,
            timeout=1.5,
        )
        return res.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def persist_and_reload(cfg: Dict[str, Any]) -> Tuple[bool, str]:
    normalized = normalize_config(cfg)
    try:
        save_config(normalized, CONFIG_PATH)
    except PermissionError:
        # Fallback via passwordless sudo tee
        payload = json.dumps(normalized, indent=2) + "\n"
        res = subprocess.run(
            ["sudo", "-n", "tee", str(CONFIG_PATH)],
            input=payload,
            text=True,
            capture_output=True,
            check=False,
        )
        if res.returncode != 0:
            return False, "Save failed (permission)"
    except OSError as exc:
        return False, f"Save err: {exc.strerror or 'io'}"

    # Prefer direct SIGHUP to the non-root bridge process (no sudo required)
    status = load_status(STATUS_PATH)
    pid = status.get("pid")
    if isinstance(pid, int) and pid > 0:
        try:
            os.kill(pid, signal.SIGHUP)
            return True, "Saved & Applied"
        except (PermissionError, ProcessLookupError, OSError):
            pass

    res = subprocess.run(
        ["sudo", "-n", "systemctl", "reload-or-restart", SERVICE_NAME],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        return False, "Saved (reload failed)"
    return True, "Saved & Applied"


def resolve_internal_kbd_device() -> Optional[str]:
    """Locate the writable built-in tca8418c evdev node for direct dismiss."""
    for name_file in sorted(Path("/sys/class/input").glob("event*/device/name")):
        try:
            dname = name_file.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            continue
        if dname == INTERNAL_DEVICE_NAME:
            dev_path = f"/dev/input/{name_file.parent.parent.name}"
            if os.access(dev_path, os.W_OK):
                return dev_path
    return None


def _is_key_pressed(fd: int, code: int) -> bool:
    buf = bytearray(EVIOCGKEY_LEN)
    try:
        fcntl.ioctl(fd, EVIOCGKEY, buf, True)
    except OSError:
        return False
    idx = code // 8
    return idx < len(buf) and bool(buf[idx] & (1 << (code % 8)))


def _emit_evdev_shift_tap(fd: int) -> bool:
    tap_code = KEY_LEFTSHIFT
    if _is_key_pressed(fd, KEY_LEFTSHIFT):
        tap_code = KEY_RIGHTSHIFT
        if _is_key_pressed(fd, KEY_RIGHTSHIFT):
            return True
    try:
        os.write(fd, struct.pack(EVENT_FORMAT, 0, 0, EV_KEY, tap_code, 1))
        os.write(fd, struct.pack(EVENT_FORMAT, 0, 0, EV_SYN, SYN_REPORT, 0))
        time.sleep(0.03)
        os.write(fd, struct.pack(EVENT_FORMAT, 0, 0, EV_KEY, tap_code, 0))
        os.write(fd, struct.pack(EVENT_FORMAT, 0, 0, EV_SYN, SYN_REPORT, 0))
        return True
    except OSError:
        return False


def run_dismiss_worker(dev_path: str) -> int:
    """Emit two harmless Shift taps directly to an input node after TUI exits."""
    time.sleep(0.25)
    try:
        fd = os.open(dev_path, os.O_RDWR | os.O_NONBLOCK)
    except OSError:
        return 1
    try:
        ok1 = _emit_evdev_shift_tap(fd)
        time.sleep(0.17)
        ok2 = _emit_evdev_shift_tap(fd)
        return 0 if (ok1 and ok2) else 1
    finally:
        try:
            os.close(fd)
        except OSError:
            pass


def schedule_direct_exit_dismiss(dev_path: str) -> None:
    """Run --dismiss in an isolated transient user unit so it survives terminal close."""
    env = dict(os.environ)
    xdg = env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    env.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path={xdg}/bus")
    cmd = [
        "systemd-run",
        "--user",
        "--quiet",
        "--no-block",
        "--collect",
        "--description=Dismiss APPLaunch terminal prompt (ExtKB)",
        "/usr/bin/cpz-extkb-tui",
        "--dismiss",
        dev_path,
    ]
    try:
        res = subprocess.run(
            cmd,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=1.5,
            check=False,
        )
        if res.returncode == 0:
            return
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        subprocess.Popen(
            ["/usr/bin/cpz-extkb-tui", "--dismiss", dev_path],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        pass


def request_exit_dismiss(status: Dict[str, Any]) -> None:
    """Emit a harmless Shift tap to whichever input device APPLaunch currently reads."""
    applaunch_dev = os.environ.get("APPLAUNCH_LINUX_KEYBOARD_DEVICE") or os.environ.get(
        "LV_LINUX_KEYBOARD_DEVICE", ""
    )
    using_merged = applaunch_dev == "/dev/input/cpz-merged-kbd"
    pid = status.get("pid")
    if using_merged and isinstance(pid, int) and pid > 0:
        try:
            os.kill(pid, signal.SIGUSR1)
            return
        except (PermissionError, ProcessLookupError, OSError):
            pass
        try:
            res = subprocess.run(
                ["sudo", "-n", "kill", "-USR1", str(pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=1.0,
                check=False,
            )
            if res.returncode == 0:
                return
        except (OSError, subprocess.SubprocessError):
            pass

    direct_dev = (
        applaunch_dev
        if (applaunch_dev and os.access(applaunch_dev, os.W_OK))
        else resolve_internal_kbd_device()
    )
    if direct_dev:
        schedule_direct_exit_dismiss(direct_dev)


def toggle_safe_mode(enable_safe_mode: bool) -> Tuple[bool, str]:
    default_dropin = (
        "[Service]\n"
        "ExecStartPre=-/usr/lib/cpz-extkb/cpz-extkb-wait-device.sh\n"
        "EnvironmentFile=-/usr/share/cpz-extkb/applaunch.env\n"
    )
    try:
        if enable_safe_mode:
            USER_DROPIN_FILE.unlink(missing_ok=True)
            if SYS_DROPIN_FILE.exists():
                res = subprocess.run(
                    ["sudo", "-n", "rm", "-f", str(SYS_DROPIN_FILE)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if res.returncode != 0:
                    return False, "Drop-in remove failed"
        else:
            content = (
                DROPIN_TEMPLATE.read_text(encoding="utf-8")
                if DROPIN_TEMPLATE.exists()
                else default_dropin
            )
            USER_DROPIN_DIR.mkdir(parents=True, exist_ok=True)
            USER_DROPIN_FILE.write_text(content, encoding="utf-8")
    except OSError as exc:
        return False, f"Drop-in err: {exc.strerror or 'io'}"

    env = dict(os.environ)
    env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    subprocess.run(
        ["systemctl", "--user", "daemon-reload"],
        env=env,
        capture_output=True,
        check=False,
    )
    # Restart APPLaunch asynchronously so TUI exits cleanly before restart kills terminal
    subprocess.Popen(
        [
            "sh",
            "-c",
            "sleep 0.3 && systemctl --user restart APPLaunch.service",
        ],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return True, "Restarting APPLaunch..."


def read_key(fd: int, timeout: float = 0.5) -> Tuple[str, str]:
    """Read a key or ANSI escape sequence from raw stdin."""
    r, _, _ = select.select([fd], [], [], timeout)
    if not r:
        return ("NONE", "")
    b0 = os.read(fd, 1)
    if not b0:
        return ("NONE", "")
    ch = b0[0]

    if ch == 0x1B:  # ESC or escape sequence
        seq = bytearray(b0)
        for _ in range(7):
            r2, _, _ = select.select([fd], [], [], 0.035)
            if not r2:
                break
            nxt = os.read(fd, 1)
            if not nxt:
                break
            seq.extend(nxt)
            # Stop once CSI/SS3 terminator is received
            if len(seq) >= 3 and seq[1] in (ord("["), ord("O")):
                if 0x40 <= seq[-1] <= 0x7E:
                    break
        s = bytes(seq)
        mapping = {
            b"\x1b[A": ("UP", "ESC[A"),
            b"\x1b[B": ("DOWN", "ESC[B"),
            b"\x1b[C": ("RIGHT", "ESC[C"),
            b"\x1b[D": ("LEFT", "ESC[D"),
            b"\x1bOA": ("UP", "ESCOA"),
            b"\x1bOB": ("DOWN", "ESCOB"),
            b"\x1bOC": ("RIGHT", "ESCOC"),
            b"\x1bOD": ("LEFT", "ESCOD"),
            b"\x1b[3~": ("DEL", "ESC[3~"),
            b"\x1b[H": ("HOME", "ESC[H"),
            b"\x1b[F": ("END", "ESC[F"),
            b"\x1b[1~": ("HOME", "ESC[1~"),
            b"\x1b[4~": ("END", "ESC[4~"),
            b"\x1b[5~": ("PGUP", "ESC[5~"),
            b"\x1b[6~": ("PGDN", "ESC[6~"),
        }
        if s == b"\x1b":
            return ("ESC", "ESC")
        if s in mapping:
            return mapping[s]
        shown = s.decode("ascii", errors="replace").replace("\x1b", "ESC")
        return ("SEQ", shown)

    if ch in (0x0D, 0x0A):
        return ("ENTER", "0x0d")
    if ch in (0x7F, 0x08):
        return ("BS", f"0x{ch:02x}")
    if ch == 0x09:
        return ("TAB", "0x09")
    if ch == 0x03:
        return ("CTRL+C", "0x03")
    if 0x01 <= ch <= 0x1A:
        letter = chr(ord("A") + ch - 1)
        return (f"CTRL+{letter}", f"0x{ch:02x}")
    if 0x20 <= ch <= 0x7E:
        return ("CHAR", chr(ch))
    return ("RAW", f"0x{ch:02x}")


class ExtKBTui:
    def __init__(self) -> None:
        self.cfg = load_config(CONFIG_PATH)
        self.status = load_status(STATUS_PATH)
        self.selected = 0
        self.message = "Ready"
        self.message_ok = True
        self.mode = "main"  # main | test | safe | enable_confirm | cmap_list | cmap_capture | cmap_target
        self.safe_choice = 0  # 0=Cancel, 1=Confirm
        self.enable_choice = 0  # 0=Cancel, 1=Enable & Restart
        self.test_text = ""
        self.last_key_desc = "(none)"
        self.last_esc_time = 0.0
        self.last_ext_key: Dict[str, Any] = load_last_key(LAST_KEY_PATH)

        # Custom map editor state
        self.cmap_selected = 0
        self.cmap_delete_confirm: Optional[int] = None
        self.cmap_source_code: Optional[int] = None
        self.cmap_capture_seq: int = 0
        self.cmap_ignore_until: float = 0.0
        self.cmap_manual_mode: bool = False
        self.cmap_manual_buf: str = ""
        self.cmap_target_selected: int = 0
        self.cmap_target_manual: bool = False
        self.cmap_target_buf: str = ""
        self.cmap_msg: str = "Ready"
        self.cmap_msg_ok: bool = True

    def refresh_state(self) -> None:
        self.cfg = load_config(CONFIG_PATH)
        self.status = load_status(STATUS_PATH)
        self.last_ext_key = load_last_key(LAST_KEY_PATH)

    def _safe_mode_active(self) -> bool:
        return (not SYS_DROPIN_FILE.exists()) and (not USER_DROPIN_FILE.exists())

    def _parsed_custom_rules(self) -> List[Tuple[int, Optional[int]]]:
        return sorted(parse_custom_map(self.cfg.get("custom_map")).items())

    def _format_rule_short(self, src: int, dst: Optional[int]) -> str:
        sname = key_name(src)[:14]
        if dst is None:
            return f"[{src:3d}] {sname:<14} -> (DISABLE)"
        dname = key_name(dst)[:12]
        return f"[{src:3d}] {sname:<14} -> [{dst:3d}] {dname}"

    def _save_custom_map_dict(self, mapping: Dict[int, Optional[int]]) -> Tuple[bool, str]:
        self.cfg["custom_map"] = {
            canonical_key_spec(s): (None if d is None else canonical_key_spec(d))
            for s, d in sorted(mapping.items())
        }
        self.cfg = normalize_config(self.cfg)
        ok, msg = persist_and_reload(self.cfg)
        if ok:
            time.sleep(0.15)
            self.status = load_status(STATUS_PATH)
        return ok, msg

    def _render_main(self) -> None:
        running = is_bridge_running(self.status)
        safe = self._safe_mode_active()
        badge = "[SAFE MODE]" if safe else ("[Bridge: RUN]" if running else "[Bridge:OFF]")
        title = "ExtKB Manager"
        header = BAR_STYLE + fit(title + " " * max(1, WIDTH - len(title) - len(badge)) + badge)

        devs = self.status.get("devices", [])
        ext_devs = [d for d in devs if d.get("type") == "ext"]
        int_devs = [d for d in devs if d.get("type") == "int"]
        int_lbl = int_devs[0]["name"] if int_devs else "tca8418c"
        if ext_devs:
            ext_lbl = f"{len(ext_devs)} ({ext_devs[0]['name']})"
        else:
            ext_lbl = "0 (None)"
        summary = PANEL_ACCENT + fit(f"Int:{int_lbl}  Ext:{ext_lbl}")
        sep = PANEL_DIM + ("-" * WIDTH)

        ext_mode = "APPLaunch (Excl)" if self.cfg["enabled"] else "OFF (Pass HDMI)"
        layout_lbl = "JP (JIS 109)" if self.cfg["layout"] == "jp" else "US (ANSI 104)"
        rule_cnt = len(self._parsed_custom_rules())
        cmap_state = "ON" if self.cfg.get("custom_map_enabled", True) else "OFF"
        rule_unit = "rule" if rule_cnt == 1 else "rules"
        safe_item = (
            "5. Exit Safe Mode (Enable Merged)"
            if safe
            else "5. Safe Mode (Direct Built-in)"
        )
        items = [
            f"1. Ext KB Mode : {ext_mode}",
            f"2. Key Layout  : {layout_lbl}",
            f"3. Custom Map  : {cmap_state} ({rule_cnt} {rule_unit}) >",
            "4. Devices & Key Test  >",
            safe_item,
        ]
        menu_lines: List[str] = []
        for idx, text in enumerate(items):
            if idx == self.selected:
                menu_lines.append(SEL_STYLE + fit(f"> {text}"))
            else:
                menu_lines.append(PANEL_STYLE + fit(f"  {text}"))

        st_style = PANEL_OK if self.message_ok else PANEL_WARN
        st_line = st_style + fit(f"Status: {self.message}")
        footer = FOOT_STYLE + fit("[F/X,Up/Dn]Move [Enter]Act [r]Ref [Esc]Exit")

        write_screen([header, summary, sep, *menu_lines, st_line, footer])

    def _render_test(self) -> None:
        header = BAR_STYLE + fit("ExtKB - Devices & Key Test")
        devs = self.status.get("devices", [])
        dev_lines: List[str] = []
        for d in devs[:2]:
            tag = "EXT" if d.get("type") == "ext" else "INT"
            ev = os.path.basename(d.get("path", "?"))
            extra = (
                f"({self.cfg['layout'].upper()},G={'Y' if d.get('grabbed') else 'N'})"
                if tag == "EXT"
                else "(pass)"
            )
            dev_lines.append(PANEL_STYLE + fit(f"[{tag}] {ev} {d.get('name', '')[:18]} {extra}"))
        while len(dev_lines) < 2:
            if len(devs) == 0 and len(dev_lines) == 0:
                dev_lines.append(PANEL_WARN + fit("No devices reported by bridge"))
            else:
                dev_lines.append(PANEL_DIM + fit("(Connect USB/BT keyboard to test)"))
        if len(devs) > 2:
            dev_lines[1] = PANEL_STYLE + fit(f"... +{len(devs) - 1} more devices")

        sep = PANEL_DIM + ("-" * WIDTH)
        prompt_lbl = PANEL_STYLE + fit("Input (> text only, BS=erase):")
        shown = self.test_text[-(WIDTH - 2) :]
        input_line = INPUT_STYLE + fit(f"> {shown}")
        last_line = PANEL_ACCENT + fit(f"Last: {self.last_key_desc}")

        raw_code = self.last_ext_key.get("code")
        if isinstance(raw_code, int):
            rname = str(self.last_ext_key.get("name") or key_name(raw_code))
            mapped = self.last_ext_key.get("mapped")
            if mapped is None:
                raw_desc = f"ExtRaw: [{raw_code}] {rname} -> (OFF)"
            elif mapped != raw_code:
                mname = str(self.last_ext_key.get("mapped_name") or key_name(mapped))
                raw_desc = f"ExtRaw: [{raw_code}] {rname} -> [{mapped}] {mname}"
            else:
                raw_desc = f"ExtRaw: [{raw_code}] {rname}"
            raw_line = PANEL_STYLE + fit(raw_desc)
        else:
            raw_line = PANEL_DIM + fit("ExtRaw: (waiting for external key)")

        hint = PANEL_DIM + fit("Press Esc twice quickly to return")
        footer = FOOT_STYLE + fit("[Esc x2] Back to Main")

        write_screen(
            [header, dev_lines[0], dev_lines[1], sep, prompt_lbl, input_line, last_line, raw_line, hint, footer]
        )

    def _render_cmap_list(self) -> None:
        rules = self._parsed_custom_rules()
        enabled = bool(self.cfg.get("custom_map_enabled", True))
        state_lbl = "ON" if enabled else "OFF"
        unit = "rule" if len(rules) == 1 else "rules"
        badge = f"[{state_lbl}: {len(rules)} {unit}]"
        title = "ExtKB - Custom Map"
        header = BAR_STYLE + fit(title + " " * max(1, WIDTH - len(title) - len(badge)) + badge)

        sub = PANEL_ACCENT + fit("Priority: Custom > Numpad > Layout")
        sep = PANEL_DIM + ("-" * WIDTH)

        total_items = len(rules) + 1  # rules + "+ Add New Mapping..."
        if self.cmap_selected >= total_items:
            self.cmap_selected = total_items - 1
        if self.cmap_selected < 0:
            self.cmap_selected = 0

        page_size = 4
        page = self.cmap_selected // page_size
        total_pages = max(1, (total_items + page_size - 1) // page_size)
        start = page * page_size

        list_lines: List[str] = []
        for idx in range(start, start + page_size):
            if idx < len(rules):
                src, dst = rules[idx]
                label = self._format_rule_short(src, dst)
                style = SEL_STYLE if idx == self.cmap_selected else PANEL_STYLE
                prefix = "> " if idx == self.cmap_selected else "  "
                list_lines.append(style + fit(prefix + label))
            elif idx == len(rules):
                style = SEL_STYLE if idx == self.cmap_selected else PANEL_ACCENT
                prefix = "> " if idx == self.cmap_selected else "  "
                list_lines.append(style + fit(prefix + "+ Add New Mapping..."))
            else:
                list_lines.append(PANEL_STYLE + fit(""))

        info_left = f"Item {self.cmap_selected + 1}/{total_items}"
        info_right = f"(Pg {page + 1}/{total_pages})"
        info_line = PANEL_DIM + fit(
            info_left + " " * max(1, WIDTH - len(info_left) - len(info_right)) + info_right
        )

        if self.cmap_delete_confirm is not None:
            dcode = self.cmap_delete_confirm
            st_line = PANEL_WARN + fit(f"Delete [{dcode}] {key_name(dcode)}? [y]Yes [n]No")
            footer = FOOT_STYLE + fit("[y]Confirm Delete  [n/Esc]Cancel")
        else:
            st_style = PANEL_OK if self.cmap_msg_ok else PANEL_WARN
            st_line = st_style + fit(f"Status: {self.cmap_msg}")
            footer = FOOT_STYLE + fit("[Enter]Edit/Add [d]Del [t]On/Off [Esc]Back")

        write_screen([header, sub, sep, *list_lines, info_line, st_line, footer])

    def _render_cmap_capture(self) -> None:
        header = BAR_STYLE + fit("Custom Map (1/2) - Source Key")
        sep = PANEL_DIM + ("-" * WIDTH)
        blank = PANEL_STYLE + fit("")

        if self.cmap_manual_mode:
            msg1 = PANEL_STYLE + fit(f"Enter source keycode (1-{MAX_SOURCE_KEYCODE}):")
            msg2 = PANEL_DIM + fit("Digits only, [BS]Erase [Enter]Next")
            box = INPUT_STYLE + fit(f"  Code: {self.cmap_manual_buf}_")
            if self.cmap_manual_buf.isdigit():
                val = int(self.cmap_manual_buf)
                if 1 <= val <= MAX_SOURCE_KEYCODE:
                    cur_line = PANEL_ACCENT + fit(f"  Name: {key_name(val)}")
                else:
                    cur_line = PANEL_WARN + fit(f"  Out of range (1-{MAX_SOURCE_KEYCODE})")
            else:
                cur_line = PANEL_DIM + fit("  e.g. 172 = KEY_HOMEPAGE")
            hint = PANEL_DIM + fit("Press [Esc] to return to capture mode")
            footer = FOOT_STYLE + fit("[0-9]Code [BS]Del [Enter]Next [Esc]Back")
            write_screen([header, sep, msg1, msg2, blank, box, cur_line, blank, hint, footer])
            return

        msg1 = PANEL_STYLE + fit("Press a key on your EXTERNAL keyboard:")
        msg2 = PANEL_DIM + fit("(Built-in KB: [Enter]Next [Esc]Cancel)")
        if self.cmap_source_code is not None:
            sc = self.cmap_source_code
            box = INPUT_STYLE + fit(f"  Detected: [{sc}] {key_name(sc)}")
            existing = parse_custom_map(self.cfg.get("custom_map"))
            if sc in existing:
                dst = existing[sc]
                dst_s = "(DISABLE)" if dst is None else f"[{dst}] {key_name(dst)}"
                cur_line = PANEL_WARN + fit(f"  Current : -> {dst_s} (overwrite)")
            else:
                cur_line = PANEL_DIM + fit("  Current : (not mapped)")
        else:
            box = INPUT_STYLE + fit("  Waiting for external key...")
            cur_line = PANEL_DIM + fit("  Current : (none)")

        hint = PANEL_DIM + fit("Tip: Press [m] to enter keycode manually")
        footer = FOOT_STYLE + fit("[Enter]Next  [m]Manual Code  [Esc]Cancel")
        write_screen([header, sep, msg1, msg2, blank, box, cur_line, blank, hint, footer])

    def _render_cmap_target(self) -> None:
        header = BAR_STYLE + fit("Custom Map (2/2) - Target Key")
        sc = self.cmap_source_code or 0
        src_line = PANEL_ACCENT + fit(f"Source: [{sc}] {key_name(sc)}")
        sep = PANEL_DIM + ("-" * WIDTH)

        if self.cmap_target_manual:
            blank = PANEL_STYLE + fit("")
            msg1 = PANEL_STYLE + fit(f"Enter target keycode (1-{MAX_TARGET_KEYCODE}, 0=OFF):")
            msg2 = PANEL_DIM + fit("0 disables the key. [Enter]Save")
            box = INPUT_STYLE + fit(f"  Target: {self.cmap_target_buf}_")
            if self.cmap_target_buf.isdigit():
                val = int(self.cmap_target_buf)
                if val == 0:
                    prev = PANEL_ACCENT + fit("  Action: (DISABLE / Suppress key)")
                elif 1 <= val <= MAX_TARGET_KEYCODE:
                    prev = PANEL_ACCENT + fit(f"  Action: [{val}] {key_name(val)}")
                else:
                    prev = PANEL_WARN + fit(f"  Out of range (0 or 1-{MAX_TARGET_KEYCODE})")
            else:
                prev = PANEL_DIM + fit("  e.g. 1 = KEY_ESC, 0 = DISABLE")
            footer = FOOT_STYLE + fit("[0-9]Code [BS]Del [Enter]Save [Esc]Back")
            write_screen([header, src_line, sep, msg1, msg2, box, prev, blank, blank, footer])
            return

        total = len(TARGET_PRESETS)
        if self.cmap_target_selected >= total:
            self.cmap_target_selected = total - 1
        if self.cmap_target_selected < 0:
            self.cmap_target_selected = 0

        page_size = 5
        page = self.cmap_target_selected // page_size
        start = page * page_size

        lines: List[str] = []
        for idx in range(start, start + page_size):
            if idx < total:
                code, desc = TARGET_PRESETS[idx]
                if code is None:
                    label = f"(---) {'DISABLE':<14} ({desc})"
                else:
                    label = f"[{code:3d}] {key_name(code)[:14]:<14} ({desc})"
                style = SEL_STYLE if idx == self.cmap_target_selected else PANEL_STYLE
                prefix = "> " if idx == self.cmap_target_selected else "  "
                lines.append(style + fit(prefix + label))
            else:
                lines.append(PANEL_STYLE + fit(""))

        hint = PANEL_DIM + fit(f"Select {self.cmap_target_selected + 1}/{total}  ([m] Manual code)")
        footer = FOOT_STYLE + fit("[F/X]Move [Enter]Save [m]Code [Esc]Back")
        write_screen([header, src_line, sep, *lines, hint, footer])

    def _render_enable_confirm(self) -> None:
        header = BAR_STYLE + fit("ExtKB - Enable for APPLaunch")
        msg1 = PANEL_STYLE + fit("Create per-user APPLaunch drop-in,")
        msg2 = PANEL_STYLE + fit("enable ExtKB, and restart launcher?")
        sep = PANEL_DIM + ("-" * WIDTH)
        blank = PANEL_STYLE + fit("")
        c0 = (SEL_STYLE if self.enable_choice == 0 else PANEL_STYLE) + fit(
            ("> [ Cancel ]" if self.enable_choice == 0 else "  [ Cancel ]")
        )
        c1 = (SEL_STYLE if self.enable_choice == 1 else PANEL_STYLE) + fit(
            ("> [ Enable & Restart ]" if self.enable_choice == 1 else "  [ Enable & Restart ]")
        )
        note = PANEL_DIM + fit("Safe Mode restores built-in anytime.")
        footer = FOOT_STYLE + fit("[F/X/Z/C]Sel [Enter]OK [Esc]Cancel")

        write_screen([header, sep, msg1, msg2, blank, c0, c1, blank, note, footer])

    def _render_safe(self) -> None:
        safe = self._safe_mode_active()
        if safe:
            header = BAR_STYLE + fit("ExtKB - Exit Safe Mode")
            msg1 = PANEL_STYLE + fit("Re-enable merged keyboard drop-in and")
            msg2 = PANEL_STYLE + fit("restart APPLaunch?")
            act_lbl = "Enable Merged KB & Restart"
        else:
            header = BAR_STYLE + fit("ExtKB - Safe Mode (Built-in Only)")
            msg1 = PANEL_STYLE + fit("Disable merged keyboard drop-in and")
            msg2 = PANEL_STYLE + fit("restart APPLaunch (built-in only)?")
            act_lbl = "Switch to Built-in & Restart"

        sep = PANEL_DIM + ("-" * WIDTH)
        blank = PANEL_STYLE + fit("")
        c0 = (SEL_STYLE if self.safe_choice == 0 else PANEL_STYLE) + fit(
            ("> [ Cancel ]" if self.safe_choice == 0 else "  [ Cancel ]")
        )
        c1 = (SEL_STYLE if self.safe_choice == 1 else PANEL_STYLE) + fit(
            (f"> [ {act_lbl} ]" if self.safe_choice == 1 else f"  [ {act_lbl} ]")
        )
        note = PANEL_DIM + fit("You can change back from this app.")
        footer = FOOT_STYLE + fit("[F/X/Z/C]Sel [Enter]OK [Esc]Cancel")

        write_screen([header, sep, msg1, msg2, blank, c0, c1, blank, note, footer])

    def run(self) -> None:
        fd = sys.stdin.fileno()
        old_term = termios.tcgetattr(fd)
        dismiss_on_exit = False
        try:
            tty.setraw(fd)
            sys.stdout.write("\x1b[?25l\x1b[2J")
            sys.stdout.flush()

            last_refresh = time.time()
            while True:
                if time.time() - last_refresh >= 2.0 and self.mode in ("main", "test", "cmap_list"):
                    self.status = load_status(STATUS_PATH)
                    last_refresh = time.time()

                if self.mode == "test":
                    self.last_ext_key = load_last_key(LAST_KEY_PATH)
                elif self.mode == "cmap_capture" and not self.cmap_manual_mode:
                    lk = load_last_key(LAST_KEY_PATH)
                    seq = lk.get("seq", 0)
                    code = lk.get("code")
                    if isinstance(seq, int) and seq > self.cmap_capture_seq and isinstance(code, int):
                        self.cmap_capture_seq = seq
                        self.cmap_source_code = code
                        self.cmap_ignore_until = time.time() + 0.18

                if self.mode == "main":
                    self._render_main()
                elif self.mode == "test":
                    self._render_test()
                elif self.mode == "cmap_list":
                    self._render_cmap_list()
                elif self.mode == "cmap_capture":
                    self._render_cmap_capture()
                elif self.mode == "cmap_target":
                    self._render_cmap_target()
                elif self.mode == "enable_confirm":
                    self._render_enable_confirm()
                else:
                    self._render_safe()

                poll_timeout = 0.1 if self.mode in ("cmap_capture", "test") else 0.5
                kind, val = read_key(fd, timeout=poll_timeout)
                if kind == "NONE":
                    continue

                if self.mode == "main":
                    if kind in ("ESC", "CTRL+C") or (kind == "CHAR" and val in ("q", "Q")):
                        dismiss_on_exit = True
                        break
                    elif kind == "UP" or (kind == "CHAR" and val in ("f", "F")):
                        self.selected = (self.selected - 1) % 5
                    elif kind == "DOWN" or (kind == "CHAR" and val in ("x", "X")):
                        self.selected = (self.selected + 1) % 5
                    elif kind == "CHAR" and val in ("r", "R"):
                        self.refresh_state()
                        self.message = "Refreshed"
                        self.message_ok = True
                    elif kind == "CHAR" and val in ("1", "2", "3", "4", "5"):
                        self.selected = int(val) - 1
                    elif kind == "ENTER":
                        if self.selected == 0:
                            if not self.cfg["enabled"] and self._safe_mode_active():
                                self.enable_choice = 0
                                self.mode = "enable_confirm"
                            else:
                                self.cfg["enabled"] = not self.cfg["enabled"]
                                self.cfg["grab"] = True
                                ok, msg = persist_and_reload(self.cfg)
                                self.message_ok = ok
                                self.message = msg
                                time.sleep(0.15)
                                self.status = load_status(STATUS_PATH)
                        elif self.selected == 1:
                            self.cfg["layout"] = "us" if self.cfg["layout"] == "jp" else "jp"
                            ok, msg = persist_and_reload(self.cfg)
                            self.message_ok = ok
                            self.message = msg
                            time.sleep(0.15)
                            self.status = load_status(STATUS_PATH)
                        elif self.selected == 2:
                            self.cfg = load_config(CONFIG_PATH)
                            self.cmap_selected = 0
                            self.cmap_delete_confirm = None
                            self.cmap_msg = "Ready"
                            self.cmap_msg_ok = True
                            self.mode = "cmap_list"
                        elif self.selected == 3:
                            self.test_text = ""
                            self.last_key_desc = "(press any key)"
                            self.last_esc_time = 0.0
                            self.last_ext_key = load_last_key(LAST_KEY_PATH)
                            self.status = load_status(STATUS_PATH)
                            self.mode = "test"
                        elif self.selected == 4:
                            self.safe_choice = 0
                            self.mode = "safe"

                elif self.mode == "cmap_list":
                    rules = self._parsed_custom_rules()
                    total_items = len(rules) + 1
                    if self.cmap_delete_confirm is not None:
                        if kind == "CHAR" and val in ("y", "Y"):
                            target_del = self.cmap_delete_confirm
                            self.cmap_delete_confirm = None
                            mapping = dict(rules)
                            mapping.pop(target_del, None)
                            ok, msg = self._save_custom_map_dict(mapping)
                            self.cmap_msg_ok = ok
                            self.cmap_msg = "Deleted & Applied" if ok else msg
                        elif kind in ("ESC", "CTRL+C") or (kind == "CHAR" and val in ("n", "N")):
                            self.cmap_delete_confirm = None
                            self.cmap_msg = "Delete cancelled"
                            self.cmap_msg_ok = True
                        continue

                    if kind in ("ESC", "CTRL+C"):
                        self.mode = "main"
                        self.message = "Ready"
                        self.message_ok = True
                    elif kind == "UP" or (kind == "CHAR" and val in ("f", "F")):
                        self.cmap_selected = (self.cmap_selected - 1) % total_items
                    elif kind == "DOWN" or (kind == "CHAR" and val in ("x", "X")):
                        self.cmap_selected = (self.cmap_selected + 1) % total_items
                    elif kind == "CHAR" and val in ("t", "T"):
                        self.cfg["custom_map_enabled"] = not bool(
                            self.cfg.get("custom_map_enabled", True)
                        )
                        ok, msg = persist_and_reload(self.cfg)
                        self.cmap_msg_ok = ok
                        self.cmap_msg = msg
                    elif kind == "CHAR" and val in ("d", "D") or kind in ("DEL", "BS"):
                        if self.cmap_selected < len(rules):
                            self.cmap_delete_confirm = rules[self.cmap_selected][0]
                    elif kind == "ENTER":
                        if self.cmap_selected < len(rules):
                            src, dst = rules[self.cmap_selected]
                            self.cmap_source_code = src
                            self.cmap_target_manual = False
                            self.cmap_target_buf = ""
                            self.cmap_target_selected = 0
                            for pidx, (pcode, _) in enumerate(TARGET_PRESETS):
                                if pcode == dst:
                                    self.cmap_target_selected = pidx
                                    break
                            self.mode = "cmap_target"
                        else:
                            lk = load_last_key(LAST_KEY_PATH)
                            self.cmap_capture_seq = lk.get("seq", 0) if isinstance(lk.get("seq"), int) else 0
                            self.cmap_source_code = None
                            self.cmap_manual_mode = False
                            self.cmap_manual_buf = ""
                            self.cmap_ignore_until = 0.0
                            self.mode = "cmap_capture"

                elif self.mode == "cmap_capture":
                    if self.cmap_manual_mode:
                        if kind in ("ESC", "CTRL+C"):
                            self.cmap_manual_mode = False
                            self.cmap_manual_buf = ""
                        elif kind == "BS":
                            self.cmap_manual_buf = self.cmap_manual_buf[:-1]
                        elif kind == "CHAR" and val.isdigit() and len(self.cmap_manual_buf) < 3:
                            self.cmap_manual_buf += val
                        elif kind == "ENTER":
                            if self.cmap_manual_buf.isdigit():
                                code = int(self.cmap_manual_buf)
                                if 1 <= code <= MAX_SOURCE_KEYCODE:
                                    self.cmap_source_code = code
                                    self.cmap_manual_mode = False
                                    self.cmap_target_manual = False
                                    self.cmap_target_buf = ""
                                    self.cmap_target_selected = 0
                                    self.mode = "cmap_target"
                        continue

                    if time.time() < self.cmap_ignore_until:
                        # Ignore echoed terminal input from the just-captured external key
                        continue

                    if kind in ("ESC", "CTRL+C"):
                        self.mode = "cmap_list"
                        self.cmap_msg = "Cancelled"
                        self.cmap_msg_ok = True
                    elif kind == "CHAR" and val in ("m", "M"):
                        self.cmap_manual_mode = True
                        self.cmap_manual_buf = (
                            str(self.cmap_source_code) if self.cmap_source_code is not None else ""
                        )
                    elif kind == "ENTER" and self.cmap_source_code is not None:
                        existing = parse_custom_map(self.cfg.get("custom_map"))
                        self.cmap_target_manual = False
                        self.cmap_target_buf = ""
                        self.cmap_target_selected = 0
                        if self.cmap_source_code in existing:
                            cur_dst = existing[self.cmap_source_code]
                            for pidx, (pcode, _) in enumerate(TARGET_PRESETS):
                                if pcode == cur_dst:
                                    self.cmap_target_selected = pidx
                                    break
                        self.mode = "cmap_target"

                elif self.mode == "cmap_target":
                    if self.cmap_target_manual:
                        if kind in ("ESC", "CTRL+C"):
                            self.cmap_target_manual = False
                            self.cmap_target_buf = ""
                        elif kind == "BS":
                            self.cmap_target_buf = self.cmap_target_buf[:-1]
                        elif kind == "CHAR" and val.isdigit() and len(self.cmap_target_buf) < 3:
                            self.cmap_target_buf += val
                        elif kind == "ENTER":
                            if self.cmap_target_buf.isdigit() and self.cmap_source_code is not None:
                                code = int(self.cmap_target_buf)
                                if code == 0 or (1 <= code <= MAX_TARGET_KEYCODE):
                                    mapping = parse_custom_map(self.cfg.get("custom_map"))
                                    mapping[self.cmap_source_code] = None if code == 0 else code
                                    ok, msg = self._save_custom_map_dict(mapping)
                                    self.cmap_msg_ok = ok
                                    self.cmap_msg = msg
                                    self.cmap_target_manual = False
                                    self.mode = "cmap_list"
                        continue

                    if kind in ("ESC", "CTRL+C"):
                        self.mode = "cmap_list"
                        self.cmap_msg = "Cancelled"
                        self.cmap_msg_ok = True
                    elif kind == "UP" or (kind == "CHAR" and val in ("f", "F")):
                        self.cmap_target_selected = (self.cmap_target_selected - 1) % len(TARGET_PRESETS)
                    elif kind == "DOWN" or (kind == "CHAR" and val in ("x", "X")):
                        self.cmap_target_selected = (self.cmap_target_selected + 1) % len(TARGET_PRESETS)
                    elif kind == "CHAR" and val in ("m", "M"):
                        self.cmap_target_manual = True
                        self.cmap_target_buf = ""
                    elif kind == "ENTER" and self.cmap_source_code is not None:
                        dst_code, _ = TARGET_PRESETS[self.cmap_target_selected]
                        mapping = parse_custom_map(self.cfg.get("custom_map"))
                        mapping[self.cmap_source_code] = dst_code
                        ok, msg = self._save_custom_map_dict(mapping)
                        self.cmap_msg_ok = ok
                        self.cmap_msg = msg
                        self.mode = "cmap_list"

                elif self.mode == "test":
                    if kind == "ESC":
                        now = time.time()
                        if now - self.last_esc_time <= 0.8:
                            self.mode = "main"
                            self.message = "Returned from Key Test"
                            self.message_ok = True
                            continue
                        self.last_esc_time = now
                        self.last_key_desc = "[ESC] (press Esc again to back)"
                    elif kind == "CHAR":
                        self.last_esc_time = 0.0
                        self.test_text += val
                        self.last_key_desc = f"'{val}' (0x{ord(val):02x})"
                    elif kind == "BS":
                        self.last_esc_time = 0.0
                        self.test_text = self.test_text[:-1]
                        self.last_key_desc = f"[BS] ({val})"
                    else:
                        self.last_esc_time = 0.0
                        self.last_key_desc = f"[{kind}] ({val})"

                elif self.mode == "enable_confirm":
                    if kind in ("ESC", "CTRL+C"):
                        self.mode = "main"
                        self.message = "Cancelled"
                        self.message_ok = True
                    elif kind in ("UP", "DOWN", "LEFT", "RIGHT") or (
                        kind == "CHAR" and val in ("f", "F", "x", "X", "z", "Z", "c", "C")
                    ):
                        self.enable_choice = 1 - self.enable_choice
                    elif kind == "ENTER":
                        if self.enable_choice == 0:
                            self.mode = "main"
                            self.message = "Cancelled"
                            self.message_ok = True
                        else:
                            self.cfg["enabled"] = True
                            self.cfg["grab"] = True
                            ok_cfg, msg_cfg = persist_and_reload(self.cfg)
                            if not ok_cfg:
                                self.message_ok = False
                                self.message = msg_cfg
                                self.mode = "main"
                            else:
                                ok, msg = toggle_safe_mode(False)
                                self.message_ok = ok
                                self.message = msg
                                self.mode = "main"
                                if ok:
                                    self._render_main()
                                    time.sleep(0.25)
                                    break

                elif self.mode == "safe":
                    if kind in ("ESC", "CTRL+C"):
                        self.mode = "main"
                        self.message = "Cancelled"
                        self.message_ok = True
                    elif kind in ("UP", "DOWN", "LEFT", "RIGHT") or (
                        kind == "CHAR" and val in ("f", "F", "x", "X", "z", "Z", "c", "C")
                    ):
                        self.safe_choice = 1 - self.safe_choice
                    elif kind == "ENTER":
                        if self.safe_choice == 0:
                            self.mode = "main"
                            self.message = "Cancelled"
                            self.message_ok = True
                        else:
                            enable_safe = not self._safe_mode_active()
                            if not enable_safe and not self.cfg["enabled"]:
                                self.cfg["enabled"] = True
                                self.cfg["grab"] = True
                                persist_and_reload(self.cfg)
                            ok, msg = toggle_safe_mode(enable_safe)
                            self.message_ok = ok
                            self.message = msg
                            self.mode = "main"
                            if ok:
                                self._render_main()
                                time.sleep(0.25)
                                break
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_term)
            sys.stdout.write(RST + "\x1b[?25h\x1b[2J\x1b[H")
            sys.stdout.flush()
            if dismiss_on_exit:
                request_exit_dismiss(load_status(STATUS_PATH))


def main() -> None:
    if len(sys.argv) >= 3 and sys.argv[1] == "--dismiss":
        raise SystemExit(run_dismiss_worker(sys.argv[2]))
    ExtKBTui().run()


if __name__ == "__main__":
    main()
