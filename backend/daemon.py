#!/usr/bin/env python3
"""Omarchy Adoption Tracker background daemon.

Reads input devices and Hyprland's event socket, attributes what happened,
keeps daily aggregates in SQLite and serves them to the bar widget over a
Unix socket (docs/protocol.md). Local only: no network calls, and nothing
typed is ever stored.

  * `handle_event` is the one entry for input and Hyprland events.
  * `handle_request` answers one socket request; `_COMMANDS` dispatches it.
  * Every SQLite call goes through `_db()`, which runs it on a worker thread
    behind a single lock, so a slow query never stalls the event loop.

Run with --self-test to check the environment, or --version.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
import os
import signal
import sys
import threading
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from audit_log import AuditLog
from evdev_reader import EvdevSource, scan_inputs
from events import BindPressed, BurstClosed, ConfigReloaded, HyprEvent, InputEvent
from hypr_ipc import HyprSocketClient
from hyprctl import fetch_binds, keyboard_layout
from key_counts import key_name
from keybinds import BindKind, BindMatcher
from keymap import KeymapCache, KeymapError
from modifiers import MOD_BITS
from nav_attrib import NavAttribution
from protocol import (
    PROTOCOL_VERSION,
    ProtocolError,
    dumps,
    event,
    parse_line,
    parse_request,
    response,
)
from storage import Batch, Storage, StorageClosed, day_key

DAEMON_VERSION = "0.5.0"
SLUG = "omarchy-adoption-tracker"

FLUSH_INTERVAL_S = 2.0

# Backoff for re-fetching the binds after `hyprctl binds -j` failed or
# reported nothing. Spans ~45 s, which covers a cold boot without hammering
# hyprctl.
BIND_RETRY_DELAYS_S = (1.0, 3.0, 10.0, 30.0)

# Ceiling on any single wait during shutdown, well inside the unit's
# TimeoutStopSec, so storage always gets its final flush.
SHUTDOWN_TIMEOUT_S = 3.0

log = logging.getLogger(SLUG)


def data_dir() -> str:
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, SLUG)


def default_db_path() -> str:
    return os.path.join(data_dir(), "tracker.db")


def runtime_socket_dir() -> str:
    base = os.environ.get("XDG_RUNTIME_DIR", "/tmp")
    return os.path.join(base, SLUG)


def socket_path() -> str:
    return os.path.join(runtime_socket_dir(), "daemon.sock")


@dataclass
class Client:
    """One connected panel. Pushed stats use the window it last asked for."""
    writer: asyncio.StreamWriter
    window: str = "today"


class Daemon:
    def __init__(self, db_path: str | None = None) -> None:
        os.makedirs(data_dir(), exist_ok=True)
        self.storage = Storage(db_path or default_db_path())
        self.audit = AuditLog(self.storage.logging_enabled())
        self.nav = NavAttribution()
        self.batch = Batch()
        self.evdev_source = EvdevSource(self.handle_event, self.audit)
        self.hypr_client = HyprSocketClient(self.handle_event)
        self.clients: dict[asyncio.StreamWriter, Client] = {}
        self._client_tasks: set[asyncio.Task] = set()
        self._binds_task: asyncio.Task | None = None
        # The last usable `hyprctl binds -j`, which the layer cheat sheet
        # reads descriptions from. Replaced, never mutated.
        self.hypr_binds: list = []
        self.keymaps = KeymapCache()
        self._db_lock = threading.Lock()
        self._stopping = False

    async def _db(self, fn: Callable, *args):
        """Runs one Storage call on a worker thread, so a slow query never
        stalls the event loop."""
        return await asyncio.to_thread(self._serialized, fn, *args)

    def _serialized(self, fn: Callable, *args):
        """One Storage call at a time (why Storage can use
        check_same_thread=False). The lock is taken on the thread that runs
        the query, so a cancelled request still holds it until sqlite is done."""
        with self._db_lock:
            return fn(*args)

    # -------------------------------------------------------------- events

    def handle_event(self, event: InputEvent | HyprEvent) -> None:
        handler = _EVENT_HANDLERS.get(type(event))
        if handler is not None:
            handler(self, event)
        self.nav.observe(event)
        self._count(self.nav.drain(getattr(event, "at", time.monotonic())))

    def _count(self, metrics: list[str]) -> None:
        today = day_key(time.time())
        for metric in metrics:
            self.batch.count(metric, today)

    def _on_bind(self, event: BindPressed) -> None:
        if BindKind.CHEATSHEET in event.kinds:
            self._count(["cheatsheet"])

    def _on_burst(self, event: BurstClosed) -> None:
        self.batch.add_burst(event.burst)

    def _on_config_reloaded(self, event: ConfigReloaded) -> None:
        if self._binds_task is not None:
            self._binds_task.cancel()
        self._binds_task = asyncio.create_task(self.load_binds(), name="binds")

    async def load_binds(self) -> None:
        """Loads Hyprland's binds, retrying while the answer is unusable.

        Runs on socket2 connect and on every `configreloaded>>`. Both race
        Hyprland: at login it answers before it has parsed its config, and a
        `hyprctl reload` can be answered between bind registrations, so zero
        binds is a legitimate early answer. Installing it would attribute no
        navigation to the keyboard; an empty answer is retried instead and
        never replaces a loaded set."""
        for attempt, delay in enumerate((0.0, *BIND_RETRY_DELAYS_S), start=1):
            await asyncio.sleep(delay)
            try:
                raw = await fetch_binds(self.hypr_client.signature)
                binds = BindMatcher.from_binds(raw)
            except (TimeoutError, OSError) as exc:
                log.warning("loading binds failed (attempt %d): %s", attempt, exc)
                continue
            if len(binds):
                self.evdev_source.binds = binds
                self.hypr_binds = raw
                log.info("loaded %d bind(s)", len(binds))
                return
            log.warning("hyprctl binds -j reported no binds (attempt %d)", attempt)
        if not len(self.evdev_source.binds):
            log.error("no binds loaded: keyboard navigation cannot be attributed. "
                      "Reload the Hyprland config (hyprctl reload) to retry.")

    # --------------------------------------------------------------- flush

    def _take_batch(self, now: float) -> Batch:
        """Everything counted so far, settled as of `now`; a new batch starts."""
        self._count(self.nav.drain(now))
        self.batch.add_key_counts(day_key(time.time()), self.evdev_source.drain_key_counts())
        batch, self.batch = self.batch, Batch()
        return batch

    async def flush(self) -> None:
        """Writes what accumulated since the last flush and pushes fresh
        stats to every client if anything they show changed."""
        self.evdev_source.check_idle()
        batch = self._take_batch(time.monotonic())
        if batch and await self._db(self.storage.write, batch):
            await self.push_stats()

    async def _flush_loop(self) -> None:
        while not self._stopping:
            await asyncio.sleep(FLUSH_INTERVAL_S)
            try:
                await self.flush()
            except StorageClosed:
                return
            except Exception:
                log.exception("flush failed; dropping this batch")

    async def push_stats(self) -> None:
        """Sends each client the stats for its own window, one query per
        distinct window."""
        payloads: dict[str, bytes] = {}
        for window in {client.window for client in self.clients.values()}:
            try:
                state = await self._stats(window)
            except StorageClosed:
                return
            payloads[window] = (dumps(event("stats_update", state)) + "\n").encode()
        for client in list(self.clients.values()):
            if client.window in payloads:  # a client may connect mid-push
                await self._write(client.writer, payloads[client.window])

    async def _stats(self, window: str) -> dict:
        stats = await self._db(self.storage.stats, window)
        stats["logging_enabled"] = self.audit.enabled
        stats["input_health"] = self.evdev_source.health()
        return stats

    async def _write(self, writer: asyncio.StreamWriter, payload: bytes) -> None:
        try:
            writer.write(payload)
            await writer.drain()
        except (ConnectionError, OSError, RuntimeError):
            self.clients.pop(writer, None)

    # ------------------------------------------------------------- clients

    async def handle_request(self, message: dict, client: Client) -> dict:
        """Answers one decoded request; never raises."""
        try:
            request = parse_request(message)
            result = await _COMMANDS[request.command](self, client, **request.params)
            return response(request.id, True, result)
        except ProtocolError as exc:
            return response(message.get("id"), False, code=exc.code, message=str(exc))
        except StorageClosed:
            return response(message.get("id"), False, code="shutting_down",
                            message="Daemon is shutting down")
        except Exception as exc:
            log.exception("command %r failed", message.get("command"))
            return response(message.get("id"), False, code="internal_error",
                            message=f"{type(exc).__name__}: {exc}")

    async def _handle_client(self, reader: asyncio.StreamReader,
                             writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        self._client_tasks.add(task)
        client = self.clients[writer] = Client(writer)
        try:
            while line := await reader.readline():
                message = parse_line(line.decode("utf-8", errors="replace"))
                if message is not None:
                    reply = await self.handle_request(message, client)
                    await self._write(writer, (dumps(reply) + "\n").encode())
        except (ConnectionError, OSError, asyncio.CancelledError):
            pass
        finally:
            self.clients.pop(writer, None)
            self._client_tasks.discard(task)
            with contextlib.suppress(OSError, RuntimeError):
                writer.close()

    # ----------------------------------------------------------- lifecycle

    async def run(self) -> None:
        sock_path = socket_path()
        os.makedirs(os.path.dirname(sock_path), mode=0o700, exist_ok=True)
        if os.path.exists(sock_path):
            os.remove(sock_path)
        server = await asyncio.start_unix_server(self._handle_client, path=sock_path)
        os.chmod(sock_path, 0o600)
        log.info("listening on %s (daemon %s, protocol %d)",
                 sock_path, DAEMON_VERSION, PROTOCOL_VERSION)

        loop = asyncio.get_running_loop()
        stop_event = asyncio.Event()
        for sig in (signal.SIGTERM, signal.SIGINT):
            with contextlib.suppress(NotImplementedError):
                loop.add_signal_handler(sig, stop_event.set)

        tasks = [
            asyncio.create_task(self.evdev_source.run(), name="evdev"),
            asyncio.create_task(self.hypr_client.run(), name="hypr"),
            asyncio.create_task(self._flush_loop(), name="flush"),
            asyncio.create_task(self._report_input_access(), name="input-check"),
        ]
        try:
            await stop_event.wait()
        finally:
            await self._shutdown(server, tasks, sock_path)

    async def _report_input_access(self) -> None:
        """Says once, in the journal, when no keyboard is readable: without
        the `input` group the daemon runs happily and measures nothing."""
        await asyncio.sleep(2.0)
        health = self.evdev_source.health()
        if health["keyboards"] > 0:
            log.info("input: %d/%d device(s) readable, %d keyboard(s)",
                     health["readable"], health["total"], health["keyboards"])
            return
        log.warning(
            "input: no readable keyboard (%d of %d device(s) blocked). "
            "Nothing will be measured. Add yourself to the 'input' group: "
            "sudo usermod -aG input $USER, then log out and back in.",
            health["blocked"], health["total"])

    async def _shutdown(self, server, tasks, sock_path: str) -> None:
        """Stops everything that can touch storage before storage closes; a
        request landing after close must get `shutting_down`, not crash."""
        self._stopping = True

        # 1. Stop accepting connections. This does not touch open ones.
        server.close()

        # 2. Cancel the client handlers before wait_closed(): since Python
        #    3.12 it waits for every handler, and ours block in readline().
        for task in list(self._client_tasks):
            task.cancel()
        if self._client_tasks:
            await asyncio.gather(*self._client_tasks, return_exceptions=True)
        self.clients.clear()
        with contextlib.suppress(Exception):
            await asyncio.wait_for(server.wait_closed(), SHUTDOWN_TIMEOUT_S)

        # 3. Stop the producers, including an in-flight bind load.
        self.evdev_source.stop()
        self.hypr_client.stop()
        if self._binds_task is not None:
            tasks.append(self._binds_task)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

        # 4. Only now drain into storage and close it. A cancelled request's
        #    query may still be running on its thread; the lock waits for it.
        self.evdev_source.flush_typing()
        batch = self._take_batch(float("inf"))
        with contextlib.suppress(Exception):
            self._serialized(self.storage.write, batch)
        self._serialized(self.storage.close)

        with contextlib.suppress(OSError):
            os.remove(sock_path)
        log.info("stopped cleanly")


# --------------------------------------------------------------- commands
#
# One coroutine per socket command, called with the parameters
# protocol.parse_request validated. Each returns the `result` dict.

async def _cmd_hello(daemon: Daemon, client: Client) -> dict:
    return {"protocol": PROTOCOL_VERSION, "daemon_version": DAEMON_VERSION}


async def _cmd_stats(daemon: Daemon, client: Client, window: str) -> dict:
    client.window = window
    return await daemon._stats(window)


async def _cmd_records(daemon: Daemon, client: Client) -> dict:
    return await daemon._db(daemon.storage.records)


async def _cmd_history(daemon: Daemon, client: Client, days: int) -> dict:
    return await daemon._db(daemon.storage.history, days)


async def _cmd_key_heatmap(daemon: Daemon, client: Client, window: str,
                           device: str | None) -> dict:
    heatmap = await daemon._db(daemon.storage.key_heatmap, window, device)
    heatmap["layout"] = await keyboard_layout(daemon.hypr_client.signature)
    for key in heatmap["keys"]:
        key["name"] = key_name(key["code"])
    # A keyboard plugged in but not yet typed on is still a filter to offer.
    seen = {d["name"] for d in heatmap["devices"]}
    heatmap["devices"].extend(
        {"name": name, "count": 0}
        for name in sorted(daemon.evdev_source.keyboard_labels() - seen))
    heatmap["mod_bits"] = MOD_BITS
    return heatmap


async def _cmd_keymap(daemon: Daemon, client: Client, path: str) -> dict:
    layout = await keyboard_layout(daemon.hypr_client.signature)
    try:
        return await asyncio.to_thread(daemon.keymaps.get, path, daemon.hypr_binds, layout)
    except KeymapError as exc:
        raise ProtocolError("keymap_unavailable", str(exc)) from None


async def _cmd_get_log(daemon: Daemon, client: Client, limit: int) -> dict:
    return {"logging_enabled": daemon.audit.enabled, "total": len(daemon.audit),
            "lines": daemon.audit.tail(limit)}


async def _cmd_set_logging(daemon: Daemon, client: Client, enabled: bool) -> dict:
    await daemon._db(daemon.storage.set_logging_enabled, enabled)
    daemon.audit.set_enabled(enabled)
    return {"logging_enabled": enabled}


async def _cmd_set_mouse_weight(daemon: Daemon, client: Client, value: float) -> dict:
    weight = await daemon._db(daemon.storage.set_mouse_weight, value)
    await daemon.push_stats()  # every panel re-renders the split
    return {"mouse_weight": weight}


_COMMANDS: dict[str, Callable[..., Awaitable[dict]]] = {
    "hello": _cmd_hello,
    "stats": _cmd_stats,
    "records": _cmd_records,
    "history": _cmd_history,
    "key_heatmap": _cmd_key_heatmap,
    "keymap": _cmd_keymap,
    "get_log": _cmd_get_log,
    "set_logging": _cmd_set_logging,
    "set_mouse_weight": _cmd_set_mouse_weight,
}

# What the daemon itself does with an event, besides nav attribution.
_EVENT_HANDLERS: dict[type, Callable[[Daemon, object], None]] = {
    BindPressed: Daemon._on_bind,
    BurstClosed: Daemon._on_burst,
    ConfigReloaded: Daemon._on_config_reloaded,
}


# -------------------------------------------------------------- self-test

def self_test() -> bool:
    ok = True
    try:
        scan = scan_inputs()
        keyboards = [info.name for _, _, info in scan.devices if info.keyboard]
        for _, device, _ in scan.devices:
            device.close()
        print(f"self-test: input devices: {scan.total - scan.blocked}/{scan.total} "
              f"readable, {len(keyboards)} keyboard(s)")
        for name in keyboards:
            print(f"self-test:   keyboard: {name}")
        if not keyboards:
            print(f"self-test: no readable keyboard ({scan.blocked} device(s) blocked). "
                  f"Nothing can be measured.", file=sys.stderr)
            print(f"self-test: fix with:  sudo usermod -aG input "
                  f"{os.environ.get('USER', '$USER')}   then log out and back in.",
                  file=sys.stderr)
            ok = False
    except Exception as exc:  # noqa: BLE001 -- self-test reports, never crashes
        print(f"self-test: evdev check failed: {exc}", file=sys.stderr)
        ok = False

    try:
        os.makedirs(data_dir(), exist_ok=True)
        Storage(default_db_path()).close()
    except Exception as exc:  # noqa: BLE001
        print(f"self-test: sqlite schema check failed: {exc}", file=sys.stderr)
        ok = False

    try:
        os.makedirs(runtime_socket_dir(), mode=0o700, exist_ok=True)
    except Exception as exc:  # noqa: BLE001
        print(f"self-test: runtime socket dir check failed: {exc}", file=sys.stderr)
        ok = False

    return ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=SLUG, description=__doc__)
    parser.add_argument("--self-test", action="store_true",
                        help="check the environment and exit")
    parser.add_argument("--version", action="version",
                        version=f"{SLUG} {DAEMON_VERSION}")
    parser.add_argument("--log-level", default=os.environ.get("TRACKER_LOG_LEVEL", "INFO"),
                        help="DEBUG, INFO, WARNING, ERROR (default: INFO)")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, str(args.log_level).upper(), logging.INFO),
        format="%(levelname)s %(name)s: %(message)s",
        stream=sys.stderr)

    if args.self_test:
        ok = self_test()
        print("self-test: OK" if ok else "self-test: FAILED")
        return 0 if ok else 1

    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(Daemon().run())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
