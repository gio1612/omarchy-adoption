"""The layer cheat sheet: a Vial `.vil` file read and interpreted into what
every key does on every layer.

A `.vil` is JSON whose `layout[layer][row][col]` is a QMK keycode string, or
-1 where the matrix has no key. `load_keymap` turns it into the `keymap`
result of docs/protocol.md. Labels follow the OS keyboard layout (a LatAm
board types `Ñ` where a US one types `;`), and a chord Hyprland binds reads as
that bind's description. This reads a config file and stores nothing.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import stat
import threading
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

MAX_BYTES = 1 << 20

SKIPPED = frozenset({"KC_NO", "KC_TRNS", "KC_TRANSPARENT", "XXXXXXX", "_______"})


class KeymapError(Exception):
    """The file cannot be used as a layout; the message says why."""


# ------------------------------------------------------------- geometry
#
# Physical key positions of the Corne this layout is for, in key units,
# measured on the board: (row, col) -> (x, y, w, h, rotation in degrees,
# rotated about the key's centre).

def _corne_geometry() -> dict[tuple[int, int], tuple[float, float, float, float, float]]:
    left_stagger = (1.375, 1.375, 1.125, 1.0, 1.125, 1.25)
    right_stagger = {7: 1.25, 8: 1.125, 9: 1.0, 10: 1.125, 11: 1.375}
    table = {}
    for row in range(3):
        for col, y in enumerate(left_stagger):
            table[row, col] = (col + 0.5, y + row, 1, 1, 0)
        for col, y in right_stagger.items():
            table[row, col] = (col + 3.0, y + row, 1, 1, 0)
    table.update({
        (0, 6): (9.0, 1.75, 1, 1, 0),      # right inner column
        (1, 6): (9.0, 2.75, 1, 1, 0),
        (3, 0): (6.5, 1.75, 1, 1, 0),      # left inner column
        (3, 1): (6.5, 2.75, 1, 1, 0),
        (3, 9): (15.0, 1.375, 1, 1, 0),    # right outer column
        (3, 10): (15.0, 2.375, 1, 1, 0),
        (3, 11): (15.0, 3.375, 1, 1, 0),
        (3, 3): (4.0, 4.3, 1, 1, 0),       # left thumbs, outer to inner
        (3, 4): (5.1, 4.42, 1, 1, 15),
        (3, 5): (6.25, 4.55, 1, 1.5, 30),
        (3, 8): (11.5, 4.3, 1, 1, 0),      # right thumbs, outer to inner
        (3, 7): (10.4, 4.42, 1, 1, -15),
        (3, 6): (9.25, 4.55, 1, 1.5, -30),
    })
    return table


CORNE_GEOMETRY = _corne_geometry()
_THUMB_ROW_Y = 4.0
_MIDLINE_X = 8.5


def _geometry(rows: int, cols: int) -> dict[tuple[int, int], tuple]:
    """The Corne's positions for a 4 x 12 matrix; a plain grid otherwise."""
    if (rows, cols) == (4, 12):
        return CORNE_GEOMETRY
    return {(r, c): (float(c), float(r), 1, 1, 0) for r in range(rows) for c in range(cols)}


def _where(position: tuple) -> str:
    x, y = position[0], position[1]
    side = "left" if x < _MIDLINE_X else "right"
    return f"{side} thumb" if y >= _THUMB_ROW_Y else f"{side} hand"


# ------------------------------------------------------------ keycodes
#
# A key is reduced to modifiers plus one basic keycode, named as Vial names
# it without `KC_` (`SCOLON`, `BSPACE`). Newer QMK spellings are aliases.

