"""CardputerZero input integration bridge daemon.

Merges the built-in keyboard (tca8418c, raw passthrough) and any connected
external keyboards (udev ID_INPUT_KEYBOARD=1, hotplug-tracked) into a single
virtual uinput keyboard exposed via `/dev/input/cpz-merged-kbd`.
"""

from __future__ import annotations

import fcntl
import logging
import os
import select
import signal
import struct
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .config import (
    CONFIG_PATH,
    LAST_KEY_PATH,
    STATUS_PATH,
    load_config,
    write_last_key,
    write_status,
)
from .keymaps import (
    EV_KEY,
    EV_LED,
    EV_SYN,
    KEY_LEFTSHIFT,
    KEY_RIGHTSHIFT,
    LED_NUML,
    SYN_REPORT,
    ExternalKeyTranslator,
    key_name,
    parse_custom_map,
)

VIRTUAL_DEVICE_NAME = "cpz-merged-kbd"
INTERNAL_DEVICE_NAME = "tca8418c"
UINPUT_PATH = "/dev/uinput"

UI_SET_EVBIT = 0x40045564
UI_SET_KEYBIT = 0x40045565
UI_DEV_SETUP = 0x405C5503
UI_DEV_CREATE = 0x5501
UI_DEV_DESTROY = 0x5502
EVIOCGRAB = 0x40044590

BUS_USB = 0x03
EVENT_FORMAT = "llHHi"
EVENT_SIZE = struct.calcsize(EVENT_FORMAT)
SCAN_INTERVAL_SEC = 1.5

logging.basicConfig(
    level=logging.INFO,
    format="[cpz-extkb-bridge] %(levelname)s: %(message)s",
)
LOG = logging.getLogger("cpz-extkb-bridge")


@dataclass
class AttachedDevice:
    fd: int
    path: str
    name: str
    is_external: bool
    grabbed: bool = False
    writable: bool = False


def create_virtual_keyboard(name: str = VIRTUAL_DEVICE_NAME) -> int:
    fd = os.open(UINPUT_PATH, os.O_WRONLY | os.O_NONBLOCK)
    fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
    for keycode in range(1, 249):
        try:
            fcntl.ioctl(fd, UI_SET_KEYBIT, keycode)
        except OSError:
            pass
    setup = (
        struct.pack("HHHH", BUS_USB, 0x1D6B, 0x0104, 1)
        + name.encode("utf-8").ljust(80, b"\x00")
        + struct.pack("I", 0)
    )
    fcntl.ioctl(fd, UI_DEV_SETUP, setup)
    fcntl.ioctl(fd, UI_DEV_CREATE)
    return fd


def emit_event(fd: int, etype: int, code: int, val: int) -> None:
    now = time.time()
    sec = int(now)
    usec = int((now - sec) * 1_000_000)
    try:
        os.write(fd, struct.pack(EVENT_FORMAT, sec, usec, etype, code, val))
    except OSError as exc:
        LOG.warning("uinput write failed: %s", exc)


