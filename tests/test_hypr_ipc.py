"""Hyprland's event socket: finding it, and which of its lines are navigation."""

import asyncio
import os

import pytest
from events import ConfigReloaded, FocusChanged, WindowClosed, WindowOpened
from hypr_ipc import FocusTracker, HyprSocketClient, _newest_live_signature, socket2_path


def _make_sig(base, name, has_socket=True):
    sig_dir = os.path.join(base, "hypr", name)
    os.makedirs(sig_dir, exist_ok=True)
    if has_socket:
        open(os.path.join(sig_dir, ".socket2.sock"), "a").close()
    return sig_dir


# ------------------------------------------------------------- the socket

def test_newest_live_signature_prefers_most_recent_socket(tmp_path):
    os.utime(os.path.join(_make_sig(tmp_path, "old_sig"), ".socket2.sock"), (1000, 1000))
    os.utime(os.path.join(_make_sig(tmp_path, "new_sig"), ".socket2.sock"), (2000, 2000))
    _make_sig(tmp_path, "empty_sig", has_socket=False)
    assert _newest_live_signature(str(tmp_path)) == "new_sig"


def test_newest_live_signature_with_nothing_to_find(tmp_path):
    assert _newest_live_signature(str(tmp_path)) is None
    assert _newest_live_signature(str(tmp_path / "no-such-dir")) is None


def test_socket2_path_uses_the_named_instance(tmp_path, monkeypatch):
    monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)
    _make_sig(tmp_path, "direct")
    assert socket2_path(str(tmp_path), "direct") == os.path.join(
        str(tmp_path), "hypr", "direct", ".socket2.sock")
    assert socket2_path(str(tmp_path), "ghost").endswith("direct/.socket2.sock")


def test_socket2_path_returns_none_when_nothing_is_live(tmp_path, monkeypatch):
    monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)
    assert socket2_path(str(tmp_path)) is None
    assert socket2_path(str(tmp_path), "ghost") is None


def test_socket2_path_rediscovers_when_the_env_signature_is_stale(tmp_path, monkeypatch):
    monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "before_restart")
    _make_sig(tmp_path, "after_restart")
    assert socket2_path(str(tmp_path)) == os.path.join(
        str(tmp_path), "hypr", "after_restart", ".socket2.sock")


def test_client_reads_the_live_instance_without_touching_environ(tmp_path, monkeypatch):
    monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    sig_dir = _make_sig(tmp_path, "live", has_socket=False)
    received = []

    async def hyprland(reader, writer):
        writer.write(b"activewindowv2>>a\nopenwindow>>b,1,kitty,title\n")
        await writer.drain()

    def sink(event):
        received.append(event)
        if isinstance(event, WindowOpened):
            client.stop()

    async def scenario():
        server = await asyncio.start_unix_server(
            hyprland, path=os.path.join(sig_dir, ".socket2.sock"))
        await asyncio.wait_for(client.run(), 5)
        server.close()

    client = HyprSocketClient(sink)
    asyncio.run(scenario())
    assert client.signature == "live"
    assert [type(event) for event in received] == [ConfigReloaded, WindowOpened]
    assert "HYPRLAND_INSTANCE_SIGNATURE" not in os.environ


# ------------------------------------------------------- what is navigation

def feed(*lines):
    tracker = FocusTracker()
    return [type(event).__name__ if event else None
            for event in (tracker.feed(line, float(i)) for i, line in enumerate(lines))]


def test_the_first_value_of_each_field_is_learned_not_reported():
    assert feed("activewindowv2>>a", "workspacev2>>1,1", "focusedmonv2>>eDP-1,1",
                "activespecialv2>>,,eDP-1") == [None] * 4


@pytest.mark.parametrize("change", [
    "activewindowv2>>b", "workspacev2>>2,2", "focusedmonv2>>HDMI-A-1,2",
    "activespecialv2>>-98,special:scratchpad,eDP-1",
])
def test_a_change_of_focus_workspace_monitor_or_special_is_navigation(change):
    start = ["activewindowv2>>a", "workspacev2>>1,1", "focusedmonv2>>eDP-1,1"]
    assert feed(*start, change)[-1] == "FocusChanged"


def test_a_retitle_of_the_focused_window_is_not_navigation():
    """Hyprland re-emits activewindow with the same address on every title."""
    assert feed("activewindowv2>>a", "activewindowv2>>b", "windowtitlev2>>b,x",
                "activewindow>>kitty,x", "activewindowv2>>b") == [
        None, "FocusChanged", None, None, None]


def test_a_special_workspace_toggles_per_monitor():
    assert feed("activespecialv2>>-98,special:scratchpad,eDP-1",
                "activespecialv2>>-98,special:scratchpad,HDMI-A-1",
                "activespecialv2>>,,eDP-1",
                "activespecialv2>>,,eDP-1") == [
        "FocusChanged", "FocusChanged", "FocusChanged", None]


def test_windows_and_config_reloads_are_reported_as_such():
    tracker = FocusTracker()
    assert tracker.feed("openwindow>>a,1,kitty,title", 1.0) == WindowOpened(1.0)
    assert tracker.feed("closewindow>>a", 2.0) == WindowClosed(2.0)
    assert tracker.feed("configreloaded>>", 3.0) == ConfigReloaded()


@pytest.mark.parametrize("line", ["openlayer>>launcher", "closelayer>>launcher",
                                  "workspace>>2", "activewindow>>kitty,title", "garbage"])
def test_layers_v1_twins_and_noise_are_ignored(line):
    assert FocusTracker().feed(line, 1.0) is None


def test_a_focus_change_carries_its_time():
    tracker = FocusTracker()
    tracker.feed("activewindowv2>>a", 1.0)
    assert tracker.feed("activewindowv2>>b", 2.5) == FocusChanged(2.5)
