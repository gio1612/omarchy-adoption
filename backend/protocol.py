"""The daemon's socket protocol: newline-delimited JSON, specified in
docs/protocol.md.

`parse_request` is the one place request parameters are validated. Everything
behind it receives typed, in-range values.
"""

from __future__ import annotations

import json
import math
import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

PROTOCOL_VERSION = 2

WINDOWS = ("today", "week", "month", "all")


class ProtocolError(Exception):
    """A request the daemon refuses; `code` goes on the wire."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Request:
    id: Any
    command: str
    params: dict[str, Any]


def _window(value: Any) -> str:
    if value not in WINDOWS:
        raise ValueError(f"must be one of {', '.join(WINDOWS)}")
    return value


def _integer(low: int, high: int) -> Callable[[Any], int]:
    def parse(value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ValueError(f"must be an integer from {low} to {high}")
        return value
    return parse


def _number(low: float, high: float) -> Callable[[Any], float]:
    def parse(value: Any) -> float:
        if (isinstance(value, bool) or not isinstance(value, int | float)
                or not math.isfinite(value) or not low <= value <= high):
            raise ValueError(f"must be a number from {low} to {high}")
        return float(value)
    return parse


def _boolean(value: Any) -> bool:
    if not isinstance(value, bool):
        raise ValueError("must be true or false")
    return value


def _optional_text(value: Any) -> str | None:
    if value is not None and not isinstance(value, str):
        raise ValueError("must be a string")
    return value


def _vil_path(value: Any) -> str:
    # Only the shape is checked here, on the event loop; whether it is a
    # readable regular file under the size cap is keymap.read_vil's job, on
    # a worker thread.
    if (not isinstance(value, str) or not os.path.isabs(value) or "\0" in value
            or len(value) > 4096 or not value.lower().endswith(".vil")):
        raise ValueError("must be an absolute path to a .vil file")
    return os.path.normpath(value)


_REQUIRED = object()

# command -> {param: (default or _REQUIRED, parser)}
_PARAMS: dict[str, dict[str, tuple[Any, Callable[[Any], Any]]]] = {
    "hello": {},
    "stats": {"window": ("today", _window)},
    "history": {"days": (14, _integer(1, 90))},
    "records": {},
    "key_heatmap": {"window": ("all", _window), "device": (None, _optional_text)},
    "keymap": {"path": (_REQUIRED, _vil_path)},
    "get_log": {"limit": (120, _integer(1, 400))},
    "set_logging": {"enabled": (_REQUIRED, _boolean)},
    "set_mouse_weight": {"value": (_REQUIRED, _number(0.1, 10.0))},
}


def parse_request(message: dict[str, Any]) -> Request:
    """Validates one decoded request. Raises ProtocolError."""
    command = message.get("command")
    spec = _PARAMS.get(command) if isinstance(command, str) else None
    if spec is None:
        raise ProtocolError("unknown_command", f"Unknown command: {command!r}")
    params = {}
    for name, (default, parse) in spec.items():
        if name not in message:
            if default is _REQUIRED:
                raise ProtocolError("invalid_value", f"{name} is required")
            params[name] = default
            continue
        try:
            params[name] = parse(message[name])
        except ValueError as exc:
            raise ProtocolError("invalid_value", f"{name} {exc}") from None
    return Request(message.get("id"), command, params)


def dumps(payload: dict[str, Any]) -> str:
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


def parse_line(line: str) -> dict[str, Any] | None:
    text = (line or "").strip()
    if not text:
        return None
    try:
        message = json.loads(text)
    except json.JSONDecodeError:
        return None
    return message if isinstance(message, dict) else None


def response(request_id: Any, ok: bool, result: dict[str, Any] | None = None,
             code: str = "", message: str = "") -> dict[str, Any]:
    payload: dict[str, Any] = {
        "type": "response",
        "v": PROTOCOL_VERSION,
        "id": request_id,
        "ok": ok,
    }
    if ok:
        payload["result"] = result or {}
    else:
        payload["error"] = {
            "code": code or "invalid_request",
            "message": message or "Request failed",
        }
    return payload


def event(name: str, state: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "event",
        "v": PROTOCOL_VERSION,
        "event": name,
        "state": state,
    }