def read_sysfs_name(event_name: str) -> str:
    sys_path = Path(f"/sys/class/input/{event_name}/device/name")
    try:
        return sys_path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def is_udev_keyboard(dev_path: str) -> bool:
    try:
        res = subprocess.run(
            ["udevadm", "info", "--query=property", f"--name={dev_path}"],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
        return "ID_INPUT_KEYBOARD=1" in res.stdout
    except (OSError, subprocess.SubprocessError):
        return False


class KeyboardBridge:
    def __init__(self) -> None:
        self.running = True
        self.reload_requested = False
        self.dismiss_times: List[float] = []
        self.cfg = load_config(CONFIG_PATH)
        self.translator = ExternalKeyTranslator(
            layout=self.cfg["layout"],
            custom_map=parse_custom_map(self.cfg["custom_map"]),
            custom_map_enabled=self.cfg["custom_map_enabled"],
        )
        self.last_key_seq = 0
        self.out_fd: Optional[int] = None
        self.devices: Dict[int, AttachedDevice] = {}
        self.probed_paths: Dict[str, Tuple[str, bool, bool]] = {}

    def _on_stop(self, signum: int, _frame: object) -> None:
        LOG.info("Received signal %s, shutting down", signum)
        self.running = False

    def _on_reload(self, _signum: int, _frame: object) -> None:
        self.reload_requested = True

    def _on_dismiss(self, _signum: int, _frame: object) -> None:
        # Schedule two harmless Shift taps after a Terminal=true TUI exits:
        # UISTPage sets waiting_for_exit_key on its poll timer and may ignore
        # the first key release, while extra Shift taps on home are a no-op.
        now = time.time()
        self.dismiss_times = [now + 0.25, now + 0.45]

    def _emit_dismiss_tap(self) -> None:
        if self.out_fd is None:
            return
        tap_key = (
            KEY_RIGHTSHIFT
            if KEY_LEFTSHIFT in self.translator.phys_shifts
            else KEY_LEFTSHIFT
        )
        if tap_key in self.translator.phys_shifts:
            return
        emit_event(self.out_fd, EV_KEY, tap_key, 1)
        emit_event(self.out_fd, EV_SYN, SYN_REPORT, 0)
        time.sleep(0.03)
        emit_event(self.out_fd, EV_KEY, tap_key, 0)
        emit_event(self.out_fd, EV_SYN, SYN_REPORT, 0)
        LOG.info("Emitted Shift tap (code=%d) to dismiss terminal exit prompt", tap_key)

    def _should_grab(self) -> bool:
        return bool(self.cfg["enabled"] and self.cfg["grab"])

    def _apply_grab(self, dev: AttachedDevice, target: bool) -> None:
        if not dev.is_external or dev.grabbed == target:
            return
        try:
            fcntl.ioctl(dev.fd, EVIOCGRAB, 1 if target else 0)
            dev.grabbed = target
            LOG.info("EVIOCGRAB=%d on %s (%s)", 1 if target else 0, dev.path, dev.name)
        except OSError as exc:
            LOG.warning("EVIOCGRAB=%d failed on %s: %s", 1 if target else 0, dev.path, exc)

    def _sync_device_numlock_led(self, dev: AttachedDevice) -> None:
        if not dev.is_external or not dev.writable or not self.cfg["enabled"]:
            return
        val = 1 if self.translator.numlock_on else 0
        try:
            now = time.time()
            sec = int(now)
            usec = int((now - sec) * 1_000_000)
            os.write(dev.fd, struct.pack(EVENT_FORMAT, sec, usec, EV_LED, LED_NUML, val))
            os.write(dev.fd, struct.pack(EVENT_FORMAT, sec, usec, EV_SYN, SYN_REPORT, 0))
        except OSError:
            pass

    def _sync_all_numlock_leds(self) -> None:
        for dev in self.devices.values():
            self._sync_device_numlock_led(dev)

    def _reload_config(self) -> None:
        old_enabled = self.cfg["enabled"]
        self.cfg = load_config(CONFIG_PATH)
        self.translator.set_layout(self.cfg["layout"])
        self.translator.set_custom_map(
            parse_custom_map(self.cfg["custom_map"]),
            enabled=self.cfg["custom_map_enabled"],
        )
        LOG.info(
            "Config reloaded: enabled=%s layout=%s grab=%s custom_map=%s(%d)",
            self.cfg["enabled"],
            self.cfg["layout"],
            self.cfg["grab"],
            self.cfg["custom_map_enabled"],
            len(self.translator.custom_map),
        )
        if old_enabled and not self.cfg["enabled"] and self.out_fd is not None:
            for etype, code, val in self.translator.release_all():
                emit_event(self.out_fd, etype, code, val)
        target_grab = self._should_grab()
        for dev in self.devices.values():
            self._apply_grab(dev, target_grab)
        self._sync_all_numlock_leds()
        self._publish_status()

    def _publish_status(self) -> None:
        status = {
            "pid": os.getpid(),
            "running": self.running,
            "virtual_device": f"/dev/input/{VIRTUAL_DEVICE_NAME}",
            "numlock": self.translator.numlock_on,
            "config": dict(self.cfg),
            "devices": [
                {
                    "path": d.path,
                    "name": d.name,
                    "type": "ext" if d.is_external else "int",
                    "grabbed": d.grabbed,
                }
                for d in sorted(self.devices.values(), key=lambda x: (x.is_external, x.path))
            ],
            "updated_at": int(time.time()),
        }
        write_status(status, STATUS_PATH)

    def _detach_fd(self, fd: int) -> None:
        dev = self.devices.pop(fd, None)
        if dev is None:
            return
        LOG.info("Detached %s (%s)", dev.path, dev.name)
        self.probed_paths.pop(dev.path, None)
        if dev.is_external and self.out_fd is not None:
            for etype, code, val in self.translator.release_all():
                emit_event(self.out_fd, etype, code, val)
        try:
            if dev.grabbed:
                fcntl.ioctl(fd, EVIOCGRAB, 0)
        except OSError:
            pass
        try:
            os.close(fd)
        except OSError:
            pass

    def _scan_devices(self) -> bool:
        changed = False
        existing_events = {
            f"/dev/input/{fn}"
            for fn in os.listdir("/dev/input")
            if fn.startswith("event")
        }
        # Purge stale probe cache entries for removed nodes
        for p in list(self.probed_paths.keys()):
            if p not in existing_events:
                del self.probed_paths[p]

        attached_paths = {d.path for d in self.devices.values()}

        for path in sorted(existing_events):
            if path in attached_paths:
                continue
            ev_name = os.path.basename(path)
            if path in self.probed_paths:
                dname, is_int, is_ext = self.probed_paths[path]
            else:
                dname = read_sysfs_name(ev_name)
                if not dname or dname == VIRTUAL_DEVICE_NAME:
                    self.probed_paths[path] = (dname, False, False)
                    continue
                is_int = dname == INTERNAL_DEVICE_NAME
                is_ext = (not is_int) and is_udev_keyboard(path)
                self.probed_paths[path] = (dname, is_int, is_ext)

            if not (is_int or is_ext):
                continue

            writable = False
            try:
                if is_ext:
                    try:
                        fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
                        writable = True
                    except OSError:
                        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
                else:
                    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            except OSError as exc:
                LOG.warning("Failed to open %s (%s): %s", path, dname, exc)
                continue

            dev = AttachedDevice(
                fd=fd, path=path, name=dname, is_external=is_ext, writable=writable
            )
            if is_ext and self._should_grab():
                self._apply_grab(dev, True)
            if is_ext:
                self._sync_device_numlock_led(dev)
            self.devices[fd] = dev
            LOG.info(
                "Attached %s (%s) type=%s grab=%s",
                path,
                dname,
                "ext" if is_ext else "int",
                dev.grabbed,
            )
            changed = True

        return changed

    def run(self) -> None:
        signal.signal(signal.SIGTERM, self._on_stop)
        signal.signal(signal.SIGINT, self._on_stop)
        signal.signal(signal.SIGHUP, self._on_reload)
        signal.signal(signal.SIGUSR1, self._on_dismiss)

        self.out_fd = create_virtual_keyboard(VIRTUAL_DEVICE_NAME)
        LOG.info("Created virtual keyboard %s", VIRTUAL_DEVICE_NAME)
        time.sleep(0.4)

        self._scan_devices()
        self._publish_status()
        last_scan = time.time()

        try:
            while self.running:
                if self.reload_requested:
                    self.reload_requested = False
                    self._reload_config()

                now = time.time()
                while self.dismiss_times and now >= self.dismiss_times[0]:
                    self.dismiss_times.pop(0)
                    self._emit_dismiss_tap()

                if now - last_scan >= SCAN_INTERVAL_SEC:
                    if self._scan_devices():
                        self._publish_status()
                    last_scan = now

                fds = list(self.devices.keys())
                sel_timeout = 0.05 if self.dismiss_times else 0.2
                try:
                    readable, _, _ = select.select(fds, [], [], sel_timeout)
                except InterruptedError:
                    continue
                except OSError:
                    # Clean up any broken descriptors
                    for fd in list(self.devices.keys()):
                        try:
                            os.fstat(fd)
                        except OSError:
                            self._detach_fd(fd)
                    self._publish_status()
                    continue

                detached_any = False
                for fd in readable:
                    dev = self.devices.get(fd)
                    if dev is None:
                        continue
                    try:
                        data = os.read(fd, EVENT_SIZE * 64)
                    except BlockingIOError:
                        continue
                    except OSError:
                        self._detach_fd(fd)
                        detached_any = True
                        continue

                    if not data:
                        self._detach_fd(fd)
                        detached_any = True
                        continue

                    if not dev.is_external:
                        # Internal keyboard: raw passthrough
                        for offset in range(0, len(data), EVENT_SIZE):
                            chunk = data[offset : offset + EVENT_SIZE]
                            if len(chunk) == EVENT_SIZE:
                                try:
                                    os.write(self.out_fd, chunk)
                                except OSError:
                                    pass
                    else:
                        if not self.cfg["enabled"]:
                            continue
                        for offset in range(0, len(data), EVENT_SIZE):
                            chunk = data[offset : offset + EVENT_SIZE]
                            if len(chunk) != EVENT_SIZE:
                                continue
                            _, _, etype, code, val = struct.unpack(EVENT_FORMAT, chunk)
                            self.translator.last_press = None
                            for out_t, out_c, out_v in self.translator.process(
                                etype, code, val
                            ):
                                emit_event(self.out_fd, out_t, out_c, out_v)
                            if self.translator.last_press is not None:
                                raw_c, out_c, src_tag = self.translator.last_press
                                self.translator.last_press = None
                                self.last_key_seq += 1
                                write_last_key(
                                    {
                                        "seq": self.last_key_seq,
                                        "code": raw_c,
                                        "name": key_name(raw_c),
                                        "mapped": out_c,
                                        "mapped_name": None if out_c is None else key_name(out_c),
                                        "source": src_tag,
                                        "device": dev.name,
                                        "ts": time.time(),
                                    },
                                    LAST_KEY_PATH,
                                )
                            if self.translator.numlock_changed:
                                self.translator.numlock_changed = False
                                self._sync_all_numlock_leds()
                                self._publish_status()

                if detached_any:
                    self._scan_devices()
                    self._publish_status()
        finally:
            if self.out_fd is not None:
                for etype, code, val in self.translator.release_all():
                    emit_event(self.out_fd, etype, code, val)
            for fd in list(self.devices.keys()):
                self._detach_fd(fd)
            if self.out_fd is not None:
                try:
                    fcntl.ioctl(self.out_fd, UI_DEV_DESTROY)
                except OSError:
                    pass
                try:
                    os.close(self.out_fd)
                except OSError:
                    pass
                self.out_fd = None
            try:
                STATUS_PATH.unlink(missing_ok=True)
            except OSError:
                pass
            try:
                LAST_KEY_PATH.unlink(missing_ok=True)
            except OSError:
                pass
            LOG.info("Bridge exited cleanly")


def main() -> None:
    KeyboardBridge().run()


if __name__ == "__main__":
    main()
