"""The daemon through its public seams: requests in, events in, pushes out."""

import asyncio
import json
import time

import daemon as mod
import pytest
from evdev_reader import DeviceInfo
from events import (
    BindPressed,
    BurstClosed,
    ConfigReloaded,
    FocusChanged,
    PointerMoved,
    WindowOpened,
)
from keybinds import BindKind
from protocol import parse_line
from storage import Batch, day_key
from wpm import TypingBurst

NAV = frozenset({BindKind.NAV})


@pytest.fixture
def tracker(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    (tmp_path / "run").mkdir(parents=True, exist_ok=True)

    async def layout(signature=None):   # hyprctl stands in for the real one
        return "latam"
    monkeypatch.setattr(mod, "keyboard_layout", layout)
    return mod.Daemon(db_path=str(tmp_path / "tracker.db"))


class FakeWriter:
    """Records what the daemon pushes to one client."""

    def __init__(self):
        self.lines = []

    def write(self, payload):
        self.lines += [json.loads(chunk) for chunk in payload.decode().splitlines() if chunk]

    async def drain(self):
        return None

    def close(self):
        pass

    def pushed(self):
        return [m["state"] for m in self.lines if m.get("type") == "event"]


def connect(tracker) -> mod.Client:
    client = mod.Client(FakeWriter())
    tracker.clients[client.writer] = client
    return client


def request(tracker, command, client=None, **params):
    client = client or mod.Client(FakeWriter())
    message = {"v": 2, "id": 1, "command": command, **params}
    return asyncio.run(tracker.handle_request(message, client))


def result(tracker, command, **params):
    reply = request(tracker, command, **params)
    assert reply["ok"], reply
    return reply["result"]


# --------------------------------------------------------------- protocol

def test_hello_reports_version_and_protocol(tracker):
    assert result(tracker, "hello") == {"protocol": mod.PROTOCOL_VERSION,
                                        "daemon_version": mod.DAEMON_VERSION}


def test_unknown_command_is_an_error_not_a_crash(tracker):
    assert request(tracker, "nope")["error"]["code"] == "unknown_command"


def test_stats_accepts_every_window_and_rejects_others(tracker):
    for window in ("today", "week", "month", "all"):
        assert result(tracker, "stats", window=window)["window"] == window
    assert request(tracker, "stats", window="banana")["error"]["code"] == "invalid_value"


def test_malformed_line_is_ignored():
    assert parse_line("not json") is None
    assert parse_line("") is None
    assert parse_line("[1,2,3]") is None


@pytest.mark.parametrize("value", ["abc", 99])
def test_set_mouse_weight_rejects_bad_values(tracker, value):
    assert request(tracker, "set_mouse_weight", value=value)["error"]["code"] == "invalid_value"


def test_a_handler_bug_costs_one_request(tracker, monkeypatch):
    def boom(window):
        raise ValueError("bug")
    monkeypatch.setattr(tracker.storage, "stats", boom)
    reply = request(tracker, "stats")
    assert reply["error"]["code"] == "internal_error"
    assert result(tracker, "hello")["protocol"] == mod.PROTOCOL_VERSION


# ------------------------------------------------------------- key heatmap

def seed_keys(tracker, counts):
    batch = Batch()
    batch.add_key_counts(day_key(time.time()), counts)
    tracker.storage.write(batch)


def test_key_heatmap_names_keys_and_carries_the_modifier_table(tracker):
    seed_keys(tracker, {("DH747 W Corne", 16, 8): 4, ("DH747 W Corne", 30, 0): 2,
                        ("Laptop", 30, 1): 1})

    heatmap = result(tracker, "key_heatmap", window="week")
    assert heatmap["window"] == "week"
    assert heatmap["mod_bits"] == {"shift": 1, "ctrl": 2, "alt": 4, "altgr": 8, "super": 16}
    assert heatmap["layout"] == "latam"
    assert heatmap["keys"] == [
        {"code": 16, "mods": 8, "count": 4, "name": "KEY_Q"},
        {"code": 30, "mods": 0, "count": 2, "name": "KEY_A"},
        {"code": 30, "mods": 1, "count": 1, "name": "KEY_A"},
    ]
    assert heatmap["total"] == 7

    heatmap = result(tracker, "key_heatmap", device="Laptop")
    assert (heatmap["window"], heatmap["device"], heatmap["total"]) == ("all", "Laptop", 1)
    assert len(heatmap["devices"]) == 2


def test_key_heatmap_lists_plugged_in_keyboards_not_yet_typed_on(tracker):
    seed_keys(tracker, {("Keychron K3 Pro Keyboard", 30, 0): 3})
    tracker.evdev_source.attach("/dev/input/event5", DeviceInfo("Keychron K3 Pro Keyboard", True))
    tracker.evdev_source.attach("/dev/input/event9", DeviceInfo("DH747 W Corne", True))
    tracker.evdev_source.attach("/dev/input/event2", DeviceInfo("Power Button", False))

    assert result(tracker, "key_heatmap")["devices"] == [
        {"name": "Keychron K3 Pro Keyboard", "count": 3},
        {"name": "DH747 W Corne", "count": 0},
    ]


def test_key_heatmap_does_not_change_the_pushed_stats_window(tracker):
    client = connect(tracker)

    async def scenario():
        await tracker.handle_request({"id": 1, "command": "stats", "window": "week"}, client)
        await tracker.handle_request({"id": 2, "command": "key_heatmap"}, client)
        await tracker.push_stats()
    asyncio.run(scenario())
    assert client.writer.pushed()[-1]["window"] == "week"


# ----------------------------------------------------------------- audit log

def test_get_log_returns_only_the_newest_slice(tracker):
    tracker.audit.set_enabled(True)
    for i in range(400):
        tracker.audit.add(f"line-{i}")
    log = result(tracker, "get_log")
    assert (log["total"], len(log["lines"]), log["lines"][-1]) == (400, 120, "line-399")
    assert request(tracker, "get_log", limit=10_000)["error"]["code"] == "invalid_value"


def test_a_string_false_does_not_turn_logging_on(tracker):
    assert request(tracker, "set_logging", enabled="false")["error"]["code"] == "invalid_value"
    assert result(tracker, "get_log")["logging_enabled"] is False


def test_logging_toggle_reaches_the_input_reader_and_persists(tracker, tmp_path):
    result(tracker, "set_logging", enabled=True)
    tracker.evdev_source.attach("/dev/input/event3", DeviceInfo("Mouse", False))
    assert result(tracker, "get_log")["lines"] == ["device:/dev/input/event3 name='Mouse'"]
    assert mod.Daemon(db_path=str(tmp_path / "tracker.db")).audit.enabled is True

    result(tracker, "set_logging", enabled=False)
    assert result(tracker, "get_log") == {"logging_enabled": False, "total": 0, "lines": []}


# ------------------------------------------------------------- pushed stats

def test_push_uses_each_clients_own_window(tracker):
    today, week = connect(tracker), connect(tracker)

    async def scenario():
        await tracker.handle_request({"id": 1, "command": "stats", "window": "today"}, today)
        await tracker.handle_request({"id": 1, "command": "stats", "window": "week"}, week)
        await tracker.push_stats()
    asyncio.run(scenario())

    assert today.writer.pushed()[-1]["window"] == "today"
    assert week.writer.pushed()[-1]["window"] == "week"
    assert "input_health" in week.writer.pushed()[-1]


def test_push_with_no_clients_is_a_noop(tracker):
    asyncio.run(tracker.push_stats())


def test_stats_reports_input_health(tracker):
    health = result(tracker, "stats")["input_health"]
    assert health == {"readable": 0, "blocked": 0, "total": 0, "keyboards": 0}


# ------------------------------------------------------------------- events

def test_a_bind_caused_focus_change_is_stored_as_keyboard_navigation(tracker):
    client = connect(tracker)
    t = time.monotonic() - 60   # events read a minute ago, settled by now
    tracker.handle_event(BindPressed(t, NAV))
    tracker.handle_event(FocusChanged(t + 0.01))
    tracker.handle_event(PointerMoved(t + 10))
    tracker.handle_event(FocusChanged(t + 10.1))
    tracker.handle_event(FocusChanged(t + 20))   # no cause
    asyncio.run(tracker.flush())

    nav = client.writer.pushed()[-1]["nav"]
    assert (nav["keyboard"], nav["mouse"], nav["unattributed"]) == (1, 1, 1)


def test_a_launch_bind_that_opens_a_window_is_a_keybind_launch(tracker):
    tracker.handle_event(BindPressed(5.0, frozenset({BindKind.NAV, BindKind.LAUNCH})))
    tracker.handle_event(WindowOpened(5.5))
    tracker.handle_event(FocusChanged(5.5))
    asyncio.run(tracker.flush())
    stats = result(tracker, "stats")
    assert (stats["launch"]["keybind"], stats["launch"]["panel"]) == (1, 0)
    assert stats["nav"]["keyboard"] == 0


def test_a_closed_typing_burst_is_counted(tracker):
    tracker.handle_event(BurstClosed(TypingBurst(time.time(), 10000, 51)))
    asyncio.run(tracker.flush())
    typing = result(tracker, "stats")["typing"]
    assert (typing["bursts"], typing["wpm_avg"], typing["wpm_last"]) == (1, 60.0, 60.0)


def test_the_cheatsheet_bind_is_counted(tracker):
    tracker.handle_event(BindPressed(1.0, frozenset({BindKind.NAV, BindKind.CHEATSHEET})))
    asyncio.run(tracker.flush())
    assert result(tracker, "stats")["cheatsheet"]["count"] == 1


# -------------------------------------------------------------------- binds

_GOOD = [{"modmask": 64, "key": "left", "keycode": 0, "dispatcher": "movefocus",
          "description": "", "mouse": False, "submap": ""}]


def _answers(monkeypatch, *answers):
    """hyprctl's successive answers: a bind list, or an exception to raise."""
    pending = list(answers)

    async def fetch(signature=None, timeout_s=5.0):
        answer = pending.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer
    monkeypatch.setattr(mod, "fetch_binds", fetch)
    monkeypatch.setattr(mod, "BIND_RETRY_DELAYS_S", (0.0,) * (len(answers) - 1))
    return pending


def test_load_binds_installs_what_hyprland_reports(tracker, monkeypatch):
    _answers(monkeypatch, _GOOD)
    asyncio.run(tracker.load_binds())
    assert len(tracker.evdev_source.binds) == 1


@pytest.mark.parametrize("bad", [[], OSError("hyprctl binds -j exited 4")])
def test_an_unusable_answer_never_replaces_loaded_binds(tracker, monkeypatch, bad):
    """`hyprctl reload` can be answered mid-reload with zero binds."""
    _answers(monkeypatch, _GOOD)
    asyncio.run(tracker.load_binds())
    _answers(monkeypatch, bad, bad)
    asyncio.run(tracker.load_binds())
    assert len(tracker.evdev_source.binds) == 1


def test_an_empty_answer_at_login_is_retried(tracker, monkeypatch):
    """The daemon reaches socket2 before Hyprland has parsed its binds."""
    pending = _answers(monkeypatch, [], OSError("not yet"), _GOOD)
    asyncio.run(tracker.load_binds())
    assert len(tracker.evdev_source.binds) == 1
    assert pending == []


def test_a_config_reload_loads_binds_in_the_background(tracker, monkeypatch):
    _answers(monkeypatch, _GOOD)

    async def scenario():
        tracker.handle_event(ConfigReloaded())
        for _ in range(5):
            await asyncio.sleep(0)
    asyncio.run(scenario())
    assert len(tracker.evdev_source.binds) == 1


# ------------------------------------------------------------------ shutdown

def test_request_after_storage_close_returns_an_error(tracker):
    """A request racing shutdown gets an answer, not a crash-loop."""
    tracker.storage.close()
    for command in ("stats", "records", "history", "key_heatmap"):
        assert request(tracker, command)["error"]["code"] == "shutting_down"


def test_storage_close_is_idempotent(tracker):
    tracker.storage.close()
    tracker.storage.close()
    assert tracker.storage.closed is True
