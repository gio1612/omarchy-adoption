# AGENTS.md

Guidance for AI agents working in this repo. Read this before making changes —
the deployment layout is the #1 source of confusion.

## What this is

An Omarchy (Hyprland/Quickshell) **bar-widget plugin** that tracks typing
speed (WPM), a keyboard-vs-mouse navigation split, SUPER+K cheatsheet usage,
app-launch method (keybind vs. panel), and per-key press counts. A local
Python daemon reads `/dev/input/event*` + the Hyprland IPC socket, writes
SQLite aggregates, and serves them to the QML widget over a Unix socket.

**Privacy stance (hard constraint):** only derived aggregates are ever
persisted or surfaced. Raw events, coordinates, and content are classified in
memory and discarded. The one aggregate keyed by key code is `key_counts`: per
local day, per keyboard name, per (key code, held-modifier bitmask), a press
count. It has no time of day, no key order, no sequences, bigrams or n-grams,
and no text. Never add anything that leaks a keystroke stream, the order of
keys, what was typed, or exact cursor positions. Keep `key_counts` a
histogram: do not add timestamps, finer time buckets, or key-pair columns.

**Config stance (hard constraint):** this project owns exactly three paths
(see "Three copies" below) and nothing else. Never edit `~/.config/hypr/`, or
any other application's configuration, from a script or the daemon. Reading
Hyprland state (`hyprctl binds -j`, the event socket) is fine; writing is not.

## Layout

Front end (QML, loaded by the Omarchy shell):

| File | Role |
|---|---|
| `BarWidget.qml` | manifest entry point; bar glyph + keyboard-nav % with a 2 px meter, tooltip, the `window` and `vialLayout` settings, right-click opens Layers; owns the BackendClient |
| `BackendClient.qml` | protocol v2 JSON-lines client with backoff + request bookkeeping; holds the current window and the in-flight `key_heatmap` count |
| `StatsPanel.qml` | popup composition: header (window buttons, or the layout file on Layers), four tab tiles, the selected tab's body, the footer with the Diagnostics view; owns the memoized views and both polls |
| `TabTile.qml` | one scoreboard tile: label, number, delta, caption; selects its tab |
| `HabitsTab.qml` | keyboard-navigation hero, app-launch and SUPER+K cards, per-day trend |
| `TypingTab.qml` | WPM hero with the sparkline, burst cells, personal best |
| `KeysTab.qml` | keyboard selector, modifier filter, heatmap, top keys, per-keyboard split |
| `CorneLayers.qml` | Layers tab: layer chips, one layer on the Corne board, kind legend, hover readout with the key on every layer |
| `StatusBanner.qml` | the one status message: daemon offline, input blocked, or no data |
| `Sparkline.qml` | WPM trend canvas with burst bars and an average guide |
| `TrendBars.qml` | per-day keyboard-share bars with a 50% guide and SUPER+K markers |
| `KeyHeatmap.qml` | the per-key heatmap board |
| `KeyboardLayouts.js` | key-legend tables (US ANSI default, LatAm ISO), picked by the daemon's `layout` |
| `SplitBar.qml`, `DashedRule.qml`, `PanelText.qml` | a two-part bar, a dashed line, caption text |
| `Tokens.qml` | panel colours derived from the theme: signal, good, bad, caution, layer hues |
| `AuditLogSection.qml` | Diagnostics: audit toggle, virtualized log tail |
| `StatsFormat.js` | pure formatting/derivation helpers; tested by `node --test tests/js/` |

Back end (`backend/*.py`):

| File | Role |
|---|---|
| `daemon.py` | lifecycle; `handle_event` (dispatch on event type) and `handle_request` (`_COMMANDS`); owns the pending `Batch` |
| `protocol.py` | framing, and `parse_request`: every parameter validated in one table |
| `events.py` | the event records the readers send to the daemon (`BindPressed`, `PointerMoved`, `FocusChanged`, ...) |
| `evdev_reader.py` | `scan_inputs` (discovery, shared with `--self-test`) and `EvdevSource`: raw evdev events in, event records out to one sink |
| `modifiers.py` | `ModifierState`: held modifiers per device, released on unplug and `SYN_DROPPED` |
| `keybinds.py` | `BindMatcher`: every bind from `hyprctl binds -j`, classified by `BindKind` |
| `hyprctl.py` | read-only `hyprctl binds -j` / `devices -j` queries |
| `hypr_ipc.py` | socket2 client with reconnect; `FocusTracker` turns its lines into real focus changes |
| `nav_attrib.py` | `NavAttribution`: navigation episodes and app launches, attributed to their cause |
| `wpm.py` | typing bursts |
| `key_counts.py` | `KeyCounter` (presses per device, code, modifiers), key names |
| `keymap.py` | reads a Vial `.vil` into the `keymap` result: labels per OS layout, Hyprland bind descriptions, layer names, Corne geometry; `KeymapCache` |
| `metrics.py` | `METRICS` registry and the formulas: `typing_wpm`, `split_pct`, `burst_counts` |
| `storage.py` | `daily_counts` + `key_counts`, migrations (`PRAGMA user_version`), stats/history/records reads |
| `audit_log.py` | the Debug Audit ring, in memory only |

