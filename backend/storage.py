"""SQLite storage: one number per (local day, metric), per-key press counts,
and a few settings.

Only derived aggregates are stored. `daily_counts` holds the metrics in
metrics.METRICS; `key_counts` holds a per-day count of presses per (keyboard,
key code, modifiers held). Nothing here records what was typed, in what
order, or when a key was pressed.

Navigation and launch counts made by the version-1 model are kept under a
`v1_` prefix (decision 4): stored, never read.
"""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from metrics import METRICS, burst_counts, split_pct, typing_wpm

DEFAULT_MOUSE_WEIGHT = 1.0
# A day needs this many attributed navigations before its keyboard share
# can be a record; otherwise a 2-event day tops the board by luck.
RECORD_MIN_NAV_DAY = 20
RECORD_MIN_LAUNCH_DAY = 5

_SPAN_DAYS = {"today": 1, "week": 7, "month": 30}


def day_key(wall_ts: float) -> str:
    """The local calendar day of a unix time, as 'YYYY-MM-DD'."""
    return datetime.fromtimestamp(wall_ts).astimezone().strftime("%Y-%m-%d")


def _today() -> date:
    return datetime.now().astimezone().date()


class StorageClosed(RuntimeError):
    """A read or write arrived after close(). The daemon answers it with a
    `shutting_down` error instead of letting sqlite's error crash it."""


@dataclass
class Batch:
    """What accumulated between two flushes. The daemon fills it on the
    event loop and hands it to `Storage.write` whole, so it needs no lock."""
    counts: dict[tuple[str, str], float] = field(default_factory=dict)
    keys: dict[tuple[str, str, int, int], int] = field(default_factory=dict)
    last_burst: tuple[str, float] | None = None

    def count(self, metric: str, day: str, amount: float = 1) -> None:
        key = (day, metric)
        if METRICS[metric].merge == "max":
            self.counts[key] = max(self.counts.get(key, amount), amount)
        else:
            self.counts[key] = self.counts.get(key, 0) + amount

    def add_burst(self, burst) -> None:
        day = day_key(burst.ended_at)
        for metric, amount in burst_counts(burst.keystroke_count, burst.duration_ms).items():
            self.count(metric, day, amount)
        if burst.wpm is not None:
            self.last_burst = (day, burst.wpm)

    def add_key_counts(self, day: str, counts: dict[tuple[str, int, int], int]) -> None:
        for (device, code, mods), count in counts.items():
            key = (day, device, code, mods)
            self.keys[key] = self.keys.get(key, 0) + count

    def __bool__(self) -> bool:
        return bool(self.counts or self.keys or self.last_burst)


# ------------------------------------------------------------- migrations

_V1_FOLD = (  # daily_rollup column -> metric
    ("typing_burst_count", "typing_bursts"),
    ("typing_keystroke_total", "typing_keystrokes"),
    ("cheatsheet_count", "cheatsheet"),
    ("nav_keyboard_count", "v1_nav_keyboard"),
    ("nav_mouse_count", "v1_nav_mouse"),
    ("app_launch_keybind_count", "v1_launch_keybind"),
    ("app_launch_panel_count", "v1_launch_panel"),
)
_V1_TABLES = ("typing_bursts", "nav_events", "cheatsheet_invocations",
              "app_launch_events", "daily_rollup")


