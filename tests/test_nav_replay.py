"""Replays captured Hyprland sessions through the nav pipeline.

The fixtures are real captures with titles stripped (see their headers). The
expected counts are what the pipeline must produce for that session, so a
change to the nav model shows up here as a changed number.
"""

from __future__ import annotations

import os
from collections import Counter

from hypr_ipc import NAV_EVENT_PREFIXES
from nav_attrib import EpisodeCoalescer, NavAttributor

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
    coalescer, attributor = EpisodeCoalescer(), NavAttributor()
    counts: Counter = Counter()
    for at, kind, detail in rows:
        if kind == "hypr":
            if detail.startswith(NAV_EVENT_PREFIXES):
                episode = coalescer.add_event(at)
                if episode is not None:
                    counts[attributor.attribute(episode) or "unattributed"] += 1
        elif kind == "bind" and detail == "nav":
            attributor.note_keyboard_nav_combo(at)
        elif kind in ("click", "wheel"):
            attributor.note_mouse_activity(at)
    return counts


def test_timeline_with_inputs():
    assert replay(load("nav_timeline.log")) == {"keyboard": 4, "unattributed": 12}


def test_socket2_stream_without_inputs():
    assert replay(load("socket2_live.log")) == {"unattributed": 46}
