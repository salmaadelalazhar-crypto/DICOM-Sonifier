"""Keyboard shortcuts for CT Scan Sonifier.
Letter shortcuts use English letters (R, W, Ctrl+O, Ctrl+S).
On Windows the physical key is used, so the same keys also work when the
keyboard is set to Arabic. Arrow and page keys work on every layout.
"""
import sys

# Special keys mapping
SPECIAL = {
    "space": "play",
    "up": "row_prev",
    "kp_up": "row_prev",
    "down": "row_next",
    "kp_down": "row_next",
    "prior": "slice_prev",
    "kp_prior": "slice_prev",
    "page_up": "slice_prev",
    "next": "slice_next",
    "kp_next": "slice_next",
    "page_down": "slice_next",
    "escape": "cancel",
}

# Letter shortcuts without and with Ctrl
PLAIN = {"r": "replay", "w": "where"}
CTRL = {"o": "open", "s": "export"}


def english_letter(keysym="", char="", keycode=None, windows=None):
    """Return the English letter of the key press (lower case), or None.

    On Windows, Tk's keycode is the virtual-key code, which names the physical
    key (0x41 'A' ... 0x5A 'Z') whatever the keyboard language is.
    """
    if windows is None:
        windows = sys.platform == "win32"
    if windows and isinstance(keycode, int) and 0x41 <= keycode <= 0x5A:
        return chr(keycode + 32)
    ks = (keysym or "").lower()
    if len(ks) == 1 and "a" <= ks <= "z":
        return ks
    c = (char or "").lower()
    if len(c) == 1:
        if "a" <= c <= "z":
            return c
        # Ctrl+letter produces a control character (Ctrl+O -> \x0f)
        if 1 <= ord(c) <= 26:
            return chr(ord(c) + 96)
    return None


def action_for(keysym="", char="", ctrl=False, keycode=None, windows=None):
    """Map a key press to an action name, or None if it is not a shortcut."""
    ks = (keysym or "").lower()
    if ks in SPECIAL:
        return None if ctrl else SPECIAL[ks]
    letter = english_letter(keysym, char, keycode, windows)
    if letter is None:
        return None
    return (CTRL if ctrl else PLAIN).get(letter)