_ALIASES = {
    "ESC": "ESCAPE", "ENT": "ENTER", "BSPC": "BSPACE", "SPC": "SPACE", "DEL": "DELETE",
    "INS": "INSERT", "PGDN": "PGDOWN", "PAGE_UP": "PGUP", "PAGE_DOWN": "PGDOWN",
    "LEFT_CTRL": "LCTRL", "LCTL": "LCTRL", "RCTL": "RCTRL", "LSFT": "LSHIFT",
    "RSFT": "RSHIFT", "LOPT": "LALT", "ROPT": "RALT", "LCMD": "LGUI", "RCMD": "RGUI",
    "LWIN": "LGUI", "RWIN": "RGUI", "SCLN": "SCOLON", "SEMICOLON": "SCOLON",
    "QUOT": "QUOTE", "GRV": "GRAVE", "COMM": "COMMA", "SLSH": "SLASH", "MINS": "MINUS",
    "EQL": "EQUAL", "LBRC": "LBRACKET", "RBRC": "RBRACKET", "BSLS": "BSLASH",
    "NUBS": "NONUS_BSLASH", "CAPS": "CAPSLOCK", "PSCR": "PSCREEN", "PRINT_SCREEN": "PSCREEN",
    "MS_LEFT": "MS_L", "MS_RGHT": "MS_R", "MS_RIGHT": "MS_R", "MS_UP": "MS_U",
    "MS_DOWN": "MS_D", "WH_LEFT": "WH_L", "WH_RGHT": "WH_R", "WH_UP": "WH_U",
    "WH_DOWN": "WH_D", "MS_BTN1": "BTN1", "MS_BTN2": "BTN2", "MS_BTN3": "BTN3",
    "AUDIO_MUTE": "MUTE", "AUDIO_VOL_UP": "VOLU", "AUDIO_VOL_DOWN": "VOLD",
    "MEDIA_NEXT_TRACK": "MNXT", "MEDIA_PREV_TRACK": "MPRV", "MEDIA_PLAY_PAUSE": "MPLY",
    "BRIGHTNESS_UP": "BRIU", "BRIGHTNESS_DOWN": "BRID",
}

# Basic keys whose legend does not depend on the OS layout: (label, kind).
_FIXED: dict[str, tuple[str, str]] = {
    "TAB": ("Tab", "edit"), "ESCAPE": ("Esc", "edit"), "SPACE": ("Space", "edit"),
    "ENTER": ("Enter", "edit"), "BSPACE": ("Bksp", "edit"), "DELETE": ("Del", "edit"),
    "INSERT": ("Ins", "edit"), "CAPSLOCK": ("Caps", "edit"),
    "LCTRL": ("Ctrl", "mod"), "RCTRL": ("Ctrl", "mod"), "LSHIFT": ("Shift", "mod"),
    "RSHIFT": ("Shift", "mod"), "LALT": ("Alt", "mod"), "RALT": ("AltGr", "mod"),
    "LGUI": ("Super", "mod"), "RGUI": ("Super", "mod"),
    "LEFT": ("←", "nav"), "RIGHT": ("→", "nav"), "UP": ("↑", "nav"), "DOWN": ("↓", "nav"),
    "HOME": ("Home", "nav"), "END": ("End", "nav"), "PGUP": ("PgUp", "nav"),
    "PGDOWN": ("PgDn", "nav"),
    "PSCREEN": ("PrtSc", "app"), "MUTE": ("Mute", "app"), "VOLU": ("Vol +", "app"),
    "VOLD": ("Vol -", "app"), "MNXT": ("Next", "app"), "MPRV": ("Prev", "app"),
    "MPLY": ("Play", "app"), "BRIU": ("Bright +", "app"), "BRID": ("Bright -", "app"),
    "MS_L": ("Mouse ←", "mouse"), "MS_R": ("Mouse →", "mouse"), "MS_U": ("Mouse ↑", "mouse"),
    "MS_D": ("Mouse ↓", "mouse"), "WH_L": ("Wheel ←", "mouse"), "WH_R": ("Wheel →", "mouse"),
    "WH_U": ("Wheel ↑", "mouse"), "WH_D": ("Wheel ↓", "mouse"), "BTN1": ("Click L", "mouse"),
    "BTN2": ("Click R", "mouse"), "BTN3": ("Click M", "mouse"),
}

