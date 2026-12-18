# Socket protocol, version 2

Newline-delimited JSON over `$XDG_RUNTIME_DIR/omarchy-adoption-tracker/daemon.sock`.
The daemon and the panel ship together, so version 2 replaces version 1 with no
compatibility path.

Request: `{"v": 2, "id": <int>, "command": <name>, ...params}`.
Response: `{"type": "response", "v": 2, "id", "ok": true, "result": {...}}` or
`{"type": "response", "v": 2, "id", "ok": false, "error": {"code", "message"}}`.
Push: `{"type": "event", "v": 2, "event": "stats_update", "state": <stats result>}`,
sent after a flush that changed stats, carrying the window that client last asked for.

Every parameter is validated in one place (`protocol.parse_request`). A bad value
is an `invalid_value` error. A missing optional parameter takes its default.

## Windows

`window` is `today` | `week` (7 days ending today) | `month` (30 days) | `all`.
The previous period is the same number of days immediately before; `all` has none.

## Navigation series start

`since` is the local day the current navigation model started (`meta.nav_model_since`).
Nav and launch counts from days before `since` are excluded everywhere: stats,
history (as `null`) and records. Typing and cheatsheet are not affected.

## Commands

| Command | Params | Result |
|---|---|---|
| `hello` | none | `{protocol, daemon_version}` |
| `stats` | `window` (default `today`) | see below |
| `history` | `days` 1–90 (default 14) | `{days, since, mouse_weight, series: [day...]}`, oldest first, one entry per calendar day |
| `records` | none | see below |
| `key_heatmap` | `window` (default `all`), `device` (string, optional) | `{window, device, devices: [{name, count}], total, keys: [{code, name, mods, count}], mod_bits: {shift:1, ctrl:2, alt:4, altgr:8, super:16}, layout}` |
| `get_log` | `limit` 1–400 (default 120) | `{logging_enabled, total, lines}` |
| `set_logging` | `enabled` (JSON boolean only) | `{logging_enabled}` |
| `set_mouse_weight` | `value` 0.1–10 (number) | `{mouse_weight}` |

`layout` in `key_heatmap` is the active xkb layout of the keyboards as Hyprland reports
it (e.g. `"latam"`, `"us"`), or `null` when unknown. The panel picks its key legends from it.

### `stats` result

```json
{
  "window": "week",
  "has_data": true,
  "since": "2026-12-18",
  "mouse_weight": 1.0,
  "nav":      {"keyboard": 412, "mouse": 96, "unattributed": 7, "keyboard_pct": 81.1, "prev_keyboard_pct": 77.0},
  "launch":   {"keybind": 41, "panel": 9, "keybind_pct": 82.0, "prev_keybind_pct": 80.5},
  "cheatsheet": {"count": 6, "prev_count": 9},
  "typing":   {"wpm_avg": 54.8, "wpm_last": 61.2, "bursts": 120, "keystrokes": 9100, "prev_wpm_avg": 53.1},
  "logging_enabled": false,
  "input_health": {"readable": 21, "blocked": 0, "total": 26, "keyboards": 3}
}
```

- `keyboard_pct = 100 * keyboard / (keyboard + mouse * mouse_weight)`; `unattributed`
  is shown, never part of the share. `null` when the denominator is 0.
- `wpm_avg` is keystroke-weighted: characters typed over typing time, 5 characters
  to a word. A burst's first keystroke starts its clock, so a burst of n keystrokes
  types n − 1 characters in its duration. `null` when the window has no typing time
  (days whose raw bursts the v1 retention had deleted keep `bursts` and `keystrokes`
  but no time).
- `wpm_last` is the most recent burst's WPM, `null` when it ended outside the window.
- `prev_*` are the same figures for the previous period, `null` for `all` or no data.

### `history` day entry

```json
{"day": "2026-12-18", "nav_keyboard": 60, "nav_mouse": 14, "nav_unattributed": 1, "nav_keyboard_pct": 81.1,
 "launch_keybind": 6, "launch_panel": 1, "cheatsheet": 2, "wpm_avg": 55.0, "bursts": 18}
```

Nav and launch fields are `null` for days before `since`. `wpm_avg` is computed as in
`stats`, `null` on a day without typing time.

### `records` result

```json
{
  "fastest_burst_wpm":       {"value": 92.4, "day": "2026-12-20"},
  "best_keyboard_day":       {"value": 88.0, "day": "2026-12-19"},
  "best_keybind_launch_day": {"value": 100.0, "day": "2026-12-19"}
}
```

Any key may be absent when no day qualifies. A burst qualifies with at least 50
keystrokes; a keyboard day with at least 20 attributed nav episodes on or after
`since`; a launch day with at least 5 launches on or after `since`. Shares use
`mouse_weight` like `stats`.
