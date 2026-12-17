"""Navigation episodes and app launches, attributed to their cause."""

import pytest
from events import BindPressed, FocusChanged, PointerMoved, WindowClosed, WindowOpened
from keybinds import BindKind
from nav_attrib import NavAttribution

NAV = frozenset({BindKind.NAV})
LAUNCH = frozenset({BindKind.NAV, BindKind.LAUNCH})
PANEL = frozenset({BindKind.NAV, BindKind.PANEL})


def outcomes(*events, until=100.0):
    nav = NavAttribution()
    for event in events:
        nav.observe(event)
    return nav.drain(until)


def test_a_focus_change_shortly_after_a_bind_is_keyboard_navigation():
    assert outcomes(BindPressed(1.0, NAV), FocusChanged(1.05)) == ["nav_keyboard"]


def test_a_focus_change_shortly_after_pointer_input_is_mouse_navigation():
    assert outcomes(PointerMoved(1.0), FocusChanged(1.3)) == ["nav_mouse"]


def test_the_latest_cause_wins():
    assert outcomes(PointerMoved(1.0), BindPressed(1.1, NAV),
                    FocusChanged(1.2)) == ["nav_keyboard"]
    assert outcomes(BindPressed(1.0, NAV), PointerMoved(1.1),
                    FocusChanged(1.2)) == ["nav_mouse"]


@pytest.mark.parametrize("cause", [None, 0.5, 1.5])
def test_no_cause_within_the_window_is_unattributed(cause):
    """Too old, or after the change: neither caused it."""
    events = [] if cause is None else [BindPressed(cause, NAV)]
    assert outcomes(*events, FocusChanged(1.0)) == ["nav_unattributed"]


def test_one_action_is_one_episode():
    """Hyprland emits window, workspace and monitor changes within a ms."""
    assert outcomes(BindPressed(1.0, NAV), FocusChanged(1.01), FocusChanged(1.011),
                    FocusChanged(1.02)) == ["nav_keyboard"]


def test_an_episode_settles_only_after_its_burst():
    nav = NavAttribution()
    nav.observe(BindPressed(1.0, NAV))
    nav.observe(FocusChanged(1.01))
    assert nav.drain(1.02) == []
    assert nav.drain(1.2) == ["nav_keyboard"]


@pytest.mark.parametrize("window_event", [WindowOpened, WindowClosed])
def test_focus_that_follows_a_window_opening_or_closing_is_not_navigation(window_event):
    assert outcomes(PointerMoved(1.0), window_event(1.1), FocusChanged(1.1)) == []
    assert outcomes(PointerMoved(1.0), FocusChanged(1.1), window_event(1.101)) == []


def test_a_window_opened_after_a_launch_bind_is_a_keybind_launch():
    assert outcomes(BindPressed(1.0, LAUNCH), WindowOpened(2.5),
                    FocusChanged(2.5)) == ["launch_keybind"]


def test_a_window_opened_after_a_non_launch_bind_is_not_a_launch():
    assert outcomes(BindPressed(1.0, NAV), WindowOpened(2.5),
                    FocusChanged(2.5)) == []


def test_a_window_opened_after_the_launcher_menu_is_a_panel_launch():
    """The menu stays open while the user picks."""
    assert outcomes(BindPressed(1.0, PANEL), WindowOpened(10.0)) == ["launch_panel"]


def test_the_later_arm_decides_the_launch_method():
    assert outcomes(BindPressed(1.0, PANEL), BindPressed(2.0, LAUNCH),
                    WindowOpened(2.5)) == ["launch_keybind"]
    assert outcomes(BindPressed(1.0, LAUNCH), BindPressed(2.0, PANEL),
                    WindowOpened(2.5)) == ["launch_panel"]


def test_an_arm_launches_one_window_only():
    assert outcomes(BindPressed(1.0, LAUNCH), WindowOpened(1.5),
                    WindowOpened(2.0)) == ["launch_keybind"]


def test_a_window_with_no_recent_arm_is_not_a_launch():
    assert outcomes(BindPressed(1.0, NAV), WindowOpened(5.0),
                    BindPressed(10.0, PANEL), WindowOpened(30.0)) == []


def test_a_launch_bind_that_only_focuses_a_running_app_is_a_launch():
    """Launch-or-focus: the app was open, so Hyprland only moves focus."""
    assert outcomes(BindPressed(1.0, LAUNCH), FocusChanged(1.2)) == [
        "nav_keyboard", "launch_keybind"]


def test_a_launch_that_opened_a_window_is_not_counted_twice():
    assert outcomes(BindPressed(1.0, LAUNCH), WindowOpened(1.1), FocusChanged(1.1),
                    FocusChanged(1.5), until=1.4) == ["launch_keybind"]