# What each symbol key types on an OS layout: plain, with Shift, with AltGr.
_LAYOUTS: dict[str, dict[str, dict[str, str]]] = {
    "us": {
        "plain": {"MINUS": "-", "EQUAL": "=", "LBRACKET": "[", "RBRACKET": "]",
                  "BSLASH": "\\", "NONUS_BSLASH": "\\", "SCOLON": ";", "QUOTE": "'",
                  "GRAVE": "`", "COMMA": ",", "DOT": ".", "SLASH": "/"},
        "shift": {"1": "!", "2": "@", "3": "#", "4": "$", "5": "%", "6": "^", "7": "&",
                  "8": "*", "9": "(", "0": ")", "MINUS": "_", "EQUAL": "+",
                  "LBRACKET": "{", "RBRACKET": "}", "BSLASH": "|", "NONUS_BSLASH": "|",
                  "SCOLON": ":", "QUOTE": '"', "GRAVE": "~", "COMMA": "<", "DOT": ">",
                  "SLASH": "?"},
        "altgr": {},
    },
    "latam": {
        "plain": {"MINUS": "'", "EQUAL": "¿", "LBRACKET": "\u00b4", "RBRACKET": "+",
                  "BSLASH": "}", "NONUS_BSLASH": "<", "SCOLON": "Ñ", "QUOTE": "{",
                  "GRAVE": "|", "COMMA": ",", "DOT": ".", "SLASH": "-"},
        "shift": {"1": "!", "2": '"', "3": "#", "4": "$", "5": "%", "6": "&", "7": "/",
                  "8": "(", "9": ")", "0": "=", "MINUS": "?", "EQUAL": "¡",
                  "LBRACKET": "¨", "RBRACKET": "*", "BSLASH": "]", "NONUS_BSLASH": ">",
                  "SCOLON": "Ñ", "QUOTE": "[", "GRAVE": "°", "COMMA": ";", "DOT": ":",
                  "SLASH": "_"},
        "altgr": {"Q": "@", "MINUS": "\\", "RBRACKET": "~", "BSLASH": "`", "QUOTE": "^"},
    },
}

# HID usage -> basic keycode, for the numeric `0x...` form Vial saves when a
# key has no name: modifiers in bits 8-12, the usage in the low byte.
_HID = {
    **{0x04 + i: chr(ord("A") + i) for i in range(26)},
    **{0x1E + i: str((i + 1) % 10) for i in range(10)},
    **{0x3A + i: f"F{i + 1}" for i in range(12)},
    0x28: "ENTER", 0x29: "ESCAPE", 0x2A: "BSPACE", 0x2B: "TAB", 0x2C: "SPACE",
    0x2D: "MINUS", 0x2E: "EQUAL", 0x2F: "LBRACKET", 0x30: "RBRACKET", 0x31: "BSLASH",
    0x33: "SCOLON", 0x34: "QUOTE", 0x35: "GRAVE", 0x36: "COMMA", 0x37: "DOT",
    0x38: "SLASH", 0x39: "CAPSLOCK", 0x46: "PSCREEN", 0x49: "INSERT", 0x4A: "HOME",
    0x4B: "PGUP", 0x4C: "DELETE", 0x4D: "END", 0x4E: "PGDOWN", 0x4F: "RIGHT",
    0x50: "LEFT", 0x51: "DOWN", 0x52: "UP", 0x64: "NONUS_BSLASH",
    0xE0: "LCTRL", 0xE1: "LSHIFT", 0xE2: "LALT", 0xE3: "LGUI",
    0xE4: "RCTRL", 0xE5: "RSHIFT", 0xE6: "RALT", 0xE7: "RGUI",
}

CTRL, SHIFT, ALT, ALTGR, SUPER = "Ctrl", "Shift", "Alt", "AltGr", "Super"
_MOD_ORDER = (CTRL, SHIFT, ALT, ALTGR, SUPER)

# Modifier wrappers: LSFT(KC_8), C_S(KC_T), LCTL(LSFT(LGUI(KC_LEFT))), ...
_WRAPPERS: dict[str, frozenset[str]] = {
    "LCTL": frozenset({CTRL}), "RCTL": frozenset({CTRL}), "LSFT": frozenset({SHIFT}),
    "RSFT": frozenset({SHIFT}), "LALT": frozenset({ALT}), "RALT": frozenset({ALTGR}),
    "LGUI": frozenset({SUPER}), "RGUI": frozenset({SUPER}),
    "C_S": frozenset({CTRL, SHIFT}), "SGUI": frozenset({SHIFT, SUPER}),
    "LCA": frozenset({CTRL, ALT}), "LCG": frozenset({CTRL, SUPER}),
    "LAG": frozenset({ALT, SUPER}), "LSA": frozenset({SHIFT, ALT}),
    "LSG": frozenset({SHIFT, SUPER}), "LCAG": frozenset({CTRL, ALT, SUPER}),
    "MEH": frozenset({CTRL, SHIFT, ALT}), "HYPR": frozenset({CTRL, SHIFT, ALT, SUPER}),
}

