#!/usr/bin/env python3
"""Export per-key press counts from the running tracker daemon.

Asks the daemon's socket for `key_heatmap` and prints the answer as JSON
(default) or as CSV with columns name,code,mods,count. `mods` is a bitmask;
the JSON carries the bit table as `mod_bits` (shift=1 ctrl=2 alt=4 altgr=8
super=16). Standard library only, so any python3 can run it:

    python3 tools/key_heatmap.py --window month --format csv > keys.csv
    python3 tools/key_heatmap.py --device "DH747 W Corne"
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import socket
import sys

WINDOWS = ("today", "week", "month", "all")


def default_socket() -> str:
    runtime = os.environ.get("XDG_RUNTIME_DIR", "/tmp")
    return os.path.join(runtime, "omarchy-adoption-tracker", "daemon.sock")


def request_heatmap(sock_path: str, window: str, device: str | None) -> dict:
    request = {"v": 2, "id": 1, "command": "key_heatmap", "window": window}
    if device is not None:
        request["device"] = device
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(10)
        conn.connect(sock_path)
        conn.sendall((json.dumps(request) + "\n").encode())
        # The daemon may push stats events before it answers.
        for line in conn.makefile("r", encoding="utf-8"):
            message = json.loads(line)
            if message.get("type") == "response" and message.get("id") == 1:
                return message
    raise ConnectionError("daemon closed the connection without answering")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--window", choices=WINDOWS, default="all")
    parser.add_argument("--device", help="one keyboard, by the name in `devices`")
    parser.add_argument("--format", choices=("json", "csv"), default="json")
    parser.add_argument("--socket", default=default_socket(),
                        help="daemon socket (default: %(default)s)")
    args = parser.parse_args(argv)

    try:
        reply = request_heatmap(args.socket, args.window, args.device)
    except (OSError, ValueError) as exc:
        print(f"key_heatmap: cannot reach the daemon at {args.socket}: {exc}",
              file=sys.stderr)
        return 1
    if not reply.get("ok"):
        print(f"key_heatmap: daemon error: {reply.get('error')}", file=sys.stderr)
        return 1

    result = reply["result"]
    if args.format == "json":
        json.dump(result, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        writer = csv.writer(sys.stdout)
        writer.writerow(("name", "code", "mods", "count"))
        for key in result["keys"]:
            writer.writerow((key["name"], key["code"], key["mods"], key["count"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
