"""ExtKB Manager TUI for CardputerZero APPLaunch built-in terminal (45x10).

Uses a high-contrast raspi-config inspired palette (blue header/footer,
light-gray panel with black text, bold white on red for the active row)
so that it remains clearly legible on the 320x170 LCD.
"""

from __future__ import annotations

import json
import os
import select
import subprocess
import sys
import termios
import time
import tty
from pathlib import Path
from typing import Any, Dict, List, Tuple

from .config import CONFIG_PATH, STATUS_PATH, load_config, load_status, save_config

WIDTH = 45
USER_DROPIN_DIR = Path.home() / ".config/systemd/user/APPLaunch.service.d"
USER_DROPIN_FILE = USER_DROPIN_DIR / "99-cpz-extkb.conf"
SYS_DROPIN_DIR = Path("/etc/systemd/user/APPLaunch.service.d")
SYS_DROPIN_FILE = SYS_DROPIN_DIR / "99-cpz-extkb.conf"
DROPIN_TEMPLATE = Path("/usr/share/cpz-extkb/99-cpz-extkb.conf")
SERVICE_NAME = "cpz-extkb-bridge.service"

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
    try:
        save_config(cfg, CONFIG_PATH)
    except PermissionError:
        # Fallback via passwordless sudo tee
        payload = json.dumps(cfg, indent=2) + "\n"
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

    res = subprocess.run(
        ["sudo", "-n", "systemctl", "reload-or-restart", SERVICE_NAME],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        return False, "Saved (reload failed)"
    return True, "Saved & Applied"


def request_exit_dismiss(status: Dict[str, Any]) -> None:
    """Signal the bridge (SIGUSR1) to emit a harmless Shift tap after TUI exits."""
    pid = status.get("pid")
    if not isinstance(pid, int) or pid <= 0:
        return
    try:
        subprocess.run(
            ["sudo", "-n", "kill", "-USR1", str(pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=1.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        pass


def toggle_safe_mode(enable_safe_mode: bool) -> Tuple[bool, str]:
    default_dropin = (
        "[Service]\n"
        "ExecStartPre=-/usr/libexec/cpz-extkb-wait-device.sh\n"
        "Environment=APPLAUNCH_LINUX_KEYBOARD_DEVICE=/dev/input/cpz-merged-kbd\n"
        "Environment=LV_LINUX_KEYBOARD_DEVICE=/dev/input/cpz-merged-kbd\n"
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
            res = subprocess.run(
                ["sudo", "-n", "install", "-d", "-m", "0755", str(SYS_DROPIN_DIR)],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode == 0:
                res2 = subprocess.run(
                    ["sudo", "-n", "tee", str(SYS_DROPIN_FILE)],
                    input=content,
                    text=True,
                    capture_output=True,
                    check=False,
                )
                if res2.returncode != 0:
                    return False, "Drop-in restore failed"
            else:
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
        self.mode = "main"  # main | test | safe
        self.safe_choice = 0  # 0=Cancel, 1=Confirm
        self.test_text = ""
        self.last_key_desc = "(none)"
        self.last_esc_time = 0.0

    def refresh_state(self) -> None:
        self.cfg = load_config(CONFIG_PATH)
        self.status = load_status(STATUS_PATH)

    def _safe_mode_active(self) -> bool:
        return (not SYS_DROPIN_FILE.exists()) and (not USER_DROPIN_FILE.exists())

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
        safe_item = (
            "4. Exit Safe Mode (Enable Merged)"
            if safe
            else "4. Safe Mode (Direct Built-in)"
        )
        items = [
            f"1. Ext KB Mode : {ext_mode}",
            f"2. Key Layout  : {layout_lbl}",
            "3. Devices & Key Test  >",
            safe_item,
        ]
        menu_lines: List[str] = []
        for idx, text in enumerate(items):
            if idx == self.selected:
                menu_lines.append(SEL_STYLE + fit(f"> {text}"))
            else:
                menu_lines.append(PANEL_STYLE + fit(f"  {text}"))

        blank = PANEL_STYLE + fit("")
        st_style = PANEL_OK if self.message_ok else PANEL_WARN
        st_line = st_style + fit(f"Status: {self.message}")
        footer = FOOT_STYLE + fit("[Up/Dn]Move [Enter]Act [r]Ref [Esc]Exit")

        write_screen([header, summary, sep, *menu_lines, blank, st_line, footer])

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
        blank = PANEL_STYLE + fit("")
        hint = PANEL_DIM + fit("Press Esc twice quickly to return")
        footer = FOOT_STYLE + fit("[Esc x2] Back to Main")

        write_screen(
            [header, dev_lines[0], dev_lines[1], sep, prompt_lbl, input_line, last_line, blank, hint, footer]
        )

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
        footer = FOOT_STYLE + fit("[Up/Dn]Select [Enter]OK [Esc]Cancel")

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
                if time.time() - last_refresh >= 2.0 and self.mode in ("main", "test"):
                    self.status = load_status(STATUS_PATH)
                    last_refresh = time.time()

                if self.mode == "main":
                    self._render_main()
                elif self.mode == "test":
                    self._render_test()
                else:
                    self._render_safe()

                kind, val = read_key(fd, timeout=0.5)
                if kind == "NONE":
                    continue

                if self.mode == "main":
                    if kind in ("ESC", "CTRL+C") or (kind == "CHAR" and val in ("q", "Q")):
                        dismiss_on_exit = True
                        break
                    elif kind == "UP":
                        self.selected = (self.selected - 1) % 4
                    elif kind == "DOWN":
                        self.selected = (self.selected + 1) % 4
                    elif kind == "CHAR" and val in ("r", "R"):
                        self.refresh_state()
                        self.message = "Refreshed"
                        self.message_ok = True
                    elif kind == "CHAR" and val in ("1", "2", "3", "4"):
                        self.selected = int(val) - 1
                    elif kind == "ENTER":
                        if self.selected == 0:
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
                            self.test_text = ""
                            self.last_key_desc = "(press any key)"
                            self.last_esc_time = 0.0
                            self.status = load_status(STATUS_PATH)
                            self.mode = "test"
                        elif self.selected == 3:
                            self.safe_choice = 0
                            self.mode = "safe"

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

                elif self.mode == "safe":
                    if kind in ("ESC", "CTRL+C"):
                        self.mode = "main"
                        self.message = "Cancelled"
                        self.message_ok = True
                    elif kind in ("UP", "DOWN", "LEFT", "RIGHT"):
                        self.safe_choice = 1 - self.safe_choice
                    elif kind == "ENTER":
                        if self.safe_choice == 0:
                            self.mode = "main"
                            self.message = "Cancelled"
                            self.message_ok = True
                        else:
                            enable_safe = not self._safe_mode_active()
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
            if dismiss_on_exit and not self._safe_mode_active():
                request_exit_dismiss(load_status(STATUS_PATH))


def main() -> None:
    ExtKBTui().run()


if __name__ == "__main__":
    main()
