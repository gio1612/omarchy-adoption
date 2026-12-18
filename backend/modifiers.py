"""Which modifier keys are held right now, across every keyboard.

One state feeds the bind matcher, the typing tracker and the key counter, so
they cannot disagree. A modifier is held per device node: when a node goes
away or the kernel drops events for it (SYN_DROPPED), its releases may never
arrive, so everything it held is released.
"""

from __future__ import annotations

from evdev import ecodes as e

# name, key codes, heatmap bit (protocol `mod_bits`), Hyprland modmask bit,
# whether holding it means the keys pressed are a shortcut rather than typing.
# AltGr is apart from Alt: on the Spanish LatAm layout AltGr+key is how symbols
# are typed, while Hyprland's modmask has no bit of its own for it.
_MODIFIERS = (
    ("shift", (e.KEY_LEFTSHIFT, e.KEY_RIGHTSHIFT), 1, 1, False),
    ("ctrl", (e.KEY_LEFTCTRL, e.KEY_RIGHTCTRL), 2, 4, True),
    ("alt", (e.KEY_LEFTALT,), 4, 8, True),
    ("altgr", (e.KEY_RIGHTALT,), 8, 8, False),
    ("super", (e.KEY_LEFTMETA, e.KEY_RIGHTMETA), 16, 64, True),
)

MOD_BITS: dict[str, int] = {name: bit for name, _, bit, _, _ in _MODIFIERS}
_HEATMAP_BIT = {code: bit for _, codes, bit, _, _ in _MODIFIERS for code in codes}
_HYPR_BIT = {code: bit for _, codes, _, bit, _ in _MODIFIERS for code in codes}
_SHORTCUT = frozenset(code for _, codes, _, _, shortcut in _MODIFIERS if shortcut
                      for code in codes)


def is_modifier(code: int) -> bool:
    return code in _HEATMAP_BIT


class ModifierState:
    def __init__(self) -> None:
        self._held: dict[object, set[int]] = {}

    def update(self, device: object, code: int, value: int) -> None:
        """Feed one EV_KEY event (`value`: 1 press, 2 repeat, 0 release)."""
        if code not in _HEATMAP_BIT:
            return
        held = self._held.setdefault(device, set())
        if value:
            held.add(code)
        else:
            held.discard(code)

    def forget(self, device: object) -> None:
        self._held.pop(device, None)

    def _codes(self) -> set[int]:
        return set().union(*self._held.values())

    def heatmap_mods(self) -> int:
        mods = 0
        for code in self._codes():
            mods |= _HEATMAP_BIT[code]
        return mods

    def hypr_mask(self) -> int:
        mask = 0
        for code in self._codes():
            mask |= _HYPR_BIT[code]
        return mask

    def shortcut_held(self) -> bool:
        return not _SHORTCUT.isdisjoint(self._codes())
