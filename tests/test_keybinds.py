"""Which presses are Hyprland binds, and of what kind, from `hyprctl binds -j`."""


import pytest
from evdev import ecodes as e
from keybinds import BindKind, BindMatcher

NAV = {BindKind.NAV}
SUPER, SHIFT, ALT = 64, 1, 8


def bind(key="LEFT", modmask=SUPER, dispatcher="HL.Dispatcher(focus)", description="",
         keycode=0, **extra):
    return {"modmask": modmask, "key": key, "keycode": keycode, "dispatcher": dispatcher,
            "description": description, "mouse": False, "submap": "", **extra}


def classify(binds, code, modmask=SUPER):
    return BindMatcher.from_binds(binds).classify(code, modmask)


def test_any_bind_is_a_navigation_cause_on_its_own_chord_only():
    binds = [bind("LEFT")]
    assert classify(binds, e.KEY_LEFT) == NAV
    assert classify(binds, e.KEY_LEFT, SUPER | SHIFT) == set()
    assert classify(binds, e.KEY_RIGHT) == set()


@pytest.mark.parametrize("dispatcher, description, expected", [
    ("HL.Dispatcher(exec_cmd)", "Browser", {BindKind.LAUNCH}),
    ("exec", "", {BindKind.LAUNCH}),
    # A lua closure (Omarchy's Terminal bind) says nothing about what it does.
    ("function: 0x561780a3dc20", "Terminal", set()),
    ("HL.Dispatcher(global)", "Omarchy menu", {BindKind.PANEL}),
    ("HL.Dispatcher(global)", "Apps", {BindKind.PANEL}),
    ("HL.Dispatcher(exec_cmd)", "Keybindings", {BindKind.CHEATSHEET}),
    ("HL.Dispatcher(workspace)", "Switch to workspace 3", set()),
])
def test_bind_kinds(dispatcher, description, expected):
    binds = [bind("SPACE", dispatcher=dispatcher, description=description)]
    assert classify(binds, e.KEY_SPACE) == NAV | expected


def test_binds_sharing_a_chord_merge_their_kinds():
    binds = [bind("K", dispatcher="exec"), bind("K", description="Keybindings")]
    assert classify(binds, e.KEY_K) == {BindKind.NAV, BindKind.LAUNCH, BindKind.CHEATSHEET}


@pytest.mark.parametrize("key, code", [
    ("RETURN", e.KEY_ENTER), ("Home", e.KEY_HOME), ("Delete", e.KEY_DELETE),
    ("PERIOD", e.KEY_DOT), ("PRINT", e.KEY_SYSRQ), ("3", e.KEY_3), ("ESCAPE", e.KEY_ESC),
])
def test_hyprland_key_names_map_to_evdev_codes(key, code):
    assert classify([bind(key)], code) == NAV


def test_a_code_bind_uses_its_x_keycode():
    """`code:61` binds report key "" and the X keycode, evdev code + 8."""
    binds = [bind("", keycode=61, modmask=SUPER | ALT)]
    assert classify(binds, e.KEY_SLASH, SUPER | ALT) == NAV


def test_mouse_submap_and_unmappable_binds_are_left_out():
    matcher = BindMatcher.from_binds([
        bind("mouse:272", mouse=True),
        bind("LEFT", submap="resize"),
        bind("switch:on:Lid Switch", modmask=0),
        "not a bind",
        bind("RIGHT", modmask=None),
    ])
    assert len(matcher) == 0
