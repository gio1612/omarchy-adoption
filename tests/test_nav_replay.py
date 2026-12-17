"""Replays captured Hyprland sessions through the nav pipeline.

The fixtures are real captures with titles stripped (see their headers). The
expected counts are what the pipeline must produce for that session, so a
change to the nav model shows up here as a changed number. The old model's
numbers for the same captures are in docs/redesign-log.md.
"""

from __future__ import annotations

import os
from collections import Counter

from events import BindPressed, PointerMoved
from hypr_ipc import FocusTracker
from keybinds import BindKind
from nav_attrib import NavAttribution

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def load(name: str) -> list[tuple[float, str, str]]:
    rows = []
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("#") or not line.strip():
                continue
            ms, kind, *rest = line.rstrip("\n").split(" ", 2)
            rows.append((float(ms) / 1000, kind, rest[0] if rest else ""))
    return rows


def replay(rows) -> Counter:
    tracker, nav = FocusTracker(), NavAttribution()
    counts: Counter = Counter()
    for at, kind, detail in rows:
        if kind == "hypr":
            event = tracker.feed(detail, at)
        elif kind == "bind":
            event = BindPressed(at, frozenset({BindKind.NAV}))
        else:
            event = PointerMoved(at)
        if event is not None:
            nav.observe(event)
        counts.update(nav.drain(at))
    counts.update(nav.drain(rows[-1][0] + 1))
    return counts


def test_timeline_with_inputs():
    assert replay(load("nav_timeline.log")) == {"nav_keyboard": 6, "nav_mouse": 4}


def test_socket2_stream_without_inputs():
    assert replay(load("socket2_live.log")) == {"nav_unattributed": 14}
