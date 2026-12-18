"""Keycode translation tables for CardputerZero APPLaunch TCA8418 keymap.

APPLaunch loads `/usr/share/keymaps/tca8418_keypad_m5stack_keymap.map` (32 entries)
on its active keyboard evdev device. Standard PC keyboard symbol keycodes collide
with those 32 definitions (e.g., KEY_SEMICOLON=39 becomes '#').

This module maps standard JP (JIS 109) and US (ANSI 104) symbol keycodes from
external keyboards to the exact evdev keycodes expected by the TCA8418 keymap,
while temporarily suppressing Shift only for remapped symbol presses so that
APPLaunch emits the intended ASCII symbol reliably.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set, Tuple

EV_SYN = 0x00
EV_KEY = 0x01
EV_MSC = 0x04
EV_LED = 0x11
SYN_REPORT = 0
LED_NUML = 0x00

MAX_SOURCE_KEYCODE = 767
MAX_TARGET_KEYCODE = 248

KEY_ESC = 1
KEY_BACKSPACE = 14
KEY_TAB = 15
KEY_ENTER = 28
KEY_LEFTCTRL = 29
KEY_LEFTSHIFT = 42
KEY_RIGHTSHIFT = 54
KEY_LEFTALT = 56
KEY_SPACE = 57
KEY_CAPSLOCK = 58
KEY_NUMLOCK = 69
KEY_RIGHTCTRL = 97
KEY_RIGHTALT = 100
KEY_HOME = 102
KEY_UP = 103
KEY_PAGEUP = 104
KEY_LEFT = 105
KEY_RIGHT = 106
KEY_END = 107
KEY_DOWN = 108
KEY_PAGEDOWN = 109
KEY_INSERT = 110
KEY_DELETE = 111
KEY_POWER = 116
KEY_HOMEPAGE = 172

SHIFT_KEYS = (KEY_LEFTSHIFT, KEY_RIGHTSHIFT)
CTRL_KEYS = (KEY_LEFTCTRL, KEY_RIGHTCTRL)
ALT_KEYS = (KEY_LEFTALT, KEY_RIGHTALT)

# Built-in Linux evdev keycode <-> KEY_* name table (supplemented at runtime
# from /usr/include/linux/input-event-codes.h when present).
BUILTIN_KEY_NAMES: Dict[int, str] = {
    1: "KEY_ESC",
    2: "KEY_1", 3: "KEY_2", 4: "KEY_3", 5: "KEY_4", 6: "KEY_5",
    7: "KEY_6", 8: "KEY_7", 9: "KEY_8", 10: "KEY_9", 11: "KEY_0",
    12: "KEY_MINUS", 13: "KEY_EQUAL", 14: "KEY_BACKSPACE", 15: "KEY_TAB",
    16: "KEY_Q", 17: "KEY_W", 18: "KEY_E", 19: "KEY_R", 20: "KEY_T",
    21: "KEY_Y", 22: "KEY_U", 23: "KEY_I", 24: "KEY_O", 25: "KEY_P",
    26: "KEY_LEFTBRACE", 27: "KEY_RIGHTBRACE", 28: "KEY_ENTER",
    29: "KEY_LEFTCTRL",
    30: "KEY_A", 31: "KEY_S", 32: "KEY_D", 33: "KEY_F", 34: "KEY_G",
    35: "KEY_H", 36: "KEY_J", 37: "KEY_K", 38: "KEY_L",
    39: "KEY_SEMICOLON", 40: "KEY_APOSTROPHE", 41: "KEY_GRAVE",
    42: "KEY_LEFTSHIFT", 43: "KEY_BACKSLASH",
    44: "KEY_Z", 45: "KEY_X", 46: "KEY_C", 47: "KEY_V", 48: "KEY_B",
    49: "KEY_N", 50: "KEY_M",
    51: "KEY_COMMA", 52: "KEY_DOT", 53: "KEY_SLASH", 54: "KEY_RIGHTSHIFT",
    55: "KEY_KPASTERISK", 56: "KEY_LEFTALT", 57: "KEY_SPACE", 58: "KEY_CAPSLOCK",
    59: "KEY_F1", 60: "KEY_F2", 61: "KEY_F3", 62: "KEY_F4", 63: "KEY_F5",
    64: "KEY_F6", 65: "KEY_F7", 66: "KEY_F8", 67: "KEY_F9", 68: "KEY_F10",
    69: "KEY_NUMLOCK", 70: "KEY_SCROLLLOCK",
    71: "KEY_KP7", 72: "KEY_KP8", 73: "KEY_KP9", 74: "KEY_KPMINUS",
    75: "KEY_KP4", 76: "KEY_KP5", 77: "KEY_KP6", 78: "KEY_KPPLUS",
    79: "KEY_KP1", 80: "KEY_KP2", 81: "KEY_KP3", 82: "KEY_KP0", 83: "KEY_KPDOT",
    85: "KEY_ZENKAKUHANKAKU", 86: "KEY_102ND",
    87: "KEY_F11", 88: "KEY_F12", 89: "KEY_RO",
    92: "KEY_HENKAN", 93: "KEY_KATAKANAHIRAGANA", 94: "KEY_MUHENKAN",
    96: "KEY_KPENTER", 97: "KEY_RIGHTCTRL", 98: "KEY_KPSLASH",
    99: "KEY_SYSRQ", 100: "KEY_RIGHTALT",
    102: "KEY_HOME", 103: "KEY_UP", 104: "KEY_PAGEUP",
    105: "KEY_LEFT", 106: "KEY_RIGHT",
    107: "KEY_END", 108: "KEY_DOWN", 109: "KEY_PAGEDOWN",
    110: "KEY_INSERT", 111: "KEY_DELETE",
    113: "KEY_MUTE", 114: "KEY_VOLUMEDOWN", 115: "KEY_VOLUMEUP",
    116: "KEY_POWER", 119: "KEY_PAUSE",
    124: "KEY_YEN", 125: "KEY_LEFTMETA", 126: "KEY_RIGHTMETA", 127: "KEY_COMPOSE",
    139: "KEY_MENU", 140: "KEY_CALC", 142: "KEY_SLEEP", 143: "KEY_WAKEUP",
    144: "KEY_FILE", 150: "KEY_WWW", 152: "KEY_SCREENLOCK", 155: "KEY_MAIL",
    158: "KEY_BACK", 159: "KEY_FORWARD",
    163: "KEY_NEXTSONG", 164: "KEY_PLAYPAUSE", 165: "KEY_PREVIOUSSONG",
    166: "KEY_STOPCD", 172: "KEY_HOMEPAGE", 173: "KEY_REFRESH",
    217: "KEY_SEARCH", 224: "KEY_BRIGHTNESSDOWN", 225: "KEY_BRIGHTNESSUP",
}

_KEY_NAMES_CACHE: Optional[Dict[int, str]] = None
_NAME_TO_CODE_CACHE: Optional[Dict[str, int]] = None


def _ensure_key_tables() -> Tuple[Dict[int, str], Dict[str, int]]:
    global _KEY_NAMES_CACHE, _NAME_TO_CODE_CACHE
    if _KEY_NAMES_CACHE is not None and _NAME_TO_CODE_CACHE is not None:
        return _KEY_NAMES_CACHE, _NAME_TO_CODE_CACHE

    code_to_name: Dict[int, str] = dict(BUILTIN_KEY_NAMES)
    name_to_code: Dict[str, int] = {name: code for code, name in BUILTIN_KEY_NAMES.items()}

    try:
        with open("/usr/include/linux/input-event-codes.h", encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                m = re.match(r"#define\s+(KEY_\w+)\s+(0x[0-9a-fA-F]+|\d+)", line)
                if not m:
                    continue
                name = m.group(1)
                if name in ("KEY_MAX", "KEY_CNT", "KEY_MIN_INTERESTING", "KEY_RESERVED"):
                    continue
                code = int(m.group(2), 0)
                if 1 <= code <= MAX_SOURCE_KEYCODE:
                    code_to_name.setdefault(code, name)
                    name_to_code.setdefault(name, code)
    except OSError:
        pass

    _KEY_NAMES_CACHE = code_to_name
    _NAME_TO_CODE_CACHE = name_to_code
    return code_to_name, name_to_code


def key_name(code: int) -> str:
    """Return Linux KEY_* name for an evdev keycode, or 'KEY_<code>' if unknown."""
    code_to_name, _ = _ensure_key_tables()
    return code_to_name.get(code, f"KEY_{code}")


def canonical_key_spec(code: int) -> str:
    """Return canonical config representation (KEY_* if known, else decimal string)."""
    code_to_name, _ = _ensure_key_tables()
    return code_to_name.get(code, str(code))


def resolve_keycode(spec: Any, *, max_code: int = MAX_SOURCE_KEYCODE) -> Optional[int]:
    """Resolve an integer, numeric string, or KEY_* name into an evdev keycode."""
    if isinstance(spec, bool) or spec is None:
        return None
    if isinstance(spec, int):
        return spec if 1 <= spec <= max_code else None
    if not isinstance(spec, str):
        return None
    s = spec.strip()
    if not s:
        return None
    if s.isdigit():
        val = int(s, 10)
        return val if 1 <= val <= max_code else None
    upper = s.upper()
    _, name_to_code = _ensure_key_tables()
    if upper in name_to_code:
        val = name_to_code[upper]
        return val if 1 <= val <= max_code else None
    prefixed = upper if upper.startswith("KEY_") else f"KEY_{upper}"
    if prefixed in name_to_code:
        val = name_to_code[prefixed]
        return val if 1 <= val <= max_code else None
    return None


def parse_custom_map(raw: Any) -> Dict[int, Optional[int]]:
    """Parse raw config custom_map dict into {src_code: target_code_or_None}."""
    result: Dict[int, Optional[int]] = {}
    if not isinstance(raw, dict):
        return result
    for k, v in raw.items():
        src = resolve_keycode(k, max_code=MAX_SOURCE_KEYCODE)
        if src is None:
            continue
        if v is None:
            result[src] = None
            continue
        if isinstance(v, str) and v.strip().lower() in ("none", "null", "disable", "disabled"):
            result[src] = None
            continue
        dst = resolve_keycode(v, max_code=MAX_TARGET_KEYCODE)
        if dst is None:
            continue
        result[src] = dst
    return result

# Target keycodes defined in /usr/share/keymaps/tca8418_keypad_m5stack_keymap.map
TCA_EXCLAM = 26         # !
TCA_AT = 27             # @
TCA_NUMBERSIGN = 39     # #
TCA_DOLLAR = 40         # $
TCA_PERCENT = 41        # %
TCA_ASCIICIRCUM = 43    # ^
TCA_AMPERSAND = 51      # &
TCA_ASTERISK = 52       # *
TCA_PARENLEFT = 53      # (
TCA_PARENRIGHT = 94     # )

TCA_ASCIITILDE = 55     # ~
TCA_GRAVE = 69          # `
TCA_UNDERSCORE = 70     # _
TCA_MINUS = 71          # -
TCA_PLUS = 72           # +
TCA_EQUAL = 73          # =
TCA_BRACKETLEFT = 74    # [
TCA_BRACKETRIGHT = 75   # ]
TCA_BRACELEFT = 76      # {
TCA_BRACERIGHT = 77     # }

TCA_SEMICOLON = 79      # ;
TCA_COLON = 80          # :
TCA_APOSTROPHE = 81     # '
TCA_QUOTEDBL = 82       # "
TCA_LESS = 83           # <
TCA_GREATER = 85        # >
TCA_BACKSLASH = 86      # \
TCA_BAR = 89            # |

TCA_COMMA = 90          # ,
TCA_PERIOD = 91         # .
TCA_SLASH = 92          # /
TCA_QUESTION = 93       # ?

# (evdev_keycode, shift_held) -> tca8418_target_keycode
JP_MAP: Dict[Tuple[int, bool], int] = {
    (2, True): TCA_EXCLAM,          # Shift+1 -> !
    (3, True): TCA_QUOTEDBL,        # Shift+2 -> "
    (4, True): TCA_NUMBERSIGN,      # Shift+3 -> #
    (5, True): TCA_DOLLAR,          # Shift+4 -> $
    (6, True): TCA_PERCENT,         # Shift+5 -> %
    (7, True): TCA_AMPERSAND,       # Shift+6 -> &
    (8, True): TCA_APOSTROPHE,      # Shift+7 -> '
    (9, True): TCA_PARENLEFT,       # Shift+8 -> (
    (10, True): TCA_PARENRIGHT,     # Shift+9 -> )
    (12, False): TCA_MINUS,         # - -> -
    (12, True): TCA_EQUAL,          # Shift+- -> =
    (13, False): TCA_ASCIICIRCUM,   # ^ -> ^
    (13, True): TCA_ASCIITILDE,     # Shift+^ -> ~
    (124, False): TCA_BACKSLASH,    # KEY_YEN -> \
    (124, True): TCA_BAR,           # Shift+KEY_YEN -> |
    (26, False): TCA_AT,            # @ -> @
    (26, True): TCA_GRAVE,          # Shift+@ -> `
    (27, False): TCA_BRACKETLEFT,   # [ -> [
    (27, True): TCA_BRACELEFT,      # Shift+[ -> {
    (39, False): TCA_SEMICOLON,     # ; -> ;
    (39, True): TCA_PLUS,           # Shift+; -> +
    (40, False): TCA_COLON,         # : -> :
    (40, True): TCA_ASTERISK,       # Shift+: -> *
    (43, False): TCA_BRACKETRIGHT,  # ] -> ]
    (43, True): TCA_BRACERIGHT,     # Shift+] -> }
    (51, False): TCA_COMMA,         # , -> ,
    (51, True): TCA_LESS,           # Shift+, -> <
    (52, False): TCA_PERIOD,        # . -> .
    (52, True): TCA_GREATER,        # Shift+. -> >
    (53, False): TCA_SLASH,         # / -> /
    (53, True): TCA_QUESTION,       # Shift+/ -> ?
    (89, False): TCA_BACKSLASH,     # KEY_RO -> \
    (89, True): TCA_UNDERSCORE,     # Shift+KEY_RO -> _
}

US_MAP: Dict[Tuple[int, bool], int] = {
    (2, True): TCA_EXCLAM,          # Shift+1 -> !
    (3, True): TCA_AT,              # Shift+2 -> @
    (4, True): TCA_NUMBERSIGN,      # Shift+3 -> #
    (5, True): TCA_DOLLAR,          # Shift+4 -> $
    (6, True): TCA_PERCENT,         # Shift+5 -> %
    (7, True): TCA_ASCIICIRCUM,     # Shift+6 -> ^
    (8, True): TCA_AMPERSAND,       # Shift+7 -> &
    (9, True): TCA_ASTERISK,        # Shift+8 -> *
    (10, True): TCA_PARENLEFT,      # Shift+9 -> (
    (11, True): TCA_PARENRIGHT,     # Shift+0 -> )
    (41, False): TCA_GRAVE,         # ` -> `
    (41, True): TCA_ASCIITILDE,     # Shift+` -> ~
    (12, False): TCA_MINUS,         # - -> -
    (12, True): TCA_UNDERSCORE,     # Shift+- -> _
    (13, False): TCA_EQUAL,         # = -> =
    (13, True): TCA_PLUS,           # Shift+= -> +
    (26, False): TCA_BRACKETLEFT,   # [ -> [
    (26, True): TCA_BRACELEFT,      # Shift+[ -> {
    (27, False): TCA_BRACKETRIGHT,  # ] -> ]
    (27, True): TCA_BRACERIGHT,     # Shift+] -> }
    (43, False): TCA_BACKSLASH,     # \ -> \
    (43, True): TCA_BAR,            # Shift+\ -> |
    (39, False): TCA_SEMICOLON,     # ; -> ;
    (39, True): TCA_COLON,          # Shift+; -> :
    (40, False): TCA_APOSTROPHE,    # ' -> '
    (40, True): TCA_QUOTEDBL,       # Shift+' -> "
    (51, False): TCA_COMMA,         # , -> ,
    (51, True): TCA_LESS,           # Shift+, -> <
    (52, False): TCA_PERIOD,        # . -> .
    (52, True): TCA_GREATER,        # Shift+. -> >
    (53, False): TCA_SLASH,         # / -> /
    (53, True): TCA_QUESTION,       # Shift+/ -> ?
}

LAYOUT_MAPS: Dict[str, Dict[Tuple[int, bool], int]] = {
    "jp": JP_MAP,
    "us": US_MAP,
}

# Numpad operators & Enter (same regardless of NumLock state)
KP_ALWAYS_MAP: Dict[int, int] = {
    98: TCA_SLASH,      # KEY_KPSLASH -> /
    55: TCA_ASTERISK,   # KEY_KPASTERISK -> *
    74: TCA_MINUS,      # KEY_KPMINUS -> -
    78: TCA_PLUS,       # KEY_KPPLUS -> +
    96: KEY_ENTER,      # KEY_KPENTER -> Enter
}

# Numpad digits & dot when NumLock is ON -> standard number row / TCA_PERIOD
KP_NUM_ON_MAP: Dict[int, int] = {
    82: 11,             # KEY_KP0 -> KEY_0
    79: 2,              # KEY_KP1 -> KEY_1
    80: 3,              # KEY_KP2 -> KEY_2
    81: 4,              # KEY_KP3 -> KEY_3
    75: 5,              # KEY_KP4 -> KEY_4
    76: 6,              # KEY_KP5 -> KEY_5
    77: 7,              # KEY_KP6 -> KEY_6
    71: 8,              # KEY_KP7 -> KEY_7
    72: 9,              # KEY_KP8 -> KEY_8
    73: 10,             # KEY_KP9 -> KEY_9
    83: TCA_PERIOD,     # KEY_KPDOT -> .
}

# Numpad navigation when NumLock is OFF (None = suppress key)
KP_NUM_OFF_MAP: Dict[int, int | None] = {
    71: 102,            # KEY_KP7 -> KEY_HOME
    72: 103,            # KEY_KP8 -> KEY_UP
    73: 104,            # KEY_KP9 -> KEY_PAGEUP
    75: 105,            # KEY_KP4 -> KEY_LEFT
    76: None,           # KEY_KP5 -> suppressed (avoid '{')
    77: 106,            # KEY_KP6 -> KEY_RIGHT
    79: 107,            # KEY_KP1 -> KEY_END
    80: 108,            # KEY_KP2 -> KEY_DOWN
    81: 109,            # KEY_KP3 -> KEY_PAGEDOWN
    82: 110,            # KEY_KP0 -> KEY_INSERT
    83: 111,            # KEY_KPDOT -> KEY_DELETE
}


class ExternalKeyTranslator:
    """Stateful translator for external keyboard EV_KEY / EV_SYN events."""

    def __init__(
        self,
        layout: str = "jp",
        numlock_on: bool = True,
        custom_map: Optional[Dict[int, Optional[int]]] = None,
        custom_map_enabled: bool = True,
    ) -> None:
        self.layout = layout if layout in LAYOUT_MAPS else "jp"
        self.numlock_on: bool = numlock_on
        self.numlock_changed: bool = False
        self.custom_map_enabled: bool = bool(custom_map_enabled)
        self.custom_map: Dict[int, Optional[int]] = dict(custom_map) if custom_map else {}
        self.phys_shifts: Set[int] = set()
        self.phys_ctrls: Set[int] = set()
        self.phys_alts: Set[int] = set()
        self.shift_suppressed: bool = False
        self.active_remap: Dict[int, int] = {}
        self.active_suppressed: Set[int] = set()
        self.pressed_out: Set[int] = set()
        # (raw_code, emitted_code_or_None, source_tag) updated on key press (val == 1)
        self.last_press: Optional[Tuple[int, Optional[int], str]] = None

    def set_layout(self, layout: str) -> None:
        if layout in LAYOUT_MAPS:
            self.layout = layout

    def set_custom_map(
        self,
        custom_map: Optional[Dict[int, Optional[int]]],
        enabled: bool = True,
    ) -> None:
        self.custom_map = dict(custom_map) if custom_map else {}
        self.custom_map_enabled = bool(enabled)

    def _emit_key(self, out: List[Tuple[int, int, int]], code: int, val: int) -> None:
        if val > 0:
            self.pressed_out.add(code)
        else:
            self.pressed_out.discard(code)
        out.append((EV_KEY, code, val))

    def _handle_modifier(self, out: List[Tuple[int, int, int]], mod_code: int, val: int) -> bool:
        """Track and emit a modifier key (Shift/Ctrl/Alt). Returns True if handled."""
        if mod_code in SHIFT_KEYS:
            if val > 0:
                self.phys_shifts.add(mod_code)
            else:
                self.phys_shifts.discard(mod_code)
            if not self.shift_suppressed:
                self._emit_key(out, mod_code, val)
            return True

        if mod_code in CTRL_KEYS:
            if val > 0:
                self.phys_ctrls.add(mod_code)
            else:
                self.phys_ctrls.discard(mod_code)
            self._emit_key(out, mod_code, val)
            return True

        if mod_code in ALT_KEYS:
            if val > 0:
                self.phys_alts.add(mod_code)
            else:
                self.phys_alts.discard(mod_code)
            self._emit_key(out, mod_code, val)
            return True

        return False

    def release_all(self) -> List[Tuple[int, int, int]]:
        """Release all currently pressed virtual keys cleanly."""
        out: List[Tuple[int, int, int]] = []
        for code in sorted(self.pressed_out):
            out.append((EV_KEY, code, 0))
        if out:
            out.append((EV_SYN, SYN_REPORT, 0))
        self.pressed_out.clear()
        self.phys_shifts.clear()
        self.phys_ctrls.clear()
        self.phys_alts.clear()
        self.shift_suppressed = False
        self.active_remap.clear()
        self.active_suppressed.clear()
        return out

    def _resolve_remap(
        self, code: int, shift_on: bool, ctrl_or_alt: bool
    ) -> Tuple[bool, Optional[int], bool, str]:
        """Return (is_remapped, target_code_or_None, suppress_shift_while_active, source)."""
        if self.custom_map_enabled and code in self.custom_map:
            return (True, self.custom_map[code], False, "custom")
        if code in KP_ALWAYS_MAP:
            return (True, KP_ALWAYS_MAP[code], True, "numpad")
        if code in KP_NUM_ON_MAP:
            if self.numlock_on:
                return (True, KP_NUM_ON_MAP[code], True, "numpad")
            return (True, KP_NUM_OFF_MAP[code], False, "numpad")
        if not ctrl_or_alt:
            table = LAYOUT_MAPS[self.layout]
            if (code, shift_on) in table:
                return (True, table[(code, shift_on)], True, "layout")
        return (False, None, False, "pass")

    def process(self, etype: int, code: int, val: int) -> List[Tuple[int, int, int]]:
        """Translate a single evdev event into zero or more output events."""
        out: List[Tuple[int, int, int]] = []
        if etype == EV_MSC:
            return out
        if etype == EV_SYN:
            out.append((EV_SYN, code, val))
            return out
        if etype != EV_KEY:
            return out

        has_custom = self.custom_map_enabled and (code in self.custom_map)

        # Release/repeat for keys that were suppressed or remapped at press time
        if val == 2:
            if code in self.active_suppressed:
                return out
            target = self.active_remap.get(code, code)
            if self._handle_modifier(out, target, 2):
                return out
            self._emit_key(out, target, 2)
            return out

        if val == 0:
            if code in self.active_suppressed:
                self.active_suppressed.discard(code)
                return out
            target = self.active_remap.pop(code, code)
            if self._handle_modifier(out, target, 0):
                return out
            if code == KEY_NUMLOCK and not has_custom and target == KEY_NUMLOCK:
                return out
            self._emit_key(out, target, 0)
            if self.shift_suppressed and not self.active_remap:
                out.append((EV_SYN, SYN_REPORT, 0))
                for sc in sorted(self.phys_shifts):
                    self._emit_key(out, sc, 1)
                self.shift_suppressed = False
            return out

        if val != 1:
            return out

        # val == 1 (key press)
        if not has_custom:
            if code == KEY_NUMLOCK:
                # Never pass keycode 69 to APPLaunch (it maps to '`' in TCA8418 keymap)
                self.numlock_on = not self.numlock_on
                self.numlock_changed = True
                self.last_press = (code, None, "numlock")
                return out
            if self._handle_modifier(out, code, 1):
                self.last_press = (code, code, "pass")
                return out

        shift_on = bool(self.phys_shifts)
        ctrl_or_alt = bool(self.phys_ctrls) or bool(self.phys_alts)
        is_remapped, mapped, suppress_shift, source = self._resolve_remap(
            code, shift_on, ctrl_or_alt
        )
        if is_remapped:
            self.last_press = (code, mapped, source)
            if mapped is None:
                self.active_suppressed.add(code)
                return out
            self.active_remap[code] = mapped
            if self._handle_modifier(out, mapped, 1):
                return out
            if suppress_shift and shift_on and not self.shift_suppressed:
                for sc in sorted(self.phys_shifts):
                    self._emit_key(out, sc, 0)
                out.append((EV_SYN, SYN_REPORT, 0))
                self.shift_suppressed = True
            self._emit_key(out, mapped, 1)
        else:
            self.last_press = (code, code, "pass")
            if self.shift_suppressed and self.phys_shifts:
                for sc in sorted(self.phys_shifts):
                    self._emit_key(out, sc, 1)
                out.append((EV_SYN, SYN_REPORT, 0))
                self.shift_suppressed = False
            self._emit_key(out, code, 1)

        return out
