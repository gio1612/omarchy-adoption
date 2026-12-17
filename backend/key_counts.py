"""Per-key press counts: which key, with which modifiers held, on which keyboard.

Feeds the key heatmap and the keyboard-layout analysis. What leaves this module
is a histogram, `(device, code, mods) -> presses`: no timestamps, no order, no
sequences or bigrams, so nothing typed can be reconstructed from it.
"""

from __future__ import annotations

from evdev import ecodes as e

# KEY_* codes sit below 0x100; BTN_* (mouse, touch, pen) start there.
_FIRST_BTN_CODE = 0x100

_SIBLING_SUFFIXES = (" Consumer Control", " System Control")

KeyCountKey = tuple[str, int, int]  # (device label, code, mods)


def device_label(name: str) -> str:
    """Groups a keyboard's sibling evdev nodes under one name:
    "DH747 W Corne Consumer Control" -> "DH747 W Corne"."""
    for suffix in _SIBLING_SUFFIXES:
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def key_name(code: int) -> str:
    """evdev's name for a key code, e.g. 30 -> "KEY_A"."""
    names = e.KEY.get(code)
    if names is None:
        return f"KEY_{code}"
    if isinstance(names, str):
        return names
    # KEY_MIN_INTERESTING is a range marker that shares 113 with KEY_MUTE.
    return next((n for n in names if n != "KEY_MIN_INTERESTING"), names[0])


class KeyCounter:
    """Counts keydowns per (device, code, held modifiers). Lives on the
    event-loop thread with every caller, so it takes no lock."""

    def __init__(self) -> None:
        self._counts: dict[KeyCountKey, int] = {}

    def on_press(self, device: str, code: int, mods: int) -> None:
        """One keydown (not autorepeat) with the heatmap `mods` held."""
        if code >= _FIRST_BTN_CODE:
            return
        key = (device, code, mods)
        self._counts[key] = self._counts.get(key, 0) + 1

    def drain(self) -> dict[KeyCountKey, int]:
        """Returns the counts since the last drain and starts over."""
        counts, self._counts = self._counts, {}
        return counts
