"""Read-only `hyprctl ... -j` queries. This project never changes Hyprland."""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
from typing import Any

# A local IPC round-trip that normally answers in milliseconds. Bounded
# anyway: a wedged hyprctl must not hold up a config reload forever.
HYPRCTL_TIMEOUT_S = 5.0


async def query(what: str, signature: str | None = None,
                timeout_s: float = HYPRCTL_TIMEOUT_S) -> Any:
    """Runs `hyprctl <what> -j` against the Hyprland instance `signature`
    (default: the environment's) and returns the decoded JSON. Raises
    OSError if hyprctl is missing or fails, TimeoutError if it hangs.

    hyprctl reports a bad instance signature on stdout and exits 4; parsed
    leniently, that reads as an empty answer."""
    env = dict(os.environ)
    if signature:
        env["HYPRLAND_INSTANCE_SIGNATURE"] = signature
    proc = await asyncio.create_subprocess_exec(
        "hyprctl", what, "-j", env=env,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout_s)
    except TimeoutError:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        await proc.wait()
        raise
    text = stdout.decode("utf-8", errors="replace")
    if proc.returncode != 0:
        raise OSError(f"hyprctl {what} -j exited {proc.returncode}: {text.strip()[:120]!r}")
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise OSError(f"hyprctl {what} -j returned non-JSON output: "
                      f"{text.strip()[:120]!r}") from exc


async def fetch_binds(signature: str | None = None) -> list:
    """The decoded `hyprctl binds -j` list. An answer that is not a list is
    an error, never "no binds": that would stop every keyboard attribution."""
    binds = await query("binds", signature)
    if not isinstance(binds, list):
        raise OSError(f"hyprctl binds -j returned {type(binds).__name__}, expected a list")
    return binds


async def keyboard_layout(signature: str | None = None) -> str | None:
    """The xkb layout of Hyprland's main keyboard (e.g. "latam"), or None
    when it cannot be told."""
    try:
        devices = await query("devices", signature)
    except (OSError, TimeoutError):
        return None
    keyboards = devices.get("keyboards") if isinstance(devices, dict) else None
    keyboards = [k for k in keyboards or () if isinstance(k, dict)]
    if not keyboards:
        return None
    main = next((k for k in keyboards if k.get("main")), keyboards[0])
    # A multi-layout keyboard reports "us,ru"; the index says which is on.
    layouts = str(main.get("layout") or "").split(",")
    index = main.get("active_layout_index", 0)
    if not isinstance(index, int) or not 0 <= index < len(layouts):
        index = 0
    return layouts[index].strip() or None
