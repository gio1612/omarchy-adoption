"""Daemon socket-protocol and lifecycle tests.

Covers the two failures that made the service unusable in practice:
a request landing after storage closed took the whole daemon down, and
pushed stats always carried "today" no matter what window a client asked
for. Both are regression-tested here.
"""

import asyncio
import contextlib
import json

import daemon as mod
import pytest
from protocol import parse_line


@pytest.fixture
def tracker(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    (tmp_path / "run").mkdir(parents=True, exist_ok=True)
    return mod.Daemon(db_path=str(tmp_path / "tracker.db"))


class FakeWriter:
    """Minimal asyncio.StreamWriter stand-in that records written lines."""

    def __init__(self):
        self.lines = []
        self.closed = False

    def write(self, payload):
        for chunk in payload.decode("utf-8").splitlines():
            if chunk:
                self.lines.append(json.loads(chunk))

    async def drain(self):
        return None

    def close(self):
        self.closed = True

    def messages(self, kind):
        return [m for m in self.lines if m.get("type") == kind]


async def _request(tracker, writer, command, **fields):
    client = tracker.clients.get(writer)
    if client is None:
        client = mod._Client(writer)
        tracker.clients[writer] = client
    message = {"v": 1, "id": len(writer.lines) + 1, "command": command}
    message.update(fields)
    await tracker._process_message(message, client)
    return writer.lines[-1]


# --------------------------------------------------------------- protocol

def test_hello_reports_version_and_protocol(tracker):
    writer = FakeWriter()
    reply = asyncio.run(_request(tracker, writer, "hello"))
    assert reply["ok"] is True
    assert reply["result"]["daemon_version"] == mod.DAEMON_VERSION
    assert reply["result"]["protocol"] == 1


def test_unknown_command_is_an_error_not_a_crash(tracker):
    writer = FakeWriter()
    reply = asyncio.run(_request(tracker, writer, "nope"))
    assert reply["ok"] is False
    assert reply["error"]["code"] == "unknown_command"


def test_stats_accepts_every_window_and_rejects_others(tracker):
    writer = FakeWriter()

    async def scenario():
        for window in ("today", "week", "month", "all"):
            reply = await _request(tracker, writer, "stats", window=window)
            assert reply["result"]["window"] == window
        reply = await _request(tracker, writer, "stats", window="banana")
        assert reply["error"]["code"] == "invalid_value"

    asyncio.run(scenario())


def test_malformed_line_is_ignored(tracker):
    assert parse_line("not json") is None
    assert parse_line("") is None
    assert parse_line("[1,2,3]") is None


def test_set_mouse_weight_rejects_non_numeric_without_dying(tracker):
    writer = FakeWriter()
    reply = asyncio.run(_request(tracker, writer, "set_mouse_weight", value="abc"))
    assert reply["ok"] is False
    assert reply["error"]["code"] == "invalid_value"


def test_set_mouse_weight_rejects_out_of_range(tracker):
    writer = FakeWriter()
    reply = asyncio.run(_request(tracker, writer, "set_mouse_weight", value=99))
    assert reply["error"]["code"] == "invalid_value"


# ------------------------------------------------------------- key heatmap

def test_key_heatmap_names_keys_and_carries_the_modifier_table(tracker):
    tracker.storage.queue_key_counts({("DH747 W Corne", 16, 8): 4,
                                      ("DH747 W Corne", 30, 0): 2,
                                      ("Laptop", 30, 1): 1})
    tracker.storage.flush()
    writer = FakeWriter()

    reply = asyncio.run(_request(tracker, writer, "key_heatmap", window="week"))
    result = reply["result"]
    assert reply["ok"] is True
    assert result["window"] == "week"
    assert result["mod_bits"] == {"shift": 1, "ctrl": 2, "alt": 4, "altgr": 8, "super": 16}
    assert result["keys"] == [
        {"code": 16, "mods": 8, "count": 4, "name": "KEY_Q"},
        {"code": 30, "mods": 0, "count": 2, "name": "KEY_A"},
        {"code": 30, "mods": 1, "count": 1, "name": "KEY_A"},
    ]
    assert result["total"] == 7

    reply = asyncio.run(_request(tracker, writer, "key_heatmap", device="Laptop"))
    assert reply["result"]["window"] == "all"
    assert reply["result"]["device"] == "Laptop"
    assert reply["result"]["total"] == 1
    assert len(reply["result"]["devices"]) == 2


def test_key_heatmap_lists_plugged_in_keyboards_not_yet_typed_on(tracker):
    tracker.storage.queue_key_counts({("Keychron K3 Pro Keyboard", 30, 0): 3})
    tracker.storage.flush()
    source = tracker.evdev_source
    source._keyboards.update({"/dev/input/event5", "/dev/input/event9"})
    source._device_labels.update({"/dev/input/event5": "Keychron K3 Pro Keyboard",
                                  "/dev/input/event9": "DH747 W Corne"})
    writer = FakeWriter()

    reply = asyncio.run(_request(tracker, writer, "key_heatmap"))

    assert reply["result"]["devices"] == [
        {"name": "Keychron K3 Pro Keyboard", "count": 3},
        {"name": "DH747 W Corne", "count": 0},
    ]
    assert reply["result"]["total"] == 3


def test_key_heatmap_does_not_change_the_pushed_stats_window(tracker):
    writer = FakeWriter()

    async def scenario():
        await _request(tracker, writer, "stats", window="week")
        await _request(tracker, writer, "key_heatmap", window="all")
        await tracker._push_stats_update()

    asyncio.run(scenario())
    assert writer.messages("event")[-1]["state"]["window"] == "week"


def test_key_heatmap_rejects_a_non_string_device(tracker):
    writer = FakeWriter()
    reply = asyncio.run(_request(tracker, writer, "key_heatmap", device=7))
    assert reply["ok"] is False
    assert reply["error"]["code"] == "invalid_value"


# ----------------------------------------------------- audit log windowing

def test_get_log_returns_only_the_newest_slice(tracker):
    tracker._log_enabled = True
    for i in range(400):
        tracker._on_audit_log(f"line-{i}")
    writer = FakeWriter()
    reply = asyncio.run(_request(tracker, writer, "get_log"))
    result = reply["result"]
    assert result["total"] == 400
    assert len(result["lines"]) == 120
    assert result["lines"][-1] == "line-399"


def test_get_log_limit_is_bounded(tracker):
    writer = FakeWriter()
    reply = asyncio.run(_request(tracker, writer, "get_log", limit=10_000))
    assert reply["error"]["code"] == "invalid_value"


def test_audit_ring_stays_bounded(tracker):
    for i in range(mod.AUDIT_LOG_LIMIT * 3):
        tracker._on_audit_log(f"line-{i}")
    assert len(tracker._log_ring) == mod.AUDIT_LOG_LIMIT


def test_a_string_false_does_not_turn_logging_on(tracker):
    writer = FakeWriter()
    reply = asyncio.run(_request(tracker, writer, "set_logging", enabled="false"))
    assert reply["error"]["code"] == "invalid_value"
    reply = asyncio.run(_request(tracker, writer, "get_log"))
    assert reply["result"]["logging_enabled"] is False


def test_disabling_logging_clears_the_ring(tracker):
    tracker._on_audit_log("something")
    writer = FakeWriter()
    asyncio.run(_request(tracker, writer, "set_logging", enabled=False))
    assert tracker._log_ring == []


# ------------------------------------------------------- pushed stats window

def test_push_uses_each_clients_own_window(tracker):
    """Regression: every push carried 'today', so a panel showing 'This week'
    was silently overwritten with today's numbers seconds after opening."""
    today_writer, week_writer = FakeWriter(), FakeWriter()

    async def scenario():
        await _request(tracker, today_writer, "stats", window="today")
        await _request(tracker, week_writer, "stats", window="week")
        await tracker._push_stats_update()

    asyncio.run(scenario())

    pushed_today = today_writer.messages("event")
    pushed_week = week_writer.messages("event")
    assert pushed_today and pushed_today[-1]["state"]["window"] == "today"
    assert pushed_week and pushed_week[-1]["state"]["window"] == "week"


def test_push_with_no_clients_is_a_noop(tracker):
    asyncio.run(tracker._push_stats_update())  # must not raise


# -------------------------------------------------- shutdown-race regression

def test_request_after_storage_close_returns_an_error(tracker):
    """Regression for `sqlite3.ProgrammingError: Cannot operate on a closed
    database`, which escaped the client handler and crash-looped the
    service on every shutdown that raced an in-flight request."""
    tracker.storage.close()
    writer = FakeWriter()
    for command in ("stats", "records", "history", "key_heatmap"):
        reply = asyncio.run(_request(tracker, writer, command))
        assert reply["ok"] is False
        assert reply["error"]["code"] == "shutting_down"


def test_storage_close_is_idempotent(tracker):
    tracker.storage.close()
    tracker.storage.close()
    assert tracker.storage.closed is True


# ------------------------------------------------------------- input access

def test_stats_reports_input_health(tracker):
    """Without the `input` group most /dev/input/event* nodes are EACCES and
    the daemon measures nothing while looking perfectly healthy. The counts
    ride along with every stats reply so the widget can say so."""
    writer = FakeWriter()
    reply = asyncio.run(_request(tracker, writer, "stats"))
    health = reply["result"]["input_health"]
    assert set(health) == {"readable", "blocked", "total", "keyboards"}
    assert all(isinstance(v, int) for v in health.values())


def test_pushed_stats_carry_input_health(tracker):
    writer = FakeWriter()

    async def scenario():
        await _request(tracker, writer, "stats", window="today")
        await tracker._push_stats_update()

    asyncio.run(scenario())
    pushed = writer.messages("event")[-1]
    assert "input_health" in pushed["state"]


# ---------------------------------------------------------------------------
# An empty keybind allowlist must never overwrite a good one
# ---------------------------------------------------------------------------

def _fake_fetch(monkeypatch, result=None, exc=None):
    """Replaces the hyprctl round-trip; counts how often it was called."""
    calls = []

    async def fetch(*args, **kwargs):
        calls.append(True)
        if exc is not None:
            raise exc
        return result
    monkeypatch.setattr(mod, "fetch_keybind_allowlists", fetch)
    return calls


def _cancel_retry(tracker):
    """Stops any scheduled background retry so a test does not leak it.
    Tolerates there being none, so an assertion below reports the real
    invariant instead of an AttributeError from cleanup."""
    tracker._stopping = True
    task = tracker._allowlist_retry_task
    if task is not None:
        task.cancel()


_GOOD = {"nav": {(64, "LEFT")}, "app_launch": {(64, "RETURN")},
         "panel_launch": {(64, "SPACE")}, "cheatsheet": {(64, "K")}}
_EMPTY = {"nav": set(), "app_launch": set(),
          "panel_launch": set(), "cheatsheet": set()}


def test_refresh_installs_a_good_allowlist(tracker, monkeypatch):
    _fake_fetch(monkeypatch, result=_GOOD)
    asyncio.run(tracker._refresh_allowlist())
    assert tracker.nav_matcher.bind_counts == {
        "nav": 1, "app_launch": 1, "panel_launch": 1, "cheatsheet": 1}


def test_empty_fetch_does_not_wipe_a_populated_allowlist(tracker, monkeypatch):
    """Regression: `hyprctl reload` (Omarchy's theme switcher issues one) can
    be answered mid-reload with zero binds. Installing that emptied every
    allowlist, so keyboard-nav attribution silently reported ~0% keyboard for
    the rest of the session."""
    _fake_fetch(monkeypatch, result=_GOOD)
    asyncio.run(tracker._refresh_allowlist())

    async def scenario():
        _fake_fetch(monkeypatch, result=_EMPTY)
        await tracker._refresh_allowlist()
        _cancel_retry(tracker)
    asyncio.run(scenario())

    assert tracker.nav_matcher.bind_count == 4
    assert tracker.nav_matcher.bind_counts["cheatsheet"] == 1


def test_failed_fetch_does_not_wipe_a_populated_allowlist(tracker, monkeypatch):
    _fake_fetch(monkeypatch, result=_GOOD)
    asyncio.run(tracker._refresh_allowlist())

    async def scenario():
        _fake_fetch(monkeypatch, exc=OSError("hyprctl binds -j exited 4"))
        await tracker._refresh_allowlist()
        _cancel_retry(tracker)
    asyncio.run(scenario())

    assert tracker.nav_matcher.bind_count == 4


def test_empty_fetch_at_startup_is_retried(tracker, monkeypatch):
    """The login race: the daemon reaches socket2 before Hyprland has parsed
    bindings.lua, so the first answer is legitimately empty. It must retry
    rather than run the whole session with nothing to match against."""
    monkeypatch.setattr(mod, "ALLOWLIST_RETRY_DELAYS_S", (0.0, 0.0, 0.0))
    answers = [_EMPTY, _EMPTY, _GOOD]

    async def fetch(*args, **kwargs):
        return answers.pop(0)
    monkeypatch.setattr(mod, "fetch_keybind_allowlists", fetch)

    async def scenario():
        await tracker._refresh_allowlist()
        assert tracker.nav_matcher.bind_count == 0   # nothing usable yet
        await tracker._allowlist_retry_task           # let the backoff run
    asyncio.run(scenario())

    assert tracker.nav_matcher.bind_count == 4
    assert answers == []


def test_retry_is_not_scheduled_twice_concurrently(tracker, monkeypatch):
    monkeypatch.setattr(mod, "ALLOWLIST_RETRY_DELAYS_S", (0.05,))
    _fake_fetch(monkeypatch, result=_EMPTY)

    async def scenario():
        await tracker._refresh_allowlist()
        first = tracker._allowlist_retry_task
        await tracker._refresh_allowlist()
        assert tracker._allowlist_retry_task is first
        tracker._stopping = True
        first.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await first
    asyncio.run(scenario())