_OSM_MODS = {"CTL": CTRL, "SFT": SHIFT, "ALT": ALT, "GUI": SUPER}

_LAYER_VERBS = {"MO": "hold", "LT": "hold", "TT": "hold or tap twice", "OSL": "one-shot",
                "TG": "toggle", "TO": "switch to", "DF": "default"}

_CALL = re.compile(r"^(\w+)\((.*)\)$")


def _mods_text(mods: frozenset[str]) -> str:
    return "+".join(m for m in _MOD_ORDER if m in mods)


# ------------------------------------------------------- hyprland binds

_HYPR_MASK = {SHIFT: 1, CTRL: 4, ALT: 8, SUPER: 64, ALTGR: 128}

# Hyprland names keys by keysym, or by xkb keycode (evdev code + 8) when a
# bind is written `code:NN`.
_KEYSYMS = {
    "RETURN": "ENTER", "BACKSPACE": "BSPACE", "PRINT": "PSCREEN", "PERIOD": "DOT",
    "PRIOR": "PGUP", "PAGE_UP": "PGUP", "NEXT": "PGDOWN", "PAGE_DOWN": "PGDOWN",
    "CAPS_LOCK": "CAPSLOCK", "ESC": "ESCAPE",
}
_XKB_CODES = {
    **{10 + i: str((i + 1) % 10) for i in range(10)},
    20: "MINUS", 21: "EQUAL", 34: "LBRACKET", 35: "RBRACKET", 47: "SCOLON",
    48: "QUOTE", 49: "GRAVE", 51: "BSLASH", 59: "COMMA", 60: "DOT", 61: "SLASH",
    94: "NONUS_BSLASH",
}


def _bind_index(binds: list) -> dict[tuple[int, str], str]:
    """(modmask, basic keycode) -> description of the first top-level,
    described keyboard bind for it."""
    index: dict[tuple[int, str], str] = {}
    for bind in binds:
        if not isinstance(bind, dict) or bind.get("submap") or bind.get("mouse"):
            continue
        description = str(bind.get("description") or "").strip()
        if not description:
            continue
        code = bind.get("keycode") or 0
        key = str(bind.get("key") or "").upper()
        basic = _XKB_CODES.get(code) if code else _KEYSYMS.get(key, key)
        if basic:
            index.setdefault((int(bind.get("modmask") or 0), basic), description)
    return index


# Rewrites that turn a bind description into a key legend, applied in order.
_SHORTEN = (
    (r"^Toggle |^Universal ", ""),
    (r"^Switch to workspace (\d+)$", r"WS \1"),
    (r"^Move window to (\w+) monitor$", r"To mon \1"),
    (r"^Move window to (?:the )?", "To "),
    (r"\bworkspace\b", "WS"),
    (r"\bmonitor\b", "mon"),
    (r"^Focus on (next|previous) window$", r"\1 window"),
    (r"^Focus on (\w+) window$", r"Focus \1"),
    (r"^Swap window (?:to the )?(\w+)$", r"Swap \1"),
    (r"^Minimize window.*", "Minimize"),
    (r"^Close window$", "Close"),
    (r"^scratchpad$", "Scratch"),
    (r"^Keybindings$", "Keys"),
    (r"^(\w+) menu$", r"\1"),
    (r"^window floating/tiling$", "Float"),
    (r"^Previous\b", "Prev"),
    (r"\b(?:left)\b", "←"), (r"\b(?:right)\b", "→"),
    (r"\b(?:up|above)\b", "↑"), (r"\b(?:down|below)\b", "↓"),
)


def shorten(description: str) -> str:
    text = description
    for pattern, replacement in _SHORTEN:
        text = re.sub(pattern, replacement, text)
    text = text.strip()
    return text[:1].upper() + text[1:]


_WM_WORDS = re.compile(r"workspace|window|monitor|focus|swap|scratchpad|console|float"
                       r"|full ?screen|minimi|group|tiling|split", re.IGNORECASE)
