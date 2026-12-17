"""Read-only hyprctl queries: binds and the keyboard layout."""

import asyncio
import json
import os

import hyprctl
import pytest


class _FakeProc:
    """Stands in for the hyprctl subprocess."""

    def __init__(self, stdout: bytes, returncode: int = 0):
        self._stdout = stdout
        self.returncode = returncode

    async def communicate(self):
        return self._stdout, b""


def _hyprctl(monkeypatch, stdout: bytes, returncode: int = 0):
    seen = {}

    async def fake_exec(*args, **kwargs):
        seen["args"] = args
        seen.update(kwargs.get("env") or {})
        return _FakeProc(stdout, returncode)
    monkeypatch.setattr(hyprctl.asyncio, "create_subprocess_exec", fake_exec)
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
        asyncio.run(hyprctl.fetch_binds())


def test_fetch_binds_returns_the_decoded_list(monkeypatch):
    seen = _hyprctl(monkeypatch, json.dumps([{"key": "LEFT"}]).encode())
    assert asyncio.run(hyprctl.fetch_binds()) == [{"key": "LEFT"}]
    assert seen["args"] == ("hyprctl", "binds", "-j")


def test_queries_target_the_given_hyprland_instance(monkeypatch):
    seen = _hyprctl(monkeypatch, b"[]")
    monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "stale")
    asyncio.run(hyprctl.fetch_binds(signature="live"))
    assert seen["HYPRLAND_INSTANCE_SIGNATURE"] == "live"
    assert os.environ["HYPRLAND_INSTANCE_SIGNATURE"] == "stale"


def _keyboards(*keyboards):
    return json.dumps({"mice": [], "keyboards": list(keyboards)}).encode()


@pytest.mark.parametrize("stdout, expected", [
    (_keyboards({"name": "power-button", "layout": "us", "main": False},
                {"name": "dh747-w-corne", "layout": "latam", "main": True}), "latam"),
    (_keyboards({"name": "laptop", "layout": "us,ru", "active_layout_index": 1,
                 "main": True}), "ru"),
    (_keyboards({"name": "laptop", "layout": "de", "main": False}), "de"),
    (_keyboards(), None),
    (_keyboards({"name": "laptop", "layout": "", "main": True}), None),
    (b"[]", None),
])
def test_keyboard_layout_is_the_main_keyboards_active_layout(monkeypatch, stdout, expected):
    seen = _hyprctl(monkeypatch, stdout)
    assert asyncio.run(hyprctl.keyboard_layout()) == expected
    assert seen["args"] == ("hyprctl", "devices", "-j")


def test_keyboard_layout_is_unknown_when_hyprctl_fails(monkeypatch):
    _hyprctl(monkeypatch, b"", returncode=4)
    assert asyncio.run(hyprctl.keyboard_layout()) is None
