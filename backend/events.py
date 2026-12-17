"""What the input reader and the Hyprland client report to the daemon.

Each is a small record; the daemon dispatches on its type. `at` is
time.monotonic() when the event was read, the clock attribution runs on.
"""

from __future__ import annotations

from dataclasses import dataclass

from keybinds import BindKind
from wpm import TypingBurst


@dataclass(frozen=True, slots=True)
class BindPressed:
    """A keydown that matched a Hyprland bind."""
    at: float
    kinds: frozenset[BindKind]


@dataclass(frozen=True, slots=True)
class PointerMoved:
    """A click, wheel tick, touch or pointer motion. A possible cause of what
    Hyprland does next, never counted on its own."""
    at: float


@dataclass(frozen=True, slots=True)
class BurstClosed:
    burst: TypingBurst


@dataclass(frozen=True, slots=True)
class FocusChanged:
    """The focused window, workspace, special workspace or monitor changed."""
    at: float


@dataclass(frozen=True, slots=True)
class WindowOpened:
    at: float


@dataclass(frozen=True, slots=True)
class WindowClosed:
    at: float


@dataclass(frozen=True, slots=True)
class ConfigReloaded:
    """Hyprland (re)loaded its config, or the client (re)connected."""


InputEvent = BindPressed | PointerMoved | BurstClosed
HyprEvent = FocusChanged | WindowOpened | WindowClosed | ConfigReloaded
