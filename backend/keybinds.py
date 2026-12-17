"""Hyprland's live binds, read from `hyprctl binds -j`, and what pressing one means.

Every bind counts: a press of any of them is a keyboard cause for whatever
Hyprland does next. Nothing is inferred from a description except the two
binds no dispatcher can identify: the launcher menus and the cheatsheet.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
from enum import Enum

from evdev import ecodes as e


class BindKind(Enum):
    NAV = "nav"                # every bind
    LAUNCH = "launch"          # an exec dispatcher: starts or focuses a program
    PANEL = "panel"            # a launcher menu
    CHEATSHEET = "cheatsheet"  # the keybindings cheatsheet


PANEL_DESCRIPTIONS = frozenset({"Omarchy menu", "Apps", "Apps menu"})
CHEATSHEET_DESCRIPTIONS = frozenset({"Keybindings"})
_EXEC_DISPATCHERS = frozenset({"exec", "execr", "exec_cmd"})

# Hyprland names keys by xkb keysym; evdev by KEY_* constant. Most agree once
# upper-cased; these do not.
_KEY_ALIASES = {"RETURN": "ENTER", "ESCAPE": "ESC", "PERIOD": "DOT", "PRINT": "SYSRQ"}
_KEY_CODES: dict[str, int] = {}
for _name, _code in e.ecodes.items():
    if _name.startswith("KEY_"):
        _KEY_CODES.setdefault(_name[4:], _code)
for _alias, _name in _KEY_ALIASES.items():
    _KEY_CODES[_alias] = _KEY_CODES[_name]

# X keycodes, which `code:N` binds report, are evdev codes plus 8.
_XKB_KEYCODE_OFFSET = 8

_NONE: frozenset[BindKind] = frozenset()


def _dispatcher(raw: str) -> str:
    """`HL.Dispatcher(exec_cmd)` -> `exec_cmd`; a classic name is itself."""
    if raw.startswith("HL.Dispatcher(") and raw.endswith(")"):
        return raw[len("HL.Dispatcher("):-1]
    return raw


def _evdev_code(bind: dict) -> int | None:
    key = str(bind.get("key") or "").upper()
    if key:
        return _KEY_CODES.get(key)
    keycode = bind.get("keycode")
    if isinstance(keycode, int) and keycode > _XKB_KEYCODE_OFFSET:
        return keycode - _XKB_KEYCODE_OFFSET
    return None


def _kinds(bind: dict) -> frozenset[BindKind]:
    description = str(bind.get("description") or "")
    if description in PANEL_DESCRIPTIONS:
        return frozenset({BindKind.NAV, BindKind.PANEL})
    if description in CHEATSHEET_DESCRIPTIONS:
        return frozenset({BindKind.NAV, BindKind.CHEATSHEET})
    if _dispatcher(str(bind.get("dispatcher") or "")) in _EXEC_DISPATCHERS:
        return frozenset({BindKind.NAV, BindKind.LAUNCH})
    return frozenset({BindKind.NAV})


class BindMatcher:
    """Maps (Hyprland modmask, evdev key code) to the kinds of bind on it."""

    def __init__(self, table: dict[tuple[int, int], frozenset[BindKind]] | None = None):
        self._table = table or {}

    @classmethod
    def from_binds(cls, binds: list) -> BindMatcher:
        """Builds from the decoded `hyprctl binds -j` list. Mouse binds,
        submap binds and keys with no evdev code are left out."""
        table: dict[tuple[int, int], frozenset[BindKind]] = {}
        for bind in binds:
            if not isinstance(bind, dict) or bind.get("mouse") or bind.get("submap"):
                continue
            code = _evdev_code(bind)
            modmask = bind.get("modmask")
            if code is None or not isinstance(modmask, int):
                continue
            table[(modmask, code)] = table.get((modmask, code), _NONE) | _kinds(bind)
        return cls(table)

    def __len__(self) -> int:
        return len(self._table)

    def classify(self, code: int, modmask: int) -> frozenset[BindKind]:
        return self._table.get((modmask, code), _NONE)


# A local IPC round-trip that normally answers in milliseconds. Bounded
# anyway: a wedged hyprctl must not hold up a config reload forever.
HYPRCTL_TIMEOUT_S = 5.0


async def fetch_binds(signature: str | None = None,
                      timeout_s: float = HYPRCTL_TIMEOUT_S) -> list:
    """Runs `hyprctl binds -j` against the Hyprland instance `signature`
    (default: the environment's) and returns the decoded bind list. Raises
    OSError if hyprctl is missing or fails, TimeoutError if it hangs.

    hyprctl reports a bad instance signature on stdout and exits 4; parsed
    leniently that is "no binds", which would silently stop every keyboard
    attribution. So the exit code and the JSON shape are both checked."""
    env = dict(os.environ)
    if signature:
        env["HYPRLAND_INSTANCE_SIGNATURE"] = signature
    proc = await asyncio.create_subprocess_exec(
        "hyprctl", "binds", "-j", env=env,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout_s)
    except TimeoutError:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        await proc.wait()
        raise
    text = stdout.decode("utf-8", errors="replace")
    if proc.returncode != 0:
        raise OSError(
            f"hyprctl binds -j exited {proc.returncode}: {text.strip()[:120]!r}")
    try:
        binds = json.loads(text)
    except json.JSONDecodeError as exc:
        raise OSError(
            f"hyprctl binds -j returned non-JSON output: {text.strip()[:120]!r}"
        ) from exc
    if not isinstance(binds, list):
        raise OSError(
            f"hyprctl binds -j returned {type(binds).__name__}, expected a list")
    return binds
