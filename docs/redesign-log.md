# Redesign decision log (December 2026)

Goal: every number the tracker shows tells the truth, and the code is simpler
to change. One row per decision or landed unit, newest last.

## Evidence that started it

Measured 2026-12-17 on the live daemon:

- The nav split read 29% keyboard (282/959). In the same window the key counts held
  215 presses of navigation binds against 73 "mouse" episodes, so the real share was
  at least 75%.
- 65% of nav episodes were window-title changes: Hyprland emits `activewindow` and
  `activewindowv2` with an unchanged address when the focused window retitles.
- Special-workspace toggles (SUPER+S, SUPER+grave) emit no workspace event and were
  never attributed to the keyboard. With `follow_mouse=1`, hover focus changes were
  never attributed to the mouse.
- The nav allowlist came from a regex over bind descriptions and had broken three times.

## Decisions

| # | Decision | Why | Decided by |
|---|---|---|---|
| 1 | Nav episode = a real change of focused window address, workspace, special workspace or monitor. Title-only events are ignored; open/close episodes are not navigation. | The old premise counted noise as navigation. | audit |
| 2 | Cause = most recent input within 0.4 s: any Hyprland bind press → keyboard; click, wheel, tap or pointer motion → mouse; none → unattributed (shown, not in the share). | Symmetric: both sides count effects. No description regex. | audit |
| 3 | Pointer motion may explain a real focus change. It is never counted as activity on its own. | `follow_mouse=1` makes hover the main mouse navigation. | user |
| 4 | Nav and launch history before the new model is hidden via `meta.nav_model_since`, not deleted. | It is contaminated and not recoverable; hiding is reversible. | user |
| 5 | `typing_bursts` becomes daily aggregates; the raw table and the retention subsystem go. | Fewer timestamps stored, one storage shape. | user |
| 6 | Protocol v2 (`docs/protocol.md`) replaces v1 with no compatibility path. | Daemon and panel always deploy together. | lead |
| 7 | Deploy automatically when every check is green, then verify live. | | user |

## Replay baseline

`tests/test_nav_replay.py` replays two title-free captures from 2026-12-17 through
the nav pipeline. The old model (coalesced `activewindow`/`workspace` events,
attributed to the old nav allowlist or a click/wheel within 0.4 s):

| Capture | Episodes | Keyboard | Mouse | Dropped as unattributed |
|---|---|---|---|---|
| `nav_timeline.log` (inputs + events, 7 min) | 16 | 4 | 0 | 12 |
| `socket2_live.log` (events only, 9 min) | 46 | 0 | 0 | 46 |

In the timeline, the 12 dropped episodes are 4 title-only retitles, 4 hover focus
changes, 3 special-workspace toggles by bind and 1 focus change by bind.

Model C (decisions 1-3) on the same captures:

| Capture | Episodes | Keyboard | Mouse | Unattributed |
|---|---|---|---|---|
| `nav_timeline.log` | 10 | 6 | 4 | 0 |
| `socket2_live.log` | 14 | 0 | 0 | 14 |

Retitles and the focus change that follows a window closing are no longer
episodes. Hover focus changes count as mouse, special-workspace toggles and other
bind-driven changes as keyboard. `socket2_live.log` has no inputs, so every
episode in it is unattributed; 32 of its old 46 were retitles or window
open/close.

## Migration on a copy of the live database

Run 2026-12-17 on a copy of `tracker.db` (the original opened read-only), with the
v2 `Storage`:

| | v1 | v2 |
|---|---|---|
| Tables | 5 raw/rollup tables + `key_counts` | `daily_counts` (684 rows), `key_counts` (119, unchanged) |
| File size | 2,240,512 B | 57,344 B |
| Bursts / keystrokes, all time | 22,080 / 875,995 (rollup) | 22,080 / 875,995 |
| WPM all time | 55.7 (mean of 14,848 bursts) | 53.5 (keystroke-weighted, timed bursts only) |
| Fastest burst | 174.7 (13 keys in 893 ms) | 100.3 on 2026-11-25 (≥ 50 keys) |
| Nav keyboard / mouse | 22,613 / 28,892, shown | kept as `v1_nav_*`, not read |
| Launch keybind / panel | 520 / 424, shown | kept as `v1_launch_*`, not read |
| Cheatsheet | 42 | 42 |

Raw bursts covered 2026-09-18 onward; for the 23 days before that, retention had
already deleted them, so those days keep their burst and keystroke counts but have
no typing time and no WPM. Old navigation and launch counts are stored under a
`v1_` prefix rather than filtered by date, so the counts made earlier on the
migration day stay out of `since`'s first day. Opening the migrated copy again ran
no step.

## Units landed

| Unit | Commit | Check |
|---|---|---|
| 0 Replay harness, old-model baseline | d4badea | pytest, ruff, smoke |
| 1 Delete dead bind parser, history comments | 6bd26b8 | pytest, ruff, smoke |
| 2a Stale Hyprland signature, no `os.environ` writes | d0c76de | failing tests first; pytest, ruff, smoke |
| 2b One parameter table (`enabled: "false"` no longer enables logging) | 8bbdbe2 | failing test first; pytest, ruff, smoke |
| 2c One `ModifierState`, released on unplug and `SYN_DROPPED` | 4a093e3 | failing tests first; pytest, ruff, smoke |
| 3 Nav model C, `BindMatcher`, one event sink, `AuditLog`, `scan_inputs` | 692130b | replay flipped (table above); pytest, ruff, smoke |
| 4 `daily_counts`, migrations, keystroke-weighted WPM, protocol v2, 0.4.0 | 5215850 | v1 fixture from v1 code; live-DB copy (above); pytest, ruff, smoke, check-version |
| 4b protocol.md: exact WPM definitions | a52abf5 | doc only |
| 5 `layout` in `key_heatmap`, `hyprctl.py`, SLF lint on tests and tools | ffd78d9 | pytest, ruff, smoke |
| 6 `setup.sh --update` as the one install step, unit paths from the data dir, tag-only release, migration under the write lock | 420c937 | `setup.sh --update` in a sandbox HOME (stale module removed, unit rendered, `systemd-analyze verify`); shellcheck; pytest |
| 7 AGENTS.md and README for the new model | this commit | doc only; all checks |
| 8 Launch arm only on exec binds (review finding: any bind armed it) | d2f9bc7 | failing test first; pytest |
| 9 Panel on protocol v2 (branch `iteration/6-redesign-ui`), merged | be00cef + merge | lint-qml, node --test 22/22, offscreen renders read, plugin validate |
| 10 Integration: AGENTS panel table, node check, bests header | f3441c6 | all checks; v2 daemon on a copy of the real DB answered every command and its replies rendered through StatsFormat.js |
| 11 Deploy 2026-12-17 16:20 | — | live DB backed up to `tracker.pre-v2-backup.db`; migration → user_version 2; socket answers protocol 2; `layout` = latam; no shell errors. Live nav attribution not yet observed (no input since deploy) |