_EDIT_WORDS = re.compile(r"\b(copy|paste|cut|select all|undo|redo)\b", re.IGNORECASE)


def _bind_kind(description: str) -> str:
    if _WM_WORDS.search(description):
        return "wm"
    return "edit" if _EDIT_WORDS.search(description) else "app"


# Application conventions Hyprland does not bind: chord -> (label, kind).
_APP_CHORDS = {
    "Ctrl+T": ("New tab", "edit"), "Ctrl+Shift+T": ("Reopen tab", "edit"),
    "Ctrl+W": ("Close tab", "edit"), "Ctrl+PgUp": ("Prev tab", "nav"),
    "Ctrl+PgDn": ("Next tab", "nav"), "Ctrl+Tab": ("Next tab", "nav"),
    "Ctrl+Shift+Tab": ("Prev tab", "nav"), "Ctrl+Z": ("Undo", "edit"),
    "Ctrl+Shift+Z": ("Redo", "edit"), "Ctrl+Y": ("Redo", "edit"), "Ctrl+C": ("Copy", "edit"),
    "Ctrl+V": ("Paste", "edit"), "Ctrl+X": ("Cut", "edit"), "Ctrl+A": ("Select all", "edit"),
    "Ctrl+S": ("Save", "edit"), "Ctrl+F": ("Find", "edit"), "Ctrl+Bksp": ("Del word", "edit"),
    "Ctrl+Del": ("Del word →", "edit"), "Ctrl+←": ("Word ←", "nav"), "Ctrl+→": ("Word →", "nav"),
    "Alt+←": ("Back", "nav"), "Alt+→": ("Forward", "nav"),
}


# --------------------------------------------------------- interpretation

@dataclass(frozen=True)
class Action:
    """What one key does: the legend and what it means."""
    label: str
    kind: str
    detail: str = ""
    description: str = ""
    holds: int | None = None


@dataclass
class Labeler:
    """Turns keycodes into Actions for one OS layout and one set of binds."""
    layout: str
    binds: dict[tuple[int, str], str]
    names: list[str] = field(default_factory=list)

    def action(self, code: str) -> Action:
        call = _CALL.match(code)
        if call:
            fn, arg = call.groups()
            layer = re.fullmatch(r"LT(\d+)", fn)
            if layer:
                return self._layer("LT", int(layer.group(1)), self.action(arg))
            if fn in _LAYER_VERBS and arg.isdigit():
                return self._layer(fn, int(arg), None)
            if fn == "LT" and "," in arg:
                n, tap = (part.strip() for part in arg.split(",", 1))
                return self._layer("LT", int(n), self.action(tap))
            if fn == "OSM":
                mods = sorted({m for name, m in _OSM_MODS.items() if name in arg},
                              key=_MOD_ORDER.index)
                return Action("+".join(mods) or "Mod", "mod", "one-shot")
            if fn.endswith("_T") and fn[:-2] in _WRAPPERS:
                tap = self.action(arg)
                held = _mods_text(_WRAPPERS[fn[:-2]])
                return Action(tap.label, tap.kind, f"hold {held}", tap.description)
            mods, inner = set(), code
            while (m := _CALL.match(inner)) and m.group(1) in _WRAPPERS:
                mods |= _WRAPPERS[m.group(1)]
                inner = m.group(2)
            if mods and not _CALL.match(inner):
                return self._chord(frozenset(mods), _basic(inner))
            return Action(code, "empty")
        if code.lower().startswith("0x"):
            return self._numeric(int(code, 16))
        macro = re.fullmatch(r"M(\d+)", code)
        if macro:
            return Action(f"Macro {macro.group(1)}", "edit")
        return self._chord(frozenset(), _basic(code))

    def _numeric(self, value: int) -> Action:
        basic = _HID.get(value & 0xFF)
        if value > 0x1FFF or basic is None:
            return Action(f"0x{value:04x}", "empty")
        right = bool(value & 0x1000)
        mods = {CTRL: value & 0x100, SHIFT: value & 0x200,
                (ALTGR if right else ALT): value & 0x400, SUPER: value & 0x800}
        return self._chord(frozenset(m for m, on in mods.items() if on), basic)

    def _layer(self, fn: str, layer: int, tap: Action | None) -> Action:
        name = self.names[layer] if layer < len(self.names) else f"Layer {layer}"
        verb = _LAYER_VERBS[fn]
        if tap is None:
            return Action(name, "layer", verb, holds=layer)
        return Action(tap.label, "layer", f"{verb}: {name}", holds=layer)

    def _plain(self, basic: str) -> tuple[str, str]:
        if basic in _FIXED:
            return _FIXED[basic]
        symbol = _LAYOUTS[self.layout]["plain"].get(basic)
        if symbol:
            return symbol, "alpha" if symbol.isalpha() else "sym"
        if re.fullmatch(r"F\d+", basic):
            return basic, "fn"
        if re.fullmatch(r"\d", basic):
            return basic, "num"
        if re.fullmatch(r"[A-Z]", basic):
            return basic, "alpha"
        return basic.replace("_", " ").title(), "edit"

    def _chord(self, mods: frozenset[str], basic: str) -> Action:
        label, kind = self._plain(basic)
        if not mods:
            bind = self.binds.get((0, basic)) if kind == "app" else None
            return Action(shorten(bind), kind, label, bind) if bind else Action(label, kind)
        chord = f"{_mods_text(mods)}+{label}"
        tables = _LAYOUTS[self.layout]
        typed = (tables["shift"].get(basic) if mods == {SHIFT}
                 else tables["altgr"].get(basic) if mods == {ALTGR} else None)
        if typed:
            return Action(typed, "alpha" if typed.isalpha() else "sym", chord)
        if mods == {SHIFT} and kind == "alpha":
            return Action(label, "alpha", chord)
        bind = self.binds.get((sum(_HYPR_MASK[m] for m in mods), basic))
        if bind:
            return Action(shorten(bind), _bind_kind(bind), chord, bind)
        if chord in _APP_CHORDS:
            friendly, friendly_kind = _APP_CHORDS[chord]
            return Action(friendly, friendly_kind, chord)
        return Action(chord, "wm" if SUPER in mods else "nav" if kind == "nav" else "edit")


