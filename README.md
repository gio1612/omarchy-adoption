# Omarchy Adoption Tracker

[![CI](https://github.com/gio1612/omarchy-adoption/actions/workflows/ci.yml/badge.svg)](https://github.com/gio1612/omarchy-adoption/actions/workflows/ci.yml)

A local-only Omarchy bar-widget plugin that measures how much you actually
lean on Hyprland's keyboard-driven workflow versus the mouse:

- **Typing speed** (WPM), from short typing bursts
- **Keyboard vs. mouse navigation split**, for window/workspace switching
- **App launches**: keybind vs. the Omarchy/apps menu
- **SUPER+K usage count** (how often you open the keybindings cheatsheet)
- **Per-key usage**: how often each key is pressed, per keyboard and modifier
  combination, for a heatmap and for keyboard-layout work
- **Layer cheat sheet**: every layer of a Vial keyboard layout, drawn on a
  Corne, while you learn it

Everything is derived and aggregated locally. **No keystroke log, typed text,
key order or event time is ever stored**: only one number per day for each
metric, and a per-day press count for each key. **No network calls.**

---

## Install

```sh
omarchy plugin add https://github.com/gio1612/omarchy-adoption
bash ~/.config/omarchy/plugins/io.github.gio1612.omarchy-adoption/scripts/setup.sh
```

Then add the **Adoption Tracker** widget from Omarchy's plugin/widget picker.

### Why the second command

Omarchy's plugin installer never runs plugin code, install hooks, or `sudo`, so
nothing about the background daemon is set up by `omarchy plugin add`. Until you
run `setup.sh`, the widget shows "not connected".

`setup.sh` touches exactly three paths, all owned by this plugin:

| Path | What lands there |
|------|------------------|
| `~/.local/lib/omarchy-adoption-tracker/` | the daemon's Python modules |
| `~/.local/share/omarchy-adoption-tracker/` | its venv and the SQLite database |
| `~/.config/systemd/user/omarchy-adoption-tracker.service` | the user service |

It does **not** edit your Hyprland config, or any other configuration file.
`SUPER+K` is detected straight from the raw keyboard stream and matched against
the allowlist the daemon reads out of `hyprctl binds -j`, so
`~/.config/hypr/bindings.lua` stays exactly as you left it.

The service is **enabled at login** — a deliberate divergence from Omarchy's
usual "start on demand" plugin convention, since the whole point is continuous
background measurement.

### Prerequisite: the `input` group

Reading `/dev/input/event*` requires group membership. Without it the daemon
starts, runs, and measures **nothing** — every keyboard and pointer device is
permission-denied.

Check before you install:

```sh
bash scripts/setup.sh --check
```

If it tells you you're not in the `input` group:

```sh
sudo usermod -aG input $USER
# then log out and back in
```

You can confirm the daemon can actually see your hardware at any time:

```sh
~/.local/share/omarchy-adoption-tracker/venv/bin/python \
  ~/.local/lib/omarchy-adoption-tracker/daemon.py --self-test
```

It reports how many input devices are readable and how many of them are real
keyboards. If no keyboard is readable, the bar widget says **⚠ no input
access** and the panel shows the exact fix instead of an empty "no data yet".

### Updating

```sh
omarchy plugin update io.github.gio1612.omarchy-adoption
bash ~/.config/omarchy/plugins/io.github.gio1612.omarchy-adoption/scripts/setup.sh
```

Re-running `setup.sh` is safe and idempotent; it refreshes the daemon code,
removes modules the new version no longer has, and restarts the service. The
database is migrated in place on the daemon's first start (0.4 turns the raw
event tables into daily counts, once).

### Upgrading from a pre-0.2 install

Versions before 0.2 shipped a `setup.sh` that edited
`~/.config/hypr/bindings.lua` to inject (and later remove) a `SUPER+K` tracking
wrapper. Nothing in this plugin edits Hyprland config any more. If an old
install left a block behind, remove it yourself once:

```sh
grep -n "omarchy-adoption-tracker" ~/.config/hypr/bindings.lua
# if anything shows up, delete the BEGIN..END block by hand, then:
hyprctl reload
```

### Uninstall

```sh
bash ~/.config/omarchy/plugins/io.github.gio1612.omarchy-adoption/scripts/uninstall.sh [--purge]
omarchy plugin remove io.github.gio1612.omarchy-adoption
```

`--purge` also deletes the local SQLite database; without it your history is
kept in case you reinstall.

---

## Privacy

- Raw keyboard, mouse and Hyprland events are classified in memory and
  discarded. Pointer positions are compared and dropped; only "the pointer
  moved" is used, as a possible cause of the next focus change.
- What reaches disk is daily counts: for each local day, one number per metric
  (typing bursts, keystrokes, typing time, the day's fastest burst, navigations
  by keyboard / mouse / unattributed, app launches by keybind / menu,
  cheatsheet opens). No event is stored with its time of day.
- Per-key usage is a histogram. For each day it stores one row per
  keyboard name, key code, and set of held modifiers (Shift, Ctrl, Alt, AltGr,
  Super), with the number of presses. It stores no time of day, no order of
  keys, no sequences or pairs of keys, and no text, so what you typed cannot
  be rebuilt from it. It does show which keys you use and how often, so
  treat the database file as private.
- All data lives in one local SQLite file:
  `$XDG_DATA_HOME/omarchy-adoption-tracker/tracker.db`
  (`~/.local/share/...` by default). Both tables are kept indefinitely.
- No network calls, anywhere, ever.

## Stats windows & records

The widget's `window` setting selects the displayed range: **Today**,
**This week** (last 7 days), **This month** (last 30 days), or **All-time**.
Today's numbers reset at local midnight by construction.

Because each day resets, the panel also shows all-time personal bests, each
with the first day it was reached: the fastest burst on the Typing tab, the
two best days on the Habits tab.

- Fastest typing burst (WPM), among bursts of at least 50 keystrokes, so a
  short flurry cannot set it
- Most keyboard-driven day (highest keyboard navigation share, among days with
  at least 20 attributed navigations, weighted like the split)
- Most keybind-driven app-launch day (min 5 launches)

WPM counts the characters typed after a burst's first keystroke over the
burst's duration, 5 characters to a word; a window's average weighs every
keystroke equally rather than averaging bursts.

Navigation and launch counts start on the day this version first ran
(`since` in the protocol). Counts from earlier versions measured window-title
changes as navigation, so they are kept in the database but not shown.

## Calibration

The keyboard-vs-mouse split supports a **mouse weight** (`mouse_weight`,
default `1.0`): each mouse navigation event is counted as that many keyboard
events when the split percentage is computed.

- `1.0` — raw counts (a click and a keybind are equivalent).
- `> 1.0` — treats mouse actions as a bigger departure from keyboard-first
  workflow (e.g. `2.0`: 90 keys / 10 clicks reads as 82% keyboard).
- `< 1.0` — discounts mouse actions (e.g. you navigate mostly with a
  scroll wheel and don't want it to dominate).

Set it live without restarting the daemon:

```sh
echo '{"v":2,"id":1,"command":"set_mouse_weight","value":2.0}' | \
  socat - UNIX-CONNECT:$XDG_RUNTIME_DIR/omarchy-adoption-tracker/daemon.sock
```

Values outside `[0.1, 10.0]` are refused. Only the *percentage* is weighted —
raw counts are always reported unweighted. Unattributed navigations are shown
but never part of the share.

## Key heatmap export

`tools/key_heatmap.py` asks the running daemon for per-key counts and prints
them as JSON or CSV (columns `name,code,mods,count`). `mods` is a bitmask:
Shift 1, Ctrl 2, Alt 4, AltGr 8, Super 16. AltGr is kept apart from Alt
because layouts such as Spanish (Latin America) type symbols with it.

```sh
python3 tools/key_heatmap.py --window month --format csv > keys.csv
python3 tools/key_heatmap.py --device "DH747 W Corne"   # one keyboard
```

The `devices` list in the JSON output gives the keyboard names to pass to
`--device`. The same data comes from the socket command
`{"command":"key_heatmap","window":"week","device":"..."}`.

## Layer cheat sheet

Set the widget's **Vial layout file (.vil)** setting to a layout saved from
Vial (File > Save current layout). The panel then has a **Layers** tab, and
right-clicking the bar widget opens it. A chip per layer shows that layer on
the Corne with the chord each key sends; the key that holds a layer is filled
in its colour, and clicking it opens that layer. Pointing at a key gives its
full name, its chord, and what it is on every layer. Symbols follow your keyboard layout (Spanish Latin America or US), and a
chord Hyprland binds reads as what the bind does (`Super+1` is "WS 1"). Save
the file again and the panel follows within ten seconds. The file is only
read; nothing from it is stored.

```sh
python3 tools/keymap_cheatsheet.py ~/layouts/board.vil   # the same reading, as JSON
```

## How it works (brief)

A small Python daemon (`backend/daemon.py`) reads:

- `/dev/input/event*` for typing bursts, per-key press counts, presses of any
  Hyprland bind, and pointer input (clicks, wheel, touch, pointer motion);
- Hyprland's event socket for real changes of the focused window, workspace,
  special workspace or monitor, and for windows opening;
- `hyprctl binds -j` for the binds, and `hyprctl devices -j` for the keyboard
  layout. It never changes Hyprland's configuration.

A **navigation** is a real focus change, not a window retitling itself and not
the focus move that comes with a window opening or closing. Its cause is the
latest input within 0.4 s before it: a bind press is the keyboard; a click,
wheel tick, touch or pointer motion is the mouse (with `follow_mouse`, hovering
moves focus); nothing is unattributed. Pointer motion is never counted on its
own. An **app launch** is a window that opens within 3 s of a bind press
(keybind) or 12 s of opening the Omarchy or apps menu (menu); a launch bind
that focuses an app already running counts too.

It writes daily counts to SQLite and serves them to the bar widget over a local
Unix socket (`$XDG_RUNTIME_DIR/omarchy-adoption-tracker/daemon.sock`), one JSON
object per line, as specified in [`docs/protocol.md`](docs/protocol.md).

## Debug audit logging

The panel's **Diagnostics** view (the button in its footer) has a
**Debug Audit** toggle (default off) that turns on live,
in-memory logging of input classification, so you can verify the tracker really
is seeing your clicks, wheel scrolls, binds and keystrokes.

- The toggle is persisted (`logging_enabled`) and can be set from a socket too:
  ```sh
  echo '{"v":2,"id":1,"command":"set_logging","enabled":true}' | \
    socat - UNIX-CONNECT:$XDG_RUNTIME_DIR/omarchy-adoption-tracker/daemon.sock
  ```
- While on, the daemon keeps a bounded ring (400 lines) of labels like
  `device:... mouse:click`, `mouse:wheel`, `bind:launch,nav`, `key`, and
  the device names discovered on each rescan. Read it via the panel, or:
  ```sh
  echo '{"v":2,"id":1,"command":"get_log","limit":50}' | \
    socat - UNIX-CONNECT:$XDG_RUNTIME_DIR/omarchy-adoption-tracker/daemon.sock
  ```
- **Privacy:** the log lives only in memory, is cleared when you toggle off,
  and never contains raw key codes or coordinates — just classification
  labels. Nothing from it is written to disk.

## Troubleshooting

| Symptom | Check |
|---|---|
| Widget says "not connected" | `systemctl --user status omarchy-adoption-tracker.service` |
| Widget says "⚠ no input access" | `daemon.py --self-test` — you likely need the `input` group |
| Widget missing from the bar entirely | `journalctl --user -b \| grep -i omarchy-shell` for a QML load error |
| Numbers look wrong | turn on **Debug Audit** in the panel and watch what the daemon classifies |
| Daemon logs | `journalctl --user -u omarchy-adoption-tracker.service -f` |

## Development

See [`AGENTS.md`](AGENTS.md) for the repo layout, the deploy loop, and the
checks CI runs.

```sh
python3 -m pytest tests/ -q     # unit tests
python3 tools/smoke_daemon.py   # end-to-end: real socket, real shutdown
./tools/lint-qml.sh             # QML against the installed Omarchy shell
ruff check backend tests tools
```

## License

MIT