def _to_v2(conn: sqlite3.Connection) -> None:
    """daily_counts replaces daily_rollup and every raw event table.

    Burst and keystroke counts come from the rollup, which outlived the raw
    rows the old 90-day retention deleted. Typing time and the per-day best
    burst need the raw bursts, so days already pruned have none. A fresh
    database runs this too and only creates the tables."""
    conn.execute("CREATE TABLE IF NOT EXISTS daily_counts (day TEXT NOT NULL, "
                 "metric TEXT NOT NULL, value REAL NOT NULL, "
                 "PRIMARY KEY (day, metric)) WITHOUT ROWID")
    conn.execute("CREATE TABLE IF NOT EXISTS key_counts (day TEXT NOT NULL, "
                 "device TEXT NOT NULL, code INTEGER NOT NULL, mods INTEGER NOT NULL, "
                 "count INTEGER NOT NULL, PRIMARY KEY (day, device, code, mods)) WITHOUT ROWID")
    conn.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    insert = "INSERT OR REPLACE INTO daily_counts(day, metric, value) "

    if "daily_rollup" in tables:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(daily_rollup)")}
        for column, metric in _V1_FOLD:
            if column in columns:
                conn.execute(f"{insert} SELECT day, ?, {column} FROM daily_rollup "
                             f"WHERE {column} > 0", (metric,))

    if "typing_bursts" in tables:
        conn.create_function("typing_wpm", 2, typing_wpm, deterministic=True)
        day = "date(ended_at, 'unixepoch', 'localtime')"
        for metric, expression, where in (
                ("typing_intervals", "SUM(keystroke_count - 1)", "1"),
                ("typing_ms", "SUM(duration_ms)", "1"),
                ("typing_wpm_max", "MAX(typing_wpm(keystroke_count - 1, duration_ms))",
                 "keystroke_count >= 50 AND duration_ms > 0")):
            conn.execute(f"{insert} SELECT {day}, ?, {expression} FROM typing_bursts "
                         f"WHERE {where} GROUP BY 1", (metric,))
        last = conn.execute("SELECT ended_at, typing_wpm(keystroke_count - 1, duration_ms) "
                            "FROM typing_bursts ORDER BY ended_at DESC, id DESC LIMIT 1").fetchone()
        if last is not None and last[1] is not None:
            conn.executemany("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (
                ("last_burst_day", day_key(last[0])), ("last_burst_wpm", str(last[1]))))

    conn.execute("INSERT OR IGNORE INTO meta(key, value) VALUES ('nav_model_since', ?)",
                 (_today().isoformat(),))
    conn.execute("DELETE FROM meta WHERE key IN "
                 "('schema_version', 'retention_days', 'last_prune_day')")
    for table in _V1_TABLES:
        conn.execute(f"DROP TABLE IF EXISTS {table}")


# Schema version -> the step that reaches it from the one before. A
# version-1 database never set user_version, so it reads 0 like a new one.
MIGRATIONS: dict[int, Callable[[sqlite3.Connection], None]] = {2: _to_v2}
SCHEMA_VERSION = max(MIGRATIONS)


def migrate(conn: sqlite3.Connection) -> int:
    """Brings the schema to SCHEMA_VERSION, one transaction per step, and
    returns how many steps ran. Safe to repeat: a step that fails rolls
    back whole, and a step that committed is never run again, even by a
    second process opening the database at the same moment (the version is
    read under the write lock)."""
    ran = 0
    for target in sorted(MIGRATIONS):
        conn.execute("BEGIN IMMEDIATE")
        try:
            if conn.execute("PRAGMA user_version").fetchone()[0] >= target:
                conn.execute("COMMIT")
                continue
            MIGRATIONS[target](conn)
            conn.execute(f"PRAGMA user_version = {target}")
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        ran += 1
    if ran:
        conn.execute("VACUUM")  # give back the dropped raw tables' pages
    return ran


BUSY_TIMEOUT_S = 2.0