The socket protocol is specified in [`docs/protocol.md`](docs/protocol.md); the
panel is written against it. Change the doc and `PROTOCOL_VERSION` together.

A new daily metric touches: `metrics.METRICS`, the place that counts it (a
handler in `daemon.py` or an outcome of `NavAttribution`), the read that shows it
(`Storage.stats` / `history`), and `docs/protocol.md`.

Tools (`tools/`):

| File | Role |
|---|---|
| `smoke_daemon.py` | boots the real daemon on a real socket and checks shutdown |
| `key_heatmap.py` | exports `key_heatmap` from the running daemon as JSON or CSV (stdlib only) |
| `keymap_cheatsheet.py` | prints `backend/keymap.py`'s reading of a `.vil` as JSON, with live `hyprctl` binds |
| `lint-qml.sh`, `check-version.sh` | the QML and version gates under "Checks" |

## Critical: this project has THREE copies

Edits in this repo do **NOT** reach the running plugin by themselves:

| # | Location | What runs there |
|---|----------|-----------------|
| 1 | **this repo** (develop + test here) | source of truth |
| 2 | `~/.config/omarchy/plugins/io.github.gio1612.omarchy-adoption/` | where the shell loads the QML widget |
| 3 | `~/.local/lib/omarchy-adoption-tracker/` | where the systemd service runs `daemon.py` |

```sh
bash scripts/deploy.sh            # sync #1 -> #2 + #3, restart daemon, restart shell
bash scripts/deploy.sh --no-shell # skip the shell restart
bash scripts/deploy.sh --dry-run  # preview, change nothing
```

`deploy.sh` mirrors #2 (stale QML, JS and Python removed) and runs
`scripts/setup.sh --update` for #3: the same idempotent install step a user's
`setup.sh` runs (mirror `backend/*.py`, venv when requirements change, unit
from `systemd/*.service` with its `@...@` paths filled in), then a restart if
the service is enabled. When a QML, JS or manifest file changed it restarts
the shell (`omarchy restart shell`): a plugin rescan, and even
`omarchy-shell shell reloadPlugins`, has kept running the previous
`StatsPanel.qml` after a deploy.

**Never** hand-`cp` files into #2 or #3, and never edit them directly. Release
flow is commit + push + tag; users install with `omarchy plugin add`.

## Checks — run these before saying anything works

```sh
python3 -m pytest tests/ -q      # unit tests
python3 tools/smoke_daemon.py    # boots the real daemon on a real socket,
                                 # SIGTERMs it, asserts a clean shutdown
./tools/lint-qml.sh              # qmllint against the installed Omarchy shell
node --test tests/js/            # StatsFormat.js against protocol v2 shapes
ruff check backend tests tools
./tools/check-version.sh         # manifest.json version == DAEMON_VERSION
shellcheck scripts/*.sh          # in .venv (shellcheck-py)
```

`tests/test_nav_replay.py` replays two captured sessions (titles stripped)
through the reader and `NavAttribution`; a change to navigation or launch
attribution moves its expected counts, so update them on purpose.

**`tools/lint-qml.sh` is not optional.** The QML front end has no unit tests,
and a bad property assignment does not fail until the shell reloads. It once
shipped `borderSpec:` (a `BorderSurface` property) on a plain `Rectangle`,
which made `StatsPanel.qml` unloadable and took the entire bar widget offline
with only a line in the journal to show for it. The linter catches exactly
that, but only because it resolves `qs.Ui` / `qs.Commons` against a real
Omarchy shell tree. CI shallow-clones `basecamp/omarchy` to get one.

It fails the build **only** on load-blocking diagnostics (`missing-property`,
`missing-type`, `missing-enum`, syntax errors); everything else prints as
advisory. qmllint's advisory set shifts between Qt releases — a dev box on
6.11 and an ubuntu-latest runner on 6.4 disagree — so a zero-warning gate
fails for reasons unrelated to this plugin. Don't "tighten" it back.

Prefer the shell's own `qs.Ui` components (`BorderSurface`, `Button`,
`ToggleSwitch`, `PanelSectionHeader`, `PanelSeparator`, `PanelActionButton`,
`WidgetButton`) over hand-rolled `Rectangle`s. Every one of those hand-rolled
blocks was a place this bug could recur.

## Live verification after a change

```sh
# daemon answers over the real socket
echo '{"v":2,"id":1,"command":"stats","window":"today"}' | \
  socat - UNIX-CONNECT:"$XDG_RUNTIME_DIR/omarchy-adoption-tracker/daemon.sock"

# QML loaded cleanly (no plugin errors)
journalctl --user -b --no-pager --since "-30 seconds" | grep -i omarchy-shell

# daemon restarted cleanly
journalctl --user -u omarchy-adoption-tracker.service -n 20 --no-pager
```

