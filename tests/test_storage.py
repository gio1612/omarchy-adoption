"""Daily counts in, the protocol's stats, history and records out."""

import os
import sqlite3
import threading
import time
from datetime import date, timedelta

import pytest
import storage as mod
from storage import Batch, Storage, StorageClosed
from wpm import TypingBurst

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")
TODAY = date.today()


def day(days_ago: int = 0) -> str:
    return (TODAY - timedelta(days=days_ago)).isoformat()


def noon(days_ago: int = 0) -> float:
    return time.mktime((TODAY - timedelta(days=days_ago)).timetuple()) + 12 * 3600


@pytest.fixture
def store(tmp_path):
    s = Storage(str(tmp_path / "t.db"))
    yield s
    s.close()


def write(store, *entries, bursts=(), keys=None, key_day=None):
    """entries: (metric, days_ago, amount); bursts: (days_ago, keys, ms)."""
    batch = Batch()
    for metric, days_ago, amount in entries:
        batch.count(metric, day(days_ago), amount)
    for days_ago, keystrokes, ms in bursts:
        batch.add_burst(TypingBurst(noon(days_ago), ms, keystrokes))
    if keys:
        batch.add_key_counts(key_day or day(), keys)
    return store.write(batch)


# ------------------------------------------------------------------ stats

def test_an_empty_database_has_no_data(store):
    stats = store.stats("week")
    assert stats["has_data"] is False
    assert stats["since"] == day()
    assert stats["nav"] == {"keyboard": 0, "mouse": 0, "unattributed": 0,
                            "keyboard_pct": None, "prev_keyboard_pct": None}
    assert stats["launch"]["keybind_pct"] is None
    assert stats["cheatsheet"] == {"count": 0, "prev_count": None}
    assert stats["typing"] == {"wpm_avg": None, "wpm_last": None, "bursts": 0,
                               "keystrokes": 0, "prev_wpm_avg": None}


def test_the_keyboard_share_weighs_mouse_navigation_and_leaves_out_unattributed(store):
    store.set_mouse_weight(1.5)
    write(store, ("nav_keyboard", 0, 30), ("nav_mouse", 0, 10), ("nav_unattributed", 0, 7))
    nav = store.stats("today")["nav"]
    assert nav["keyboard_pct"] == 66.7   # 30 / (30 + 10 * 1.5)
    assert nav["unattributed"] == 7


def test_the_launch_share_is_not_weighted(store):
    store.set_mouse_weight(3.0)
    write(store, ("launch_keybind", 0, 3), ("launch_panel", 0, 1))
    assert store.stats("today")["launch"]["keybind_pct"] == 75.0


def test_wpm_average_is_weighted_by_keystrokes_not_by_burst(store):
    # 10 characters in 2 s (60 WPM) and 100 in 60 s (20 WPM): 110 in 62 s.
    write(store, bursts=[(0, 11, 2000), (0, 101, 60000)])
    typing = store.stats("today")["typing"]
    assert typing == {"wpm_avg": 21.3, "wpm_last": 20.0, "bursts": 2, "keystrokes": 112,
                      "prev_wpm_avg": None}


def test_wpm_last_shows_only_when_its_day_is_in_the_window(store):
    write(store, bursts=[(1, 51, 10000)])
    assert store.stats("today")["typing"]["wpm_last"] is None
    assert store.stats("week")["typing"]["wpm_last"] == 60.0
    assert store.stats("all")["typing"]["wpm_last"] == 60.0


def test_each_window_covers_its_days(store):
    for days_ago, n in ((0, 1), (6, 10), (7, 100), (29, 1000), (30, 10000)):
        write(store, ("cheatsheet", days_ago, n))
    counts = {w: store.stats(w)["cheatsheet"]["count"] for w in ("today", "week", "month", "all")}
    assert counts == {"today": 1, "week": 11, "month": 1111, "all": 11111}


def test_previous_period_figures(store):
    write(store, ("cheatsheet", 0, 2), ("cheatsheet", 8, 5), ("nav_keyboard", 0, 1),
          bursts=[(9, 51, 10000)])
    week = store.stats("week")
    assert week["cheatsheet"]["prev_count"] == 5
    assert week["typing"]["prev_wpm_avg"] == 60.0
    assert week["nav"]["prev_keyboard_pct"] is None   # before since
    assert store.stats("today")["cheatsheet"]["prev_count"] is None  # nothing yesterday
    assert store.stats("all")["cheatsheet"]["prev_count"] is None


