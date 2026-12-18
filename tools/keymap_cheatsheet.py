#!/usr/bin/env python3
"""Print the panel's layer cheat sheet for a Vial `.vil` file as JSON.

The same interpretation the daemon's `keymap` command returns
(backend/keymap.py), for checking labels without the panel. Hyprland binds
and the keyboard layout come from `hyprctl` when it is running:

    python3 tools/keymap_cheatsheet.py ~/layouts/board.vil
    python3 tools/keymap_cheatsheet.py board.vil --names "Base,Nav,Sym,Num,Win,Mouse"
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "backend"))

from hyprctl import fetch_binds, keyboard_layout
from keymap import KeymapError, load_keymap


async def _hyprland(want_binds: bool) -> tuple[list, str | None]:
    binds: list = []
    if want_binds:
        try:
            binds = await fetch_binds()
        except (OSError, TimeoutError) as exc:
            print(f"hyprctl binds unavailable, chords stay as typed: {exc}", file=sys.stderr)
    return binds, await keyboard_layout()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("vil", help="the Vial layout file")
    parser.add_argument("--names", help="comma-separated layer names, base first")
    parser.add_argument("--layout", help="xkb layout (default: Hyprland's main keyboard)")
    parser.add_argument("--no-binds", action="store_true", help="do not ask hyprctl for binds")
    args = parser.parse_args(argv)

    binds, layout = asyncio.run(_hyprland(not args.no_binds))
    names = [n.strip() for n in args.names.split(",")] if args.names else None
    try:
        keymap = load_keymap(os.path.abspath(args.vil), binds, args.layout or layout, names)
    except KeymapError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    json.dump(keymap, sys.stdout, ensure_ascii=False, indent=1)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