`omarchy plugin validate <path>` validates the manifest, but only on a tree
with no symlinks — run it on `git archive HEAD`, not on a working tree that
has a `.venv`.

## Key behaviors to preserve

- **A navigation is a real focus change.** `FocusTracker` reports one only
  when the focused window address, workspace, special workspace or monitor
  changes. Retitles (Hyprland re-emits `activewindow` with the same address),
  v1 twins of v2 events, layers, and the focus move that comes with a window
  opening or closing are not navigation.
- **Any bind is a keyboard cause.** `BindMatcher` is built from every bind
  `hyprctl binds -j` reports; kinds come from the dispatcher plus two
  descriptions (launcher menus, cheatsheet). Do not reintroduce allowlists
  built by matching descriptions: they broke three times.
- **Pointer motion is a cause, never a count.** A click, wheel tick, touch or
  motion (relative, or 1 mm of touchpad finger travel) within 0.4 s explains
  a focus change as mouse; motion alone counts nothing. No cause within 0.4 s
  is `unattributed`: shown, never part of the share.
- **Touchpad enrollment is explicit.** Only pointer multitouch devices
  (`INPUT_PROP_POINTER`, or `BTN_TOOL_FINGER` without props) get a
  `TrackpadMotion`. Touchscreens, tablets and lid switches report `EV_ABS`
  too and must not be enrolled.
- **Held modifiers live in one `ModifierState`,** per device, cleared when the
  device goes away and on `SYN_DROPPED`. A stuck SUPER turns every later key
  into a bind.
- **Only daily counts are stored.** `daily_counts(day, metric, value)` and
  `key_counts`; no raw event table, no event time of day, so no retention
  sweep. Schema changes are steps in `storage.MIGRATIONS`, each in one
  transaction, idempotent, tested against `tests/fixtures/tracker_v1.sql`.
- **Navigation before `since` is hidden, not deleted.** `meta.nav_model_since`
  is the first day of the current navigation model; v1 counts are kept as
  `v1_*` metrics that nothing reads.
- **WPM:** a burst of n keys types n − 1 characters over its duration; window
  averages are keystroke-weighted; only bursts of 50+ keys set records.
- **Nothing blocks the event loop.** Every SQLite call goes through
  `Daemon._db()` (worker thread; a lock taken on that thread); device
  discovery goes through `asyncio.to_thread`.
- **Shutdown order is load-bearing.** Cancel client tasks *before*
  `server.wait_closed()`, and close storage *last*. Getting this wrong caused
  both a `sqlite3.ProgrammingError` crash-loop and a hang until systemd's
  `TimeoutStopSec` SIGKILLed the service. `tools/smoke_daemon.py` guards it.
- **Storage never raises sqlite errors past the socket.** Post-close access
  raises `StorageClosed`, which the daemon turns into a `shutting_down`
  protocol error.
- **`get_log` is bounded.** The panel polls it; returning the whole 400-line
  ring on every poll is what made the shell hitch.
- **`key_heatmap` is request-only.** It is never pushed: a write of key counts
  alone returns False from `Storage.write`, so typing does not push stats every
  two seconds.
- **`keymap` reads a config file, never input.** The panel requests it on
  connect (for the LAYERS tile) and polls it every 10 s while the Layers tab
  is open; the daemon answers from `KeymapCache` until the
  file's mtime or size, the layout, or `Daemon.hypr_binds` changes, and
  `BackendClient` drops an answer equal to the last one so the board is not
  rebuilt. Nothing from it is stored.
- **Tests use public seams.** `ruff` selects `SLF`: tests and tools drive the
  daemon through `handle_request`, `handle_event`, `flush`, `push_stats`,
  `load_binds`, and the reader through `attach`, `feed`, `forget`.
- **Derived arrays are memoized in `StatsPanel.qml`.** Calling a `Fmt.*`
  helper inline in a binding allocates a fresh array, and a fresh array as a
  `Repeater` model rebuilds every delegate.
- `StatsFormat.js` is the single home for formatting/derivation logic.
- Widget click handling must stay on `WidgetButton` (see `BarWidget.qml`).
- Never commit secrets, and don't commit/push unless the user asks.

## Versioning & release

`manifest.json` `version` and `backend/daemon.py` `DAEMON_VERSION` must match;
`tools/check-version.sh` enforces it and CI runs it. A release is a `v*` tag
push on the default branch — `.github/workflows/release.yml` runs only on tag
pushes, re-runs the full CI suite on the tagged commit, checks tag/manifest
agreement, and publishes GitHub release notes. There is no build artifact:
`omarchy plugin add` clones the repository. A change to the socket protocol
bumps `PROTOCOL_VERSION` with `docs/protocol.md`; a schema change adds a step
to `storage.MIGRATIONS`, never an edit to a shipped one.