def _basic(code: str) -> str:
    name = code[3:] if code.startswith("KC_") else code
    return _ALIASES.get(name, name)


# Which kinds make a layer what it is, and the name that follows.
_ROLE_OF_KIND = {"wm": "win", "app": "win", "nav": "nav", "sym": "sym", "num": "num",
                 "fn": "num", "mouse": "mouse", "alpha": "alpha", "edit": "edit"}
_ROLE_NAMES = {"win": "Win", "nav": "Nav", "sym": "Sym", "num": "Num", "mouse": "Mouse",
               "alpha": "Alpha", "edit": "Edit"}


def _role(actions: list[Action]) -> str:
    roles = Counter(_ROLE_OF_KIND[a.kind] for a in actions if a.kind in _ROLE_OF_KIND)
    return roles.most_common(1)[0][0] if roles else "edit"


def _layout_id(layout: str | None) -> str:
    return layout if layout in _LAYOUTS else "us"


def interpret(raw_layers: list, binds: list, layout: str | None = None,
              names: list[str] | None = None) -> dict[str, Any]:
    """The cheat sheet for `layout[layer][row][col]` keycodes: geometry, and
    per non-empty layer its name, role, what holds it and every key that does
    something. `binds` is `hyprctl binds -j`; `layout` the xkb layout."""
    layout_id = _layout_id(layout)
    index = _bind_index(binds)
    rows = len(raw_layers[0]) if raw_layers else 0
    cols = max((len(row) for row in raw_layers[0]), default=0) if rows else 0
    geometry = _geometry(rows, cols)

    def keys_of(layer: list, labeler: Labeler) -> list[tuple[int, int, Action]]:
        return [(r, c, labeler.action(str(code)))
                for r, row in enumerate(layer) for c, code in enumerate(row)
                if code != -1 and str(code) not in SKIPPED and (r, c) in geometry]

    # Names come from what each layer holds, and layer keys are labelled
    # with names: a first pass finds the roles, the second labels.
    draft = [keys_of(layer, Labeler(layout_id, index)) for layer in raw_layers]
    roles = ["base" if i == 0 else _role([a for _, _, a in keys])
             for i, keys in enumerate(draft)]
    final_names = []
    for i, role in enumerate(roles):
        name = names[i] if names and i < len(names) and names[i] else (
            "Base" if i == 0 else _ROLE_NAMES.get(role, f"Layer {i}"))
        if name in final_names:
            name = f"{name} {i}"
        final_names.append(name)
    labeler = Labeler(layout_id, index, final_names)
    layers = [keys_of(layer, labeler) for layer in raw_layers]

    # A layer is held by its key's tap legend (Space), or by where a plain
    # layer key sits (left thumb). The base layer's holders win.
    holders: dict[int, str] = {}
    for keys in layers:
        for r, c, action in keys:
            if action.holds is not None and action.holds not in holders:
                holders[action.holds] = (_where(geometry[r, c])
                                         if action.label == final_names[action.holds]
                                         else action.label)

    result_layers = []
    for i, keys in enumerate(layers):
        if not keys:
            continue
        result_layers.append({
            "index": i, "name": final_names[i], "role": roles[i],
            "held_by": None if i == 0 else holders.get(i),
            "keys": [_key_json(r, c, a) for r, c, a in keys],
        })
    used = {(k["row"], k["col"]) for layer in result_layers for k in layer["keys"]}
    return {
        "layout": layout_id,
        "geometry": [{"row": r, "col": c, "x": g[0], "y": g[1], "w": g[2], "h": g[3], "r": g[4]}
                     for (r, c), g in sorted(geometry.items()) if (r, c) in used],
        "layers": result_layers,
    }


