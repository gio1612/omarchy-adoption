"""Who caused what Hyprland did: keyboard, mouse, or neither.

Navigation is an effect: the focused window, workspace, special workspace or
monitor changed (hypr_ipc.FocusTracker decides that). Its cause is the most
recent input within CAUSE_WINDOW_S before it: a bind press is the keyboard,
a click, wheel tick, touch or pointer motion is the mouse, nothing is
unattributed. Focus changes that come with a window opening or closing are
not navigation.

An app launch is an opened window. Its cause is the most recent arm: an exec
bind press within KEYBIND_LAUNCH_S, or a launcher-menu bind within PANEL_LAUNCH_S
(the menu stays open while the user picks). An exec bind whose only effect is
a focus change (launch-or-focus of a running app) is a launch too.

Only timestamps are held here, in memory.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from events import (
    BindPressed,
    FocusChanged,
    PointerMoved,
    WindowClosed,
    WindowOpened,
)
from keybinds import BindKind

CAUSE_WINDOW_S = 0.4
# One user action makes Hyprland emit several events within a millisecond
# or two; changes this close together are one episode.
EPISODE_BURST_S = 0.08
KEYBIND_LAUNCH_S = 3.0
PANEL_LAUNCH_S = 12.0


def _within(since: float | None, at: float, window: float) -> bool:
    return since is not None and 0 <= at - since <= window


@dataclass
class _Episode:
    at: float
    outcome: str
    launch: bool
    with_window: bool


class NavAttribution:
    """Feed it events with `observe`; `drain` returns the outcomes settled
    so far as metric names (nav_keyboard, launch_panel, ...)."""

    def __init__(self) -> None:
        self._bind_at: float | None = None
        self._bind_kinds: frozenset[BindKind] = frozenset()
        self._pointer_at: float | None = None
        self._keybind_arm: float | None = None
        self._panel_arm: float | None = None
        self._window_at: float | None = None
        self._episode: _Episode | None = None
        self._outcomes: list[str] = []

    def observe(self, event) -> None:
        handler = _OBSERVERS.get(type(event))
        if handler is not None:
            handler(self, event)

    def drain(self, now: float) -> list[str]:
        self._settle(now)
        outcomes, self._outcomes = self._outcomes, []
        return outcomes

    def _settle(self, now: float) -> None:
        episode = self._episode
        if episode is None or now - episode.at <= EPISODE_BURST_S:
            return
        self._episode = None
        if episode.with_window:
            return
        self._outcomes.append(episode.outcome)
        if episode.launch and self._keybind_arm is not None:
            self._keybind_arm = None
            self._outcomes.append("launch_keybind")

    def _bind(self, event: BindPressed) -> None:
        self._bind_at, self._bind_kinds = event.at, event.kinds
        if BindKind.PANEL in event.kinds:
            self._panel_arm = event.at
        elif BindKind.LAUNCH in event.kinds:
            self._keybind_arm = event.at

    def _pointer(self, event: PointerMoved) -> None:
        self._pointer_at = event.at

    def _focus(self, event: FocusChanged) -> None:
        episode = self._episode
        if episode is not None and event.at - episode.at <= EPISODE_BURST_S:
            return
        self._settle(event.at)
        keyboard = _within(self._bind_at, event.at, CAUSE_WINDOW_S)
        mouse = _within(self._pointer_at, event.at, CAUSE_WINDOW_S)
        if keyboard and mouse:
            keyboard = self._bind_at >= self._pointer_at
            mouse = not keyboard
        outcome = ("nav_keyboard" if keyboard
                   else "nav_mouse" if mouse else "nav_unattributed")
        self._episode = _Episode(
            event.at, outcome,
            launch=keyboard and BindKind.LAUNCH in self._bind_kinds,
            with_window=_within(self._window_at, event.at, EPISODE_BURST_S))

    def _window(self, at: float) -> None:
        self._window_at = at
        if self._episode is not None and at - self._episode.at <= EPISODE_BURST_S:
            self._episode.with_window = True

    def _opened(self, event: WindowOpened) -> None:
        self._window(event.at)
        keybind = _within(self._keybind_arm, event.at, KEYBIND_LAUNCH_S)
        panel = _within(self._panel_arm, event.at, PANEL_LAUNCH_S)
        if keybind and panel:
            keybind = self._keybind_arm >= self._panel_arm
            panel = not keybind
        if keybind:
            self._keybind_arm = None
            self._outcomes.append("launch_keybind")
        elif panel:
            self._panel_arm = None
            self._outcomes.append("launch_panel")

    def _closed(self, event: WindowClosed) -> None:
        self._window(event.at)


_OBSERVERS: dict[type, Callable[[NavAttribution, object], None]] = {
    BindPressed: NavAttribution._bind,
    PointerMoved: NavAttribution._pointer,
    FocusChanged: NavAttribution._focus,
    WindowOpened: NavAttribution._opened,
    WindowClosed: NavAttribution._closed,
}
