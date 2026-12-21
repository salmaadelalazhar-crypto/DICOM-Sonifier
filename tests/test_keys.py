"""Shortcuts use the English letters only. Run: python -m pytest tests"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from keys import action_for  # noqa: E402


def test_space_is_play_pause():
    assert action_for("space", " ") == "play"


def test_r_and_w_work_with_and_without_caps_lock():
    assert action_for("r", "r") == "replay"
    assert action_for("R", "R") == "replay"
    assert action_for("w", "w") == "where"
    assert action_for("W", "W") == "where"


def test_ctrl_o_open_and_ctrl_s_export():
    assert action_for("o", "\x0f", ctrl=True) == "open"
    assert action_for("s", "\x13", ctrl=True) == "export"
    assert action_for("O", "\x0f", ctrl=True) == "open"


def test_arabic_letters_are_not_shortcuts():
    assert action_for("Arabic_qaf", "ق") is None
    assert action_for("Arabic_khah", "خ", ctrl=True) is None


def test_plain_o_and_s_do_nothing_and_ctrl_r_does_nothing():
    assert action_for("o", "o") is None
    assert action_for("s", "s") is None
    assert action_for("r", "\x12", ctrl=True) is None


def test_navigation_keys():
    assert action_for("Right") is None
    assert action_for("Left") is None
    assert action_for("Home") is None
    assert action_for("Down") == "row_next"
    assert action_for("Up") == "row_prev"
    assert action_for("Next") == "slice_next"
    assert action_for("Prior") == "slice_prev"
    assert action_for("Escape") == "cancel"


def test_whole_study_shortcuts_are_gone():
    assert action_for("f", "f") is None
    assert action_for("F", "F") is None
    assert action_for("e", "\x05", ctrl=True) is None
    assert action_for("Arabic_theh", "\x05", ctrl=True) is None


def test_physical_keys_work_on_arabic_layout_on_windows():
    # Windows virtual-key codes: R=0x52, W=0x57, O=0x4F, S=0x53
    assert action_for("Arabic_qaf", "ق", keycode=0x52, windows=True) == "replay"
    assert action_for("Arabic_sad", "ص", keycode=0x57, windows=True) == "where"
    assert action_for("Arabic_khah", "\x0f", ctrl=True, keycode=0x4F, windows=True) == "open"
    assert action_for("Arabic_seen", "\x13", ctrl=True, keycode=0x53, windows=True) == "export"


def test_keycode_is_ignored_off_windows_and_for_other_keys():
    assert action_for("Arabic_qaf", "ق", keycode=0x52, windows=False) is None
    assert action_for("Arabic_alef", "ا", keycode=0x48, windows=True) is None  # H is not a shortcut
    assert action_for("space", " ", keycode=0x20, windows=True) == "play"
    assert action_for("Down", "", keycode=0x28, windows=True) == "row_next"