def test_navigation_from_before_the_model_started_is_hidden(store):
    write(store, ("nav_keyboard", 3, 50), ("launch_panel", 3, 9), ("cheatsheet", 3, 1),
          ("nav_keyboard", 0, 4))
    stats = store.stats("week")
    assert (stats["nav"]["keyboard"], stats["launch"]["panel"]) == (4, 0)
    assert stats["cheatsheet"]["count"] == 1


# -------------------------------------------------------------- history

def test_history_has_one_entry_per_day_and_null_navigation_before_since(store):
    write(store, ("nav_keyboard", 0, 3), ("nav_mouse", 0, 1), ("cheatsheet", 2, 4),
          ("nav_keyboard", 2, 9), bursts=[(2, 51, 10000)])
    history = store.history(3)
    assert (history["days"], history["since"], history["mouse_weight"]) == (3, day(), 1.0)
    assert [entry["day"] for entry in history["series"]] == [day(2), day(1), day()]
    old, empty, now = history["series"]
    assert old == {"day": day(2), "cheatsheet": 4, "bursts": 1, "wpm_avg": 60.0,
                   "nav_keyboard": None, "nav_mouse": None, "nav_unattributed": None,
                   "launch_keybind": None, "launch_panel": None, "nav_keyboard_pct": None}
    assert empty["wpm_avg"] is None and empty["bursts"] == 0
    assert (now["nav_keyboard"], now["nav_mouse"], now["nav_keyboard_pct"]) == (3, 1, 75.0)


# -------------------------------------------------------------- records

def test_records_are_absent_until_a_day_qualifies(store):
    write(store, ("nav_keyboard", 0, 19), ("launch_keybind", 0, 4), bursts=[(0, 49, 1000)])
    assert store.records() == {}


def test_a_short_burst_is_never_the_fastest(store):
    """13 keys in 300 ms once made a 174.7 WPM record."""
    write(store, bursts=[(0, 13, 300), (0, 51, 10000)])
    assert store.records()["fastest_burst_wpm"] == {"value": 60.0, "day": day()}


def test_records_honor_mouse_weight_and_keep_the_first_day_of_a_tie(store):
    store.set_mouse_weight(2.0)
    write(store, ("nav_keyboard", 0, 30), ("nav_mouse", 0, 10),
          ("nav_keyboard", 1, 20), ("nav_mouse", 1, 0),
          ("launch_keybind", 0, 5), ("launch_keybind", 1, 4), ("launch_panel", 1, 4))
    # Yesterday's navigation is from before the model started: not a record.
    records = store.records()
    assert records["best_keyboard_day"] == {"value": 60.0, "day": day()}
    assert records["best_keybind_launch_day"] == {"value": 100.0, "day": day()}


def test_the_fastest_burst_keeps_its_first_day(store):
    write(store, bursts=[(3, 51, 10000), (1, 51, 10000)])
    assert store.records()["fastest_burst_wpm"] == {"value": 60.0, "day": day(3)}


# ---------------------------------------------------------------- writes

def test_a_batch_of_key_counts_alone_changes_no_stats(store):
    assert write(store, keys={("Corne", 30, 0): 1}) is False
    assert write(store, ("cheatsheet", 0, 1)) is True
    assert store.key_heatmap("today")["total"] == 1


def test_counts_add_up_and_the_best_burst_is_kept(store):
    write(store, bursts=[(0, 51, 10000)])
    write(store, bursts=[(0, 51, 20000)])
    stats = store.stats("today")["typing"]
    assert (stats["bursts"], stats["keystrokes"], stats["wpm_avg"]) == (2, 102, 40.0)
    assert store.records()["fastest_burst_wpm"]["value"] == 60.0


def test_settings_persist(tmp_path):
    first = Storage(str(tmp_path / "t.db"))
    assert (first.mouse_weight(), first.logging_enabled()) == (1.0, False)
    first.set_mouse_weight(2.5)
    first.set_logging_enabled(True)
    first.close()
    again = Storage(str(tmp_path / "t.db"))
    assert (again.mouse_weight(), again.logging_enabled()) == (2.5, True)
    again.close()


