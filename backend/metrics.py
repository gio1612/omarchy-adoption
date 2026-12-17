"""Every daily metric the tracker keeps, and the formulas over them.

A metric is one row per local day in `daily_counts`. Adding one means a
`Metric` here, something that counts it (the daemon's event handlers) and the
place it is shown (storage's stats or history, docs/protocol.md).
"""

from __future__ import annotations

from dataclasses import dataclass

CHARS_PER_WORD = 5
# A burst this long is a sustained speed sample; a shorter one is a flurry
# whose rate says little and once produced a 174.7 WPM record from 13 keys.
RECORD_MIN_BURST_KEYS = 50


@dataclass(frozen=True)
class Metric:
    name: str
    # How two values for the same day combine: added, or the larger kept.
    merge: str = "sum"
    # Counted by the navigation model, so hidden before meta.nav_model_since.
    nav_model: bool = False


METRICS: dict[str, Metric] = {m.name: m for m in (
    Metric("typing_bursts"),
    Metric("typing_keystrokes"),
    # Keystrokes after the first of each burst: the characters typed in the
    # burst's duration, the numerator of every WPM.
    Metric("typing_intervals"),
    Metric("typing_ms"),
    Metric("typing_wpm_max", merge="max"),
    Metric("cheatsheet"),
    Metric("nav_keyboard", nav_model=True),
    Metric("nav_mouse", nav_model=True),
    Metric("nav_unattributed", nav_model=True),
    Metric("launch_keybind", nav_model=True),
    Metric("launch_panel", nav_model=True),
)}


def typing_wpm(intervals: float, ms: float) -> float | None:
    """Words per minute for `intervals` characters typed over `ms`."""
    if ms <= 0:
        return None
    return round(intervals / CHARS_PER_WORD / (ms / 60000), 1)


def burst_counts(keystrokes: int, duration_ms: int) -> dict[str, float]:
    """The metrics one closed typing burst adds to its day."""
    counts = {"typing_bursts": 1, "typing_keystrokes": keystrokes,
              "typing_intervals": keystrokes - 1, "typing_ms": duration_ms}
    if keystrokes >= RECORD_MIN_BURST_KEYS and duration_ms > 0:
        counts["typing_wpm_max"] = typing_wpm(keystrokes - 1, duration_ms)
    return counts


def split_pct(a: float, b: float, weight: float = 1.0) -> float | None:
    """a's share of a + b * weight, in percent; None when there is nothing."""
    denominator = a + b * weight
    if denominator <= 0:
        return None
    return round(100 * a / denominator, 1)