def enable_wal(conn: sqlite3.Connection, timeout: float = BUSY_TIMEOUT_S) -> None:
    """Switches the database to WAL. The switch takes an exclusive lock and
    SQLite fails it at once, without its busy handler, while another process
    has the database open (setup.sh's self-test while the service starts),
    so it is retried until `timeout`."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            return
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc) or time.monotonic() >= deadline:
                raise
            time.sleep(0.02)


# ----------------------------------------------------------------- storage

class Storage:
    def __init__(self, db_path: str):
        # check_same_thread=False: the daemon runs every query on a worker
        # thread behind one lock, so sqlite sees more than one thread but
        # never concurrent use.
        self._conn = sqlite3.connect(db_path, isolation_level=None, check_same_thread=False)
        self._conn.execute(f"PRAGMA busy_timeout={int(BUSY_TIMEOUT_S * 1000)}")
        enable_wal(self._conn)
        migrate(self._conn)
        self._closed = False

    @property
    def closed(self) -> bool:
        return self._closed

    def close(self) -> None:
        """Idempotent. Afterwards every call raises StorageClosed."""
        if not self._closed:
            self._closed = True
            self._conn.close()

    def _sql(self, query: str, params=()) -> sqlite3.Cursor:
        if self._closed:
            raise StorageClosed("storage is closed")
        return self._conn.execute(query, params)

    def _meta(self, key: str) -> str | None:
        row = self._sql("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def _set_meta(self, key: str, value: str) -> None:
        self._sql("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (key, value))

    # ----------------------------------------------------------- settings

    def mouse_weight(self) -> float:
        """Calibration of the keyboard share: one mouse navigation counts
        as this many keyboard ones."""
        return float(self._meta("mouse_weight") or DEFAULT_MOUSE_WEIGHT)

    def set_mouse_weight(self, weight: float) -> float:
        self._set_meta("mouse_weight", str(weight))
        return weight

    def logging_enabled(self) -> bool:
        return self._meta("logging_enabled") == "1"

    def set_logging_enabled(self, enabled: bool) -> None:
        self._set_meta("logging_enabled", "1" if enabled else "0")

    def nav_model_since(self) -> str:
        return self._meta("nav_model_since") or _today().isoformat()

    # -------------------------------------------------------------- write

    def write(self, batch: Batch) -> bool:
        """Adds a batch in one transaction. Returns whether anything the
        stats show changed (key counts alone do not)."""
        self._sql("BEGIN")
        try:
            for (day, metric), value in batch.counts.items():
                merged = "MAX(value, excluded.value)" if METRICS[metric].merge == "max" \
                    else "value + excluded.value"
                self._conn.execute(
                    "INSERT INTO daily_counts(day, metric, value) VALUES (?, ?, ?) "
                    f"ON CONFLICT(day, metric) DO UPDATE SET value = {merged}",
                    (day, metric, value))
            self._conn.executemany(
                "INSERT INTO key_counts(day, device, code, mods, count) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(day, device, code, mods) DO UPDATE SET count = count + excluded.count",
                [(*key, count) for key, count in batch.keys.items()])
            if batch.last_burst is not None:
                self._set_meta("last_burst_day", batch.last_burst[0])
                self._set_meta("last_burst_wpm", str(batch.last_burst[1]))
            self._conn.execute("COMMIT")
        except BaseException:
            self._conn.execute("ROLLBACK")
            raise
        return bool(batch.counts or batch.last_burst)

    # --------------------------------------------------------------- read

    def _rows(self, first: str = "") -> sqlite3.Cursor:
        """(day, metric, value) from `first` on, without navigation-model
        metrics from before nav_model_since."""
        hidden = ",".join(f"'{m.name}'" for m in METRICS.values() if m.nav_model)
        return self._sql(
            f"SELECT day, metric, value FROM daily_counts WHERE day >= ? "
            f"AND (day >= ? OR metric NOT IN ({hidden})) ORDER BY day",
            (first, self.nav_model_since()))

    def _totals(self, first: str = "", last: str = "9") -> dict[str, float]:
        """Each metric over the days first..last, summed or maxed as the
        metric merges."""
        totals: dict[str, float] = {}
        for day, metric, value in self._rows(first):
            if day > last or metric not in METRICS:
                continue
            if METRICS[metric].merge == "max":
                totals[metric] = max(totals.get(metric, value), value)
            else:
                totals[metric] = totals.get(metric, 0) + value
        return totals

    def _by_day(self, first: str = "") -> dict[str, dict[str, float]]:
        by_day: dict[str, dict[str, float]] = {}
        for day, metric, value in self._rows(first):
            by_day.setdefault(day, {})[metric] = value
        return by_day

    def _figures(self, totals: dict[str, float], weight: float) -> dict:
        n = {metric: int(totals.get(metric, 0)) for metric in METRICS}
        return {
            "nav": {"keyboard": n["nav_keyboard"], "mouse": n["nav_mouse"],
                    "unattributed": n["nav_unattributed"],
                    "keyboard_pct": split_pct(n["nav_keyboard"], n["nav_mouse"], weight)},
            "launch": {"keybind": n["launch_keybind"], "panel": n["launch_panel"],
                       "keybind_pct": split_pct(n["launch_keybind"], n["launch_panel"])},
            "cheatsheet": {"count": n["cheatsheet"]},
            "typing": {"wpm_avg": typing_wpm(totals.get("typing_intervals", 0),
                                             totals.get("typing_ms", 0)),
                       "bursts": n["typing_bursts"], "keystrokes": n["typing_keystrokes"]},
        }

    def stats(self, window: str) -> dict:
        today, span = _today(), _SPAN_DAYS.get(window)
        weight = self.mouse_weight()
        first, previous = "", None
        if span is not None:
            first = (today - timedelta(days=span - 1)).isoformat()
            previous = self._totals((today - timedelta(days=2 * span - 1)).isoformat(),
                                    (today - timedelta(days=span)).isoformat()) or None
        totals = self._totals(first)
        result = {"window": window, "has_data": any(totals.values()),
                  "since": self.nav_model_since(), "mouse_weight": weight,
                  **self._figures(totals, weight)}

        last_day = self._meta("last_burst_day")
        shown = last_day is not None and last_day >= first
        result["typing"]["wpm_last"] = float(self._meta("last_burst_wpm")) if shown else None

        before = self._figures(previous, weight) if previous else None
        for section, figure in (("nav", "keyboard_pct"), ("launch", "keybind_pct"),
                                ("cheatsheet", "count"), ("typing", "wpm_avg")):
            result[section][f"prev_{figure}"] = before[section][figure] if before else None
        return result

    def history(self, days: int) -> dict:
        """One entry per calendar day, oldest first, ending today."""
        today, since, weight = _today(), self.nav_model_since(), self.mouse_weight()
        first = today - timedelta(days=days - 1)
        by_day = self._by_day(first.isoformat())
        series = []
        for offset in range(days):
            day = (first + timedelta(days=offset)).isoformat()
            values = by_day.get(day, {})
            n = {metric: int(values.get(metric, 0)) for metric in METRICS}
            entry = {"day": day, "cheatsheet": n["cheatsheet"], "bursts": n["typing_bursts"],
                     "wpm_avg": typing_wpm(values.get("typing_intervals", 0),
                                           values.get("typing_ms", 0))}
            for metric in ("nav_keyboard", "nav_mouse", "nav_unattributed",
                           "launch_keybind", "launch_panel"):
                entry[metric] = n[metric] if day >= since else None
            entry["nav_keyboard_pct"] = (split_pct(n["nav_keyboard"], n["nav_mouse"], weight)
                                         if day >= since else None)
            series.append(entry)
        return {"days": days, "since": since, "mouse_weight": weight, "series": series}

    def records(self) -> dict:
        """All-time bests, each with the first day it was reached."""
        weight = self.mouse_weight()
        candidates: dict[str, list[tuple[float, str]]] = {
            "fastest_burst_wpm": [], "best_keyboard_day": [], "best_keybind_launch_day": []}
        for day, v in self._by_day().items():
            if "typing_wpm_max" in v:
                candidates["fastest_burst_wpm"].append((v["typing_wpm_max"], day))
            kb, mouse = v.get("nav_keyboard", 0), v.get("nav_mouse", 0)
            if kb + mouse >= RECORD_MIN_NAV_DAY:
                candidates["best_keyboard_day"].append((split_pct(kb, mouse, weight), day))
            keybind, panel = v.get("launch_keybind", 0), v.get("launch_panel", 0)
            if keybind + panel >= RECORD_MIN_LAUNCH_DAY:
                candidates["best_keybind_launch_day"].append((split_pct(keybind, panel), day))
        records = {}
        for name, found in candidates.items():
            if found:
                value, day = max(found, key=lambda pair: (pair[0], _earlier(pair[1])))
                records[name] = {"value": value, "day": day}
        return records

    def key_heatmap(self, window: str, device: str | None = None) -> dict:
        """Presses per (code, mods) in a window, most pressed first, for every
        keyboard or only `device`. `devices` always lists every keyboard
        seen in the window, so a client can offer the filter."""
        span = _SPAN_DAYS.get(window)
        if span is None:
            where, params = "1", []
        else:
            where, params = "day >= ?", [(_today() - timedelta(days=span - 1)).isoformat()]
        devices = [{"name": name, "count": count} for name, count in self._sql(
            f"SELECT device, SUM(count) FROM key_counts WHERE {where} "
            f"GROUP BY device ORDER BY 2 DESC, device", params)]
        if device is not None:
            where, params = f"{where} AND device = ?", [*params, device]
        keys = [{"code": code, "mods": mods, "count": count}
                for code, mods, count in self._sql(
                    f"SELECT code, mods, SUM(count) FROM key_counts WHERE {where} "
                    f"GROUP BY code, mods ORDER BY 3 DESC, code, mods", params)]
        return {"window": window, "device": device, "devices": devices,
                "total": sum(key["count"] for key in keys), "keys": keys}


def _earlier(day: str) -> int:
    """Sort key that ranks an earlier day higher among equal values."""
    return -date.fromisoformat(day).toordinal()