def test_every_call_after_close_raises_storage_closed(store):
    """sqlite's own error used to escape the client handler and crash-loop
    the service."""
    store.close()
    store.close()
    for call in (lambda: store.stats("today"), store.records, lambda: store.history(7),
                 lambda: store.key_heatmap("today"), store.mouse_weight,
                 store.logging_enabled, lambda: store.write(Batch())):
        with pytest.raises(StorageClosed):
            call()


# ------------------------------------------------------------ key counts

CORNE, LAPTOP = "DH747 W Corne", "AT Translated Set 2 keyboard"
KEY_A, KEY_Q, ALTGR = 30, 16, 8


def test_key_heatmap_accumulates(store):
    write(store, keys={(CORNE, KEY_A, 0): 3, (CORNE, KEY_Q, ALTGR): 1, (LAPTOP, KEY_A, 0): 2})
    write(store, keys={(CORNE, KEY_A, 0): 5})
    heatmap = store.key_heatmap("today")
    assert heatmap == {
        "window": "today", "device": None,
        "devices": [{"name": CORNE, "count": 9}, {"name": LAPTOP, "count": 2}],
        "keys": [{"code": KEY_A, "mods": 0, "count": 10},
                 {"code": KEY_Q, "mods": ALTGR, "count": 1}],
        "total": 11}


def test_key_heatmap_filters_by_device_but_lists_every_device(store):
    write(store, keys={(CORNE, KEY_Q, ALTGR): 5, (LAPTOP, KEY_A, 0): 2})
    laptop = store.key_heatmap("today", LAPTOP)
    assert (laptop["device"], laptop["total"]) == (LAPTOP, 2)
    assert [d["name"] for d in laptop["devices"]] == [CORNE, LAPTOP]
    assert store.key_heatmap("today", "No Such Keyboard")["total"] == 0


def test_key_heatmap_windows(store):
    for days_ago, count in ((0, 1), (3, 10), (20, 100), (60, 1000)):
        write(store, keys={(CORNE, KEY_A, 0): count}, key_day=day(days_ago))
    assert {w: store.key_heatmap(w)["total"] for w in ("today", "week", "month", "all")} \
        == {"today": 1, "week": 11, "month": 111, "all": 1111}


# ------------------------------------------------------------- migration

@pytest.fixture
def utc(monkeypatch):
    """The v1 fixture's days are UTC days."""
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def v1_database(path) -> str:
    conn = sqlite3.connect(path)
    with open(os.path.join(FIXTURES, "tracker_v1.sql"), encoding="utf-8") as fh:
        conn.executescript(fh.read())
    conn.close()
    return str(path)