def _key_json(row: int, col: int, action: Action) -> dict[str, Any]:
    key: dict[str, Any] = {"row": row, "col": col, "label": action.label,
                           "detail": action.detail, "kind": action.kind}
    if action.holds is not None:
        key["holds"] = action.holds
    if action.description and action.description != action.label:
        key["description"] = action.description
    return key


# ------------------------------------------------------------------ file

def read_vil(path: str) -> tuple[list, os.stat_result]:
    """The `layout` array of a `.vil`, checked to be layers of rows of
    keycodes. Raises KeymapError."""
    try:
        # Checked before opening: opening a FIFO would block the thread.
        info = os.stat(path)
        if not stat.S_ISREG(info.st_mode):
            raise KeymapError(f"{path} is not a regular file")
        if info.st_size > MAX_BYTES:
            raise KeymapError(f"{path} is larger than {MAX_BYTES // 1024} KiB")
        with open(path, "rb") as handle:
            data = json.loads(handle.read(MAX_BYTES + 1))
    except FileNotFoundError:
        raise KeymapError(f"{path} does not exist") from None
    except OSError as exc:
        raise KeymapError(f"cannot read {path}: {exc.strerror or exc}") from None
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise KeymapError(f"{path} is not valid JSON") from None
    layout = data.get("layout") if isinstance(data, dict) else None
    if not (isinstance(layout, list) and layout
            and all(isinstance(layer, list) and layer for layer in layout)
            and all(isinstance(row, list) for layer in layout for row in layer)):
        raise KeymapError(f"{path} has no Vial layout")
    return layout, info


def load_keymap(path: str, binds: list, layout: str | None = None,
                names: list[str] | None = None) -> dict[str, Any]:
    """`interpret` for the `.vil` at `path`, plus where it came from and the
    local day it was last written. Raises KeymapError."""
    raw, info = read_vil(path)
    generated = datetime.date.fromtimestamp(info.st_mtime).isoformat()
    return {"source": path, "generated": generated, **interpret(raw, binds, layout, names)}


class KeymapCache:
    """The last interpretation, reused while the file, the binds and the
    layout are unchanged. Safe to call from worker threads."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._key: tuple | None = None
        self._binds: list | None = None
        self._result: dict[str, Any] | None = None

    def get(self, path: str, binds: list, layout: str | None) -> dict[str, Any]:
        try:
            info = os.stat(path)
        except OSError:
            info = None
        key = (path, info and info.st_mtime_ns, info and info.st_size, layout)
        with self._lock:
            if key == self._key and binds is self._binds and self._result is not None:
                return self._result
        result = load_keymap(path, binds, layout)
        with self._lock:
            self._key, self._binds, self._result = key, binds, result
        return result
