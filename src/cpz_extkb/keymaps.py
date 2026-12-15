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

from typing import Dict, List, Set, Tuple

EV_SYN = 0x00
EV_KEY = 0x01
EV_MSC = 0x04
EV_LED = 0x11
SYN_REPORT = 0
LED_NUML = 0x00

KEY_ENTER = 28
KEY_LEFTSHIFT = 42
KEY_RIGHTSHIFT = 54
KEY_LEFTCTRL = 29
KEY_RIGHTCTRL = 97
KEY_LEFTALT = 56
KEY_RIGHTALT = 100
KEY_NUMLOCK = 69

SHIFT_KEYS = (KEY_LEFTSHIFT, KEY_RIGHTSHIFT)
CTRL_KEYS = (KEY_LEFTCTRL, KEY_RIGHTCTRL)
ALT_KEYS = (KEY_LEFTALT, KEY_RIGHTALT)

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

    def __init__(self, layout: str = "jp", numlock_on: bool = True) -> None:
        self.layout = layout if layout in LAYOUT_MAPS else "jp"
        self.numlock_on: bool = numlock_on
        self.numlock_changed: bool = False
        self.phys_shifts: Set[int] = set()
        self.phys_ctrls: Set[int] = set()
        self.phys_alts: Set[int] = set()
        self.shift_suppressed: bool = False
        self.active_remap: Dict[int, int] = {}
        self.active_suppressed: Set[int] = set()
        self.pressed_out: Set[int] = set()

    def set_layout(self, layout: str) -> None:
        if layout in LAYOUT_MAPS:
            self.layout = layout

    def _emit_key(self, out: List[Tuple[int, int, int]], code: int, val: int) -> None:
        if val > 0:
            self.pressed_out.add(code)
        else:
            self.pressed_out.discard(code)
        out.append((EV_KEY, code, val))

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

    def _resolve_remap(self, code: int, shift_on: bool, ctrl_or_alt: bool) -> Tuple[bool, int | None, bool]:
        """Return (is_remapped, target_code_or_None, suppress_shift_while_active)."""
        if code in KP_ALWAYS_MAP:
            return (True, KP_ALWAYS_MAP[code], True)
        if code in KP_NUM_ON_MAP:
            if self.numlock_on:
                return (True, KP_NUM_ON_MAP[code], True)
            return (True, KP_NUM_OFF_MAP[code], False)
        if not ctrl_or_alt:
            table = LAYOUT_MAPS[self.layout]
            if (code, shift_on) in table:
                return (True, table[(code, shift_on)], True)
        return (False, None, False)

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

        if code == KEY_NUMLOCK:
            # Never pass keycode 69 to APPLaunch (it maps to '`' in TCA8418 keymap)
            if val == 1:
                self.numlock_on = not self.numlock_on
                self.numlock_changed = True
            return out

        if code in SHIFT_KEYS:
            if val > 0:
                self.phys_shifts.add(code)
            else:
                self.phys_shifts.discard(code)
            if not self.shift_suppressed:
                self._emit_key(out, code, val)
            return out

        if code in CTRL_KEYS:
            if val > 0:
                self.phys_ctrls.add(code)
            else:
                self.phys_ctrls.discard(code)
            self._emit_key(out, code, val)
            return out

        if code in ALT_KEYS:
            if val > 0:
                self.phys_alts.add(code)
            else:
                self.phys_alts.discard(code)
            self._emit_key(out, code, val)
            return out

        if val == 1:
            shift_on = bool(self.phys_shifts)
            ctrl_or_alt = bool(self.phys_ctrls) or bool(self.phys_alts)
            is_remapped, mapped, suppress_shift = self._resolve_remap(code, shift_on, ctrl_or_alt)
            if is_remapped:
                if mapped is None:
                    self.active_suppressed.add(code)
                    return out
                self.active_remap[code] = mapped
                if suppress_shift and shift_on and not self.shift_suppressed:
                    for sc in sorted(self.phys_shifts):
                        self._emit_key(out, sc, 0)
                    out.append((EV_SYN, SYN_REPORT, 0))
                    self.shift_suppressed = True
                self._emit_key(out, mapped, 1)
            else:
                if self.shift_suppressed and self.phys_shifts:
                    for sc in sorted(self.phys_shifts):
                        self._emit_key(out, sc, 1)
                    out.append((EV_SYN, SYN_REPORT, 0))
                    self.shift_suppressed = False
                self._emit_key(out, code, 1)
        elif val == 2:
            if code in self.active_suppressed:
                return out
            target = self.active_remap.get(code, code)
            self._emit_key(out, target, 2)
        elif val == 0:
            if code in self.active_suppressed:
                self.active_suppressed.discard(code)
                return out
            target = self.active_remap.pop(code, code)
            self._emit_key(out, target, 0)
            if self.shift_suppressed and not self.active_remap:
                out.append((EV_SYN, SYN_REPORT, 0))
                for sc in sorted(self.phys_shifts):
                    self._emit_key(out, sc, 1)
                self.shift_suppressed = False

        return out
