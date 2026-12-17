"""Per-key press counts: which key, with which modifiers held, on which keyboard.

Feeds the key heatmap and the keyboard-layout analysis. What leaves this module
is a histogram, `(device, code, mods) -> presses`: no timestamps, no order, no
sequences or bigrams, so nothing typed can be reconstructed from it.
"""

from __future__ import annotations

from evdev import ecodes as e

# One row per modifier: protocol name, bit, and the keys that hold it. AltGr
# stays apart from Alt because on the Spanish LatAm layout AltGr+key is how
# symbols are typed, and the layout analysis needs to see those separately.
_MODIFIERS = (
    ("shift", 1, (e.KEY_LEFTSHIFT, e.KEY_RIGHTSHIFT)),
    ("ctrl", 2, (e.KEY_LEFTCTRL, e.KEY_RIGHTCTRL)),
    ("alt", 4, (e.KEY_LEFTALT,)),
    ("altgr", 8, (e.KEY_RIGHTALT,)),
    ("super", 16, (e.KEY_LEFTMETA, e.KEY_RIGHTMETA)),
)

MOD_BITS: dict[str, int] = {name: bit for name, bit, _ in _MODIFIERS}
_MODIFIER_BIT: dict[int, int] = {
    code: bit for _, bit, codes in _MODIFIERS for code in codes}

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
    """Counts keydowns per (device, code, held modifiers).

    Modifier state is global, not per device: holding Shift on one keyboard
    and a letter on another still types a capital. Lives on the event-loop
    thread with every caller, so it takes no lock."""

    def __init__(self) -> None:
        self._held: set[int] = set()
        self._counts: dict[KeyCountKey, int] = {}

    def _mods(self) -> int:
        mods = 0
        for code in self._held:
            mods |= _MODIFIER_BIT[code]
        return mods

    def on_key(self, device: str, code: int, value: int) -> None:
        """`value` is evdev's: 1 press, 2 autorepeat, 0 release."""
        if code >= _FIRST_BTN_CODE:
            return
        if value == 0:
            self._held.discard(code)
            return
        if value != 1:
            return
        # A modifier press counts with the *other* modifiers held, even if a
        # lost release left this one marked as held.
        self._held.discard(code)
        key = (device, code, self._mods())
        self._counts[key] = self._counts.get(key, 0) + 1
        if code in _MODIFIER_BIT:
            self._held.add(code)

    def drain(self) -> dict[KeyCountKey, int]:
        """Returns the counts since the last drain and starts over."""
        counts, self._counts = self._counts, {}
        return counts
