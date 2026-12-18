"""Hyprland's event socket (socket2): connection, and what its lines mean.

Connects straight to the compositor's per-instance socket and reconnects with
backoff, so a Hyprland restart never takes the daemon down.
"""

from __future__ import annotations

import asyncio
import os
import time
from collections.abc import Callable

from events import ConfigReloaded, FocusChanged, HyprEvent, WindowClosed, WindowOpened

RECONNECT_MIN_S = 0.5
RECONNECT_MAX_S = 5.0


class FocusTracker:
    """Tracks what has focus and reports only real changes.

    Hyprland re-emits `activewindow` with an unchanged address whenever the
    focused window retitles, and toggling a special workspace emits no
    workspace event, so the events themselves are not navigation. The v1
    twins of each v2 event are ignored. A field's first value after
    (re)connecting is learned, not reported: socket2 sends no initial state."""

    def __init__(self) -> None:
        self._address: str | None = None
        self._workspace: str | None = None
        self._monitor: str | None = None
        self._specials: dict[str, str] = {}

    def feed(self, line: str, at: float) -> HyprEvent | None:
        name, _, data = line.partition(">>")
        if name == "activewindowv2":
            return self._change("_address", data, at)
        if name == "workspacev2":
            return self._change("_workspace", data.partition(",")[0], at)
        if name == "focusedmonv2":
            return self._change("_monitor", data.partition(",")[0], at)
        if name == "activespecialv2":
            special, _, monitor = data.rpartition(",")
            special = special.partition(",")[0]
            if self._specials.get(monitor, "") == special:
                return None
            self._specials[monitor] = special
            return FocusChanged(at)
        if name == "openwindow":
            return WindowOpened(at)
        if name == "closewindow":
            return WindowClosed(at)
        if name == "configreloaded":
            return ConfigReloaded()
        return None

    def _change(self, field: str, value: str, at: float) -> FocusChanged | None:
        previous = getattr(self, field)
        setattr(self, field, value)
        if previous is None or previous == value:
            return None
        return FocusChanged(at)


def _newest_live_signature(runtime_dir: str) -> str | None:
    """The most recently started instance with a live socket2. When this
    service starts at login before Hyprland exports its signature to the
    user manager, the runtime dir is the only ground truth."""
    base = os.path.join(runtime_dir, "hypr")
    try:
        entries = list(os.scandir(base))
    except OSError:
        return None
    best: tuple[float, str] | None = None
    for entry in entries:
        try:
            if not entry.is_dir():
                continue
            st = os.stat(os.path.join(entry.path, ".socket2.sock"))
        except OSError:
            continue
        if best is None or st.st_mtime > best[0]:
            best = (st.st_mtime, entry.name)
    return best[1] if best else None


def socket2_path(runtime_dir: str | None = None,
                  signature: str | None = None) -> str | None:
    """The named instance's event socket if it is live, else the newest live
    instance's. The environment's signature goes stale when Hyprland
    restarts under a running service."""
    runtime_dir = runtime_dir or os.environ.get("XDG_RUNTIME_DIR", "/tmp")
    named = signature or os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    for candidate in (named, _newest_live_signature(runtime_dir)):
        if candidate:
            path = f"{runtime_dir}/hypr/{candidate}/.socket2.sock"
            if os.path.exists(path):
                return path
    return None


async def _close_writer(writer: asyncio.StreamWriter | None) -> None:
    if writer is None:
        return
    try:
        writer.close()
        await writer.wait_closed()
    except (OSError, ConnectionError, RuntimeError):
        pass


class HyprSocketClient:
    """Reads socket2 and hands each meaningful event to `sink`. Every
    (re)connect is reported as ConfigReloaded: binds may have changed."""

    def __init__(self, sink: Callable[[HyprEvent], object]):
        self._sink = sink
        self._stop = False
        # The instance last connected to, for hyprctl calls to target.
        self.signature: str | None = None

    def stop(self) -> None:
        self._stop = True

    async def run(self) -> None:
        backoff = RECONNECT_MIN_S
        while not self._stop:
            path = socket2_path()
            if not path:
                await asyncio.sleep(RECONNECT_MAX_S)
                continue
            writer = None
            try:
                reader, writer = await asyncio.open_unix_connection(path)
                self.signature = os.path.basename(os.path.dirname(path))
                backoff = RECONNECT_MIN_S
                self._sink(ConfigReloaded())
                await self._read_loop(reader, FocusTracker())
            except (OSError, ConnectionError):
                pass
            finally:
                await _close_writer(writer)
            if self._stop:
                return
            await asyncio.sleep(backoff)
            backoff = min(RECONNECT_MAX_S, backoff * 2)

    async def _read_loop(self, reader: asyncio.StreamReader, tracker: FocusTracker) -> None:
        while not self._stop:
            line = await reader.readline()
            if not line:
                return  # socket closed -- outer loop reconnects
            event = tracker.feed(line.decode("utf-8", errors="replace").strip(),
                                 time.monotonic())
            if event is not None:
                self._sink(event)
