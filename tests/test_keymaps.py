"""Unit tests for cpz_extkb keymaps and config modules."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from cpz_extkb import config, keymaps
from cpz_extkb.keymaps import (
    EV_KEY,
    EV_SYN,
    KEY_LEFTCTRL,
    KEY_LEFTSHIFT,
    SYN_REPORT,
    ExternalKeyTranslator,
)


class TestExternalKeyTranslator(unittest.TestCase):
    def test_jp_unshifted_symbol_remap(self) -> None:
        tr = ExternalKeyTranslator("jp")
        # JIS ';' (code 39) -> TCA_SEMICOLON (79)
        down = tr.process(EV_KEY, 39, 1)
        self.assertEqual(down, [(EV_KEY, keymaps.TCA_SEMICOLON, 1)])
        rep = tr.process(EV_KEY, 39, 2)
        self.assertEqual(rep, [(EV_KEY, keymaps.TCA_SEMICOLON, 2)])
        up = tr.process(EV_KEY, 39, 0)
        self.assertEqual(up, [(EV_KEY, keymaps.TCA_SEMICOLON, 0)])

    def test_jp_shifted_symbol_temporarily_releases_shift(self) -> None:
        tr = ExternalKeyTranslator("jp")
        # Hold Left Shift
        self.assertEqual(tr.process(EV_KEY, KEY_LEFTSHIFT, 1), [(EV_KEY, KEY_LEFTSHIFT, 1)])
        # Press '2' (code 3) -> JIS Shift+2 is '"' (TCA_QUOTEDBL=82)
        down = tr.process(EV_KEY, 3, 1)
        self.assertEqual(
            down,
            [
                (EV_KEY, KEY_LEFTSHIFT, 0),
                (EV_SYN, SYN_REPORT, 0),
                (EV_KEY, keymaps.TCA_QUOTEDBL, 1),
            ],
        )
        # Release '2' -> restores Shift
        up = tr.process(EV_KEY, 3, 0)
        self.assertEqual(
            up,
            [
                (EV_KEY, keymaps.TCA_QUOTEDBL, 0),
                (EV_SYN, SYN_REPORT, 0),
                (EV_KEY, KEY_LEFTSHIFT, 1),
            ],
        )
        # Release Shift
        self.assertEqual(tr.process(EV_KEY, KEY_LEFTSHIFT, 0), [(EV_KEY, KEY_LEFTSHIFT, 0)])

    def test_us_shifted_symbol_differs_from_jp(self) -> None:
        tr = ExternalKeyTranslator("us")
        tr.process(EV_KEY, KEY_LEFTSHIFT, 1)
        # US Shift+2 -> '@' (TCA_AT=27)
        down = tr.process(EV_KEY, 3, 1)
        self.assertEqual(down[-1], (EV_KEY, keymaps.TCA_AT, 1))
        tr.process(EV_KEY, 3, 0)
        tr.process(EV_KEY, KEY_LEFTSHIFT, 0)

    def test_ctrl_combo_bypasses_symbol_remap(self) -> None:
        tr = ExternalKeyTranslator("jp")
        tr.process(EV_KEY, KEY_LEFTCTRL, 1)
        # Ctrl+[ (code 27) should NOT be remapped to TCA_BRACKETLEFT (74)
        self.assertEqual(tr.process(EV_KEY, 27, 1), [(EV_KEY, 27, 1)])
        self.assertEqual(tr.process(EV_KEY, 27, 0), [(EV_KEY, 27, 0)])
        tr.process(EV_KEY, KEY_LEFTCTRL, 0)

    def test_release_all_clears_held_keys(self) -> None:
        tr = ExternalKeyTranslator("jp")
        tr.process(EV_KEY, KEY_LEFTSHIFT, 1)
        tr.process(EV_KEY, 30, 1)  # 'A'
        released = tr.release_all()
        self.assertIn((EV_KEY, 30, 0), released)
        self.assertIn((EV_KEY, KEY_LEFTSHIFT, 0), released)
        self.assertEqual(released[-1], (EV_SYN, SYN_REPORT, 0))
        self.assertEqual(tr.release_all(), [])

    def test_all_32_tca_symbols_covered_in_both_layouts(self) -> None:
        expected_targets = {
            26, 27, 39, 40, 41, 43, 51, 52, 53, 94,
            55, 69, 70, 71, 72, 73, 74, 75, 76, 77,
            79, 80, 81, 82, 83, 85, 86, 89, 90, 91, 92, 93,
        }
        self.assertEqual(set(keymaps.JP_MAP.values()), expected_targets)
        self.assertEqual(set(keymaps.US_MAP.values()), expected_targets)

    def test_numpad_digits_and_operators_when_numlock_on(self) -> None:
        tr = ExternalKeyTranslator("jp")
        self.assertTrue(tr.numlock_on)
        # KP7 (71) -> KEY_7 (8), KP0 (82) -> KEY_0 (11), KPDOT (83) -> TCA_PERIOD (91)
        self.assertEqual(tr.process(EV_KEY, 71, 1), [(EV_KEY, 8, 1)])
        self.assertEqual(tr.process(EV_KEY, 71, 0), [(EV_KEY, 8, 0)])
        self.assertEqual(tr.process(EV_KEY, 82, 1), [(EV_KEY, 11, 1)])
        self.assertEqual(tr.process(EV_KEY, 82, 0), [(EV_KEY, 11, 0)])
        self.assertEqual(tr.process(EV_KEY, 83, 1), [(EV_KEY, keymaps.TCA_PERIOD, 1)])
        self.assertEqual(tr.process(EV_KEY, 83, 0), [(EV_KEY, keymaps.TCA_PERIOD, 0)])
        # Operators: KP/ (98), KP* (55), KP- (74), KP+ (78), KPEnter (96)
        self.assertEqual(tr.process(EV_KEY, 98, 1), [(EV_KEY, keymaps.TCA_SLASH, 1)])
        self.assertEqual(tr.process(EV_KEY, 98, 0), [(EV_KEY, keymaps.TCA_SLASH, 0)])
        self.assertEqual(tr.process(EV_KEY, 55, 1), [(EV_KEY, keymaps.TCA_ASTERISK, 1)])
        self.assertEqual(tr.process(EV_KEY, 55, 0), [(EV_KEY, keymaps.TCA_ASTERISK, 0)])
        self.assertEqual(tr.process(EV_KEY, 74, 1), [(EV_KEY, keymaps.TCA_MINUS, 1)])
        self.assertEqual(tr.process(EV_KEY, 74, 0), [(EV_KEY, keymaps.TCA_MINUS, 0)])
        self.assertEqual(tr.process(EV_KEY, 78, 1), [(EV_KEY, keymaps.TCA_PLUS, 1)])
        self.assertEqual(tr.process(EV_KEY, 78, 0), [(EV_KEY, keymaps.TCA_PLUS, 0)])
        self.assertEqual(tr.process(EV_KEY, 96, 1), [(EV_KEY, keymaps.KEY_ENTER, 1)])
        self.assertEqual(tr.process(EV_KEY, 96, 0), [(EV_KEY, keymaps.KEY_ENTER, 0)])

    def test_numlock_toggle_suppresses_grave_and_switches_to_navigation(self) -> None:
        tr = ExternalKeyTranslator("jp")
        # Press NumLock (69): must emit nothing (not '`') and flip numlock_on to False
        self.assertEqual(tr.process(EV_KEY, keymaps.KEY_NUMLOCK, 1), [])
        self.assertFalse(tr.numlock_on)
        self.assertTrue(tr.numlock_changed)
        self.assertEqual(tr.process(EV_KEY, keymaps.KEY_NUMLOCK, 0), [])
        # KP8 (72) -> KEY_UP (103), KP5 (76) -> suppressed
        self.assertEqual(tr.process(EV_KEY, 72, 1), [(EV_KEY, 103, 1)])
        self.assertEqual(tr.process(EV_KEY, 72, 0), [(EV_KEY, 103, 0)])
        self.assertEqual(tr.process(EV_KEY, 76, 1), [])
        self.assertEqual(tr.process(EV_KEY, 76, 0), [])


class TestConfig(unittest.TestCase):
    def test_normalize_and_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "config.json"
            saved = config.save_config({"enabled": False, "layout": "US", "grab": True}, p)
            self.assertEqual(saved, {"enabled": False, "layout": "us", "grab": True})
            loaded = config.load_config(p)
            self.assertEqual(loaded, saved)

    def test_invalid_layout_falls_back_to_default(self) -> None:
        norm = config.normalize_config({"layout": "fr", "enabled": "yes"})
        self.assertEqual(norm, config.DEFAULT_CONFIG)


if __name__ == "__main__":
    unittest.main()