def dump(path) -> dict:
    conn = sqlite3.connect(path)
    try:
        return {
            "version": conn.execute("PRAGMA user_version").fetchone()[0],
            "tables": sorted(r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'")),
            "counts": {(d, m): v for d, m, v in conn.execute("SELECT * FROM daily_counts")},
            "keys": conn.execute("SELECT * FROM key_counts ORDER BY 1, 2, 3, 4").fetchall(),
            "meta": dict(conn.execute("SELECT key, value FROM meta")),
        }
    finally:
        conn.close()


def test_a_v1_database_migrates_to_daily_counts(tmp_path, utc):
    path = v1_database(tmp_path / "t.db")
    Storage(path).close()
    db = dump(path)

    assert db["version"] == 2
    assert db["tables"] == ["daily_counts", "key_counts", "meta"]
    assert db["counts"] == {
        # Retention had pruned this day's raw rows: counts only, no timing.
        ("2026-08-01", "typing_bursts"): 3, ("2026-08-01", "typing_keystrokes"): 100,
        ("2026-08-01", "cheatsheet"): 1, ("2026-08-01", "v1_nav_keyboard"): 7,
        ("2026-08-01", "v1_nav_mouse"): 3, ("2026-08-01", "v1_launch_keybind"): 1,
        ("2026-12-10", "typing_bursts"): 3, ("2026-12-10", "typing_keystrokes"): 193,
        ("2026-12-10", "typing_intervals"): 190, ("2026-12-10", "typing_ms"): 55300,
        # 59 characters in 15 s; the 13-key burst v1 rated 312 WPM is too short.
        ("2026-12-10", "typing_wpm_max"): 47.2,
        ("2026-12-10", "cheatsheet"): 2, ("2026-12-10", "v1_nav_keyboard"): 30,
        ("2026-12-10", "v1_nav_mouse"): 10, ("2026-12-10", "v1_launch_keybind"): 4,
        ("2026-12-10", "v1_launch_panel"): 1,
        ("2026-12-11", "typing_bursts"): 2, ("2026-12-11", "typing_keystrokes"): 60,
        ("2026-12-11", "typing_intervals"): 58, ("2026-12-11", "typing_ms"): 12300,
        ("2026-12-11", "typing_wpm_max"): 54.0,
        ("2026-12-11", "v1_nav_keyboard"): 5, ("2026-12-11", "v1_nav_mouse"): 20,
        ("2026-12-11", "v1_launch_keybind"): 6, ("2026-12-11", "v1_launch_panel"): 2,
    }
    assert db["keys"] == [("2026-12-10", "Corne", 30, 0, 412), ("2026-12-10", "Corne", 37, 16, 9),
                          ("2026-12-11", "Laptop", 30, 1, 3)]
    assert db["meta"] == {"mouse_weight": "1.5", "logging_enabled": "1",
                          "nav_model_since": date.today().isoformat(),
                          "last_burst_day": "2026-12-11", "last_burst_wpm": "54.0"}


def test_migrated_history_keeps_typing_and_hides_old_navigation(tmp_path, utc):
    store = Storage(v1_database(tmp_path / "t.db"))
    stats, records = store.stats("all"), store.records()
    store.close()
    assert stats["typing"]["bursts"] == 8
    assert stats["typing"]["wpm_avg"] == 44.0   # 248 characters in 67.6 s
    assert stats["cheatsheet"]["count"] == 3
    assert (stats["nav"]["keyboard"], stats["launch"]["keybind"]) == (0, 0)
    assert records == {"fastest_burst_wpm": {"value": 54.0, "day": "2026-12-11"}}


def test_migration_is_safe_to_repeat(tmp_path, utc):
    path = v1_database(tmp_path / "t.db")
    Storage(path).close()
    once = dump(path)
    conn = sqlite3.connect(path, isolation_level=None)
    assert mod.migrate(conn) == 0
    conn.close()
    Storage(path).close()
    assert dump(path) == once


def test_a_failed_migration_leaves_the_v1_database_untouched(tmp_path, utc, monkeypatch):
    path = v1_database(tmp_path / "t.db")
    before = sqlite3.connect(path).execute("SELECT COUNT(*) FROM typing_bursts").fetchone()

    to_v2 = mod.MIGRATIONS[2]

    def half_done(conn):
        to_v2(conn)
        raise RuntimeError("power cut")
    monkeypatch.setitem(mod.MIGRATIONS, 2, half_done)
    with pytest.raises(RuntimeError):
        Storage(path)
    conn = sqlite3.connect(path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM typing_bursts").fetchone() == before
    conn.close()

    monkeypatch.undo()
    Storage(path).close()
    assert dump(path)["version"] == 2


def test_two_processes_opening_a_v1_database_at_once_migrate_it_once(tmp_path, utc):
    """setup.sh's self-test opens the database while the service starts."""
    path = v1_database(tmp_path / "t.db")
    reference = v1_database(tmp_path / "ref.db")
    Storage(reference).close()
    errors = []

    def open_and_close():
        try:
            Storage(path).close()
        except Exception as exc:  # noqa: BLE001 -- collected for the assert
            errors.append(exc)
    threads = [threading.Thread(target=open_and_close) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert dump(path) == dump(reference)


def test_a_new_database_starts_at_the_current_schema(tmp_path):
    Storage(str(tmp_path / "t.db")).close()
    db = dump(str(tmp_path / "t.db"))
    assert (db["version"], db["tables"]) == (2, ["daily_counts", "key_counts", "meta"])
    assert db["meta"] == {"nav_model_since": date.today().isoformat()}
