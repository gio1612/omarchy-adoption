"""The Debug Audit view's lines: labels of recent input activity.

Held in memory only, and only while enabled. A line names a device node and
what an event was classified as, never a key, a position or a title.
"""

from __future__ import annotations

from collections import deque

AUDIT_LOG_LIMIT = 400


class AuditLog:
    def __init__(self, enabled: bool = False) -> None:
        self.enabled = enabled
        self._lines: deque[str] = deque(maxlen=AUDIT_LOG_LIMIT)

    def add(self, line: str) -> None:
        if self.enabled:
            self._lines.append(line)

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        if not enabled:
            self._lines.clear()

    def tail(self, limit: int) -> list[str]:
        return list(self._lines)[-limit:]

    def __len__(self) -> int:
        return len(self._lines)
