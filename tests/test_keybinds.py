"""Which presses are Hyprland binds, and of what kind, from `hyprctl binds -j`."""

import asyncio
import json
import os

import keybinds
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


# --------------------------------------------------------------- fetching

class _FakeProc:
    """Stands in for the `hyprctl binds -j` subprocess."""

    def __init__(self, stdout: bytes, returncode: int = 0):
        self._stdout = stdout
        self.returncode = returncode

    async def communicate(self):
        return self._stdout, b""


def _hyprctl(monkeypatch, stdout: bytes, returncode: int = 0):
    seen = {}

    async def fake_exec(*args, **kwargs):
        seen.update(kwargs.get("env") or {})
        return _FakeProc(stdout, returncode)
    monkeypatch.setattr(keybinds.asyncio, "create_subprocess_exec", fake_exec)
    return seen


@pytest.mark.parametrize("stdout, returncode, message", [
    # hyprctl prints its connection error on stdout and exits 4.
    (b"Couldn't connect to /run/user/1000/hypr/bogus/.socket.sock. (4)\n", 4, "exited 4"),
    (b"not json at all", 0, "non-JSON"),
    (b'{"not": "a list"}', 0, "expected a list"),
])
def test_a_failed_hyprctl_is_an_error_not_an_empty_bind_list(
        monkeypatch, stdout, returncode, message):
    _hyprctl(monkeypatch, stdout, returncode)
    with pytest.raises(OSError, match=message):
        asyncio.run(keybinds.fetch_binds())


def test_fetch_returns_the_decoded_list(monkeypatch):
    _hyprctl(monkeypatch, json.dumps([bind("LEFT")]).encode())
    assert len(BindMatcher.from_binds(asyncio.run(keybinds.fetch_binds()))) == 1
    _hyprctl(monkeypatch, b"[]")
    assert asyncio.run(keybinds.fetch_binds()) == []


def test_fetch_targets_the_given_hyprland_instance(monkeypatch):
    seen = _hyprctl(monkeypatch, b"[]")
    monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "stale")
    asyncio.run(keybinds.fetch_binds(signature="live"))
    assert seen["HYPRLAND_INSTANCE_SIGNATURE"] == "live"
    assert os.environ["HYPRLAND_INSTANCE_SIGNATURE"] == "stale"
