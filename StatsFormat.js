.pragma library
.import "KeyboardLayouts.js" as Layouts

// Every number the widget shows is derived here, from protocol v2 results
// (docs/protocol.md). No state. `num(value, decimals)` formats a number for
// display; the QML passes Commons.I18n.formatNumber, tests pass nothing.

var GLYPH = {
  keyboard: "\u{F030C}",
  trophy: "\u{F0538}",
  alert: "\u{F0026}",
  unplugged: "\u{F06A6}",
  hourglass: "\u{F051F}",
  next: "\u203A",
  back: "\u2039",
}

var ARROW = { up: "\u2191", down: "\u2193", flat: "\u2192" }

// The four windows the daemon answers for. `label` is also the value the
// manifest's enum setting stores. `span` names the window inside a sentence,
// `prev` the previous period of the same length after "vs", `prevShort`
// that period after a count ("3× yesterday"). `all` has no previous period.
var WINDOWS = [
  { key: "today", label: "Today", span: "today", inSpan: "today",
    prev: "yesterday", prevShort: "yesterday", noPrev: "nothing yesterday to compare" },
  { key: "week", label: "Week", span: "this week", inSpan: "in the last 7 days",
    prev: "the week before", prevShort: "week before", noPrev: "no week before to compare" },
  { key: "month", label: "Month", span: "this month", inSpan: "in the last 30 days",
    prev: "the month before", prevShort: "month before", noPrev: "no month before to compare" },
  { key: "all", label: "All", span: "all time", inSpan: "yet",
    prev: "", prevShort: "", noPrev: "" },
]

function windowFor(value) {
  var v = String(value || "").toLowerCase()
  for (var i = 0; i < WINDOWS.length; i++) {
    if (WINDOWS[i].key === v || WINDOWS[i].label.toLowerCase() === v) return WINDOWS[i]
  }
  return WINDOWS[0]
}

function windowOptions() {
  var options = []
  for (var i = 0; i < WINDOWS.length; i++) {
    options.push({ value: WINDOWS[i].key, label: WINDOWS[i].label })
  }
  return options
}

// The window `step` places after `key`, wrapping around.
function cycleWindow(key, step) {
  var at = WINDOWS.indexOf(windowFor(key))
  return WINDOWS[(at + step + WINDOWS.length) % WINDOWS.length].key
}

function plainNumber(value, decimals) {
  return decimals === undefined ? String(value) : Number(value).toFixed(decimals)
}

function _num(num) {
  return typeof num === "function" ? num : plainNumber
}

function _isNum(value) {
  return value !== null && value !== undefined && value !== "" && isFinite(Number(value))
}

function _count(value) {
  return Math.max(0, Math.round(Number(value) || 0))
}

function _capital(text) {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

function compactCount(count, num) {
  num = _num(num)
  var n = Math.max(0, Math.round(Number(count) || 0))
  if (n < 10000) return num(n)
  if (n < 100000) return num(n / 1000, 1) + "k"
  if (n < 1000000) return num(Math.round(n / 1000)) + "k"
  return num(n / 1000000, 1) + "M"
}

var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
              "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

function shortDay(day) {
  if (!day) return ""
  var parts = String(day).split("-")
  if (parts.length !== 3) return String(day)
  return MONTHS[Number(parts[1]) - 1] + " " + Number(parts[2])
}

// A day to one decimal, without a trailing ".0": 64.8, 100.
function _tenths(value, num) {
  return num(Math.round(Number(value) * 10) / 10)
}

// ------------------------------------------------------------------ status

// Without the `input` group most /dev/input nodes are EACCES: the daemon
// runs and measures nothing, which would otherwise read as "no data yet".
function inputBlocked(stats) {
  var health = stats && stats.input_health
  if (!health) return false
  return Number(health.keyboards || 0) === 0 && Number(health.blocked || 0) > 0
}

// One state for the whole widget, most actionable first.
function panelStatus(connected, stats) {
  if (!connected) return "offline"
  if (!stats) return "loading"
  if (inputBlocked(stats)) return "blocked"
  if (!stats.has_data) return "empty"
  return "ready"
}

function inputWarning(health, num) {
  num = _num(num)
  if (!health) return ""
  return "Can't read your keyboard: " + num(Number(health.blocked || 0)) + " of "
    + num(Number(health.total || 0))
    + " input devices are permission-denied, so nothing is being measured."
}

// The footer: a dot tone and one line.
function footerView(status, health, num) {
  num = _num(num)
  if (status === "offline") return { tone: "neutral", text: "Daemon offline" }
  if (!health) return { tone: "neutral", text: "Connecting\u2026" }
  var keyboards = _count(health.keyboards), readable = _count(health.readable)
  var blocked = _count(health.blocked)
  var text = (keyboards > 0 ? num(keyboards) + (keyboards === 1 ? " keyboard · " : " keyboards · ") : "")
    + num(readable) + " of " + num(_count(health.total)) + " input devices readable · "
    + num(blocked) + " blocked"
  return { tone: blocked > 0 && readable === 0 ? "bad" : "good", text: text }
}

// The Diagnostics view's input health table.
function inputHealthView(stats, num) {
  num = _num(num)
  var h = (stats && stats.input_health) || {}
  return {
    keyboards: num(_count(h.keyboards)),
    readable: num(_count(h.readable)) + " of " + num(_count(h.total)),
    blocked: num(_count(h.blocked)),
    mouseWeight: _isNum(stats && stats.mouse_weight) ? num(Number(stats.mouse_weight), 1) : "—",
    since: (stats && stats.since) || "—",
  }
}

// ------------------------------------------------------------------ stats

// Change against the previous period of the same length, in whole `unit`s.
// `short` is the tile's "↓3", `line` the hero's "↓ 3 pts vs yesterday".
// `tone` is good, bad, caution (worse where fewer is better), flat, or none
// when there is nothing to compare; `line` then says why.
function change(current, previous, unit, win, num, lowerIsBetter) {
  num = _num(num)
  if (!_isNum(current)) return { dir: 0, tone: "none", short: "", line: "" }
  if (!win.prev || !_isNum(previous)) {
    return { dir: 0, tone: "none", short: "", line: win.noPrev }
  }
  var diff = Math.round(Number(current) - Number(previous))
  if (diff === 0) {
    return { dir: 0, tone: "flat", short: ARROW.flat, line: ARROW.flat + " no change vs " + win.prev }
  }
  var dir = diff > 0 ? 1 : -1
  var arrow = dir > 0 ? ARROW.up : ARROW.down
  var better = lowerIsBetter ? dir < 0 : dir > 0
  return {
    dir: dir,
    tone: better ? "good" : lowerIsBetter ? "caution" : "bad",
    short: arrow + num(Math.abs(diff)),
    line: arrow + " " + num(Math.abs(diff)) + (unit ? " " + unit : "") + " vs " + win.prev,
  }
}

function _record(rec, suffix, num) {
  if (!rec || !_isNum(rec.value)) return ""
  return "Best day " + _tenths(rec.value, num) + suffix + " · " + shortDay(rec.day)
}

// Every scalar the panel shows for one `stats` result (and the records that
// sit next to their figures), already formatted.
function statsView(stats, records, num) {
  num = _num(num)
  var s = stats || {}
  var r = records || {}
  var win = windowFor(s.window)
  var nav = s.nav || {}
  var launch = s.launch || {}
  var cheat = s.cheatsheet || {}
  var typing = s.typing || {}
  var k = _count(nav.keyboard), m = _count(nav.mouse)
  var navPct = _isNum(nav.keyboard_pct) ? Number(nav.keyboard_pct) : null
  var launchPct = _isNum(launch.keybind_pct) ? Number(launch.keybind_pct) : null
  return {
    window: win,
    nav: {
      pct: navPct,
      value: navPct === null ? "—" : num(Math.round(navPct)),
      change: change(navPct, nav.prev_keyboard_pct, "pts", win, num),
      keyboard: num(k) + " keyboard",
      mouse: num(m) + " mouse",
      switches: k + m > 0 ? num(k) + " of " + num(k + m) + " switches" : "",
      caption: "window switches " + win.span + " · " + num(_count(nav.unattributed))
        + " unattributed, left out",
      record: _record(r.best_keyboard_day, "%", num),
    },
    launch: {
      pct: launchPct,
      value: launchPct === null ? "—" : num(Math.round(launchPct)) + "%",
      counts: launchPct === null ? "no app launches " + win.span
        : num(_count(launch.keybind)) + " keybind · " + num(_count(launch.panel)) + " panel",
      change: launchPct === null
        ? { dir: 0, tone: "none", short: "", line: _isNum(launch.prev_keybind_pct) && win.prev
            ? num(Math.round(Number(launch.prev_keybind_pct))) + "% " + win.prevShort : "" }
        : change(launchPct, launch.prev_keybind_pct, "pts", win, num),
      record: _record(r.best_keybind_launch_day, "%", num),
    },
    cheatsheet: {
      value: num(_count(cheat.count)) + "\u00d7",
      prev: win.prev && _isNum(cheat.prev_count)
        ? num(_count(cheat.prev_count)) + "\u00d7 " + win.prevShort : "",
      change: change(cheat.count, cheat.prev_count, "", win, num, true),
    },
    typing: {
      avg: _isNum(typing.wpm_avg) ? Number(typing.wpm_avg) : null,
      value: _isNum(typing.wpm_avg) ? num(Math.round(Number(typing.wpm_avg))) : "—",
      change: change(typing.wpm_avg, typing.prev_wpm_avg, "WPM", win, num),
      bursts: num(_count(typing.bursts)),
      keystrokes: num(_count(typing.keystrokes)),
      last: _isNum(typing.wpm_last) ? num(Math.round(Number(typing.wpm_last))) : "—",
    },
  }
}

// The personal-best burst card, or null without a record. Fractions are of
// the record, for the track under it.
function bestBurst(records, stats, num) {
  num = _num(num)
  var rec = records && records.fastest_burst_wpm
  if (!rec || !_isNum(rec.value) || Number(rec.value) <= 0) return null
  var best = Number(rec.value)
  var typing = (stats && stats.typing) || {}
  var win = windowFor(stats && stats.window)
  var avg = _isNum(typing.wpm_avg) ? Number(typing.wpm_avg) : null
  var last = _isNum(typing.wpm_last) ? Number(typing.wpm_last) : null
  return {
    value: _tenths(best, num),
    day: shortDay(rec.day),
    share: avg === null ? "" : win.span + "'s average is "
      + num(Math.round(100 * avg / best)) + "% of it",
    avgFrac: avg === null ? 0 : Math.min(1, avg / best),
    lastFrac: last === null ? -1 : Math.min(1, last / best),
    lastText: last === null ? "" : "white tick = last burst (" + num(Math.round(last)) + ")",
  }
}

// The four tiles that are both scoreboard and tabs. `heat`: {total (the
// unfiltered presses, or null), top ({label, share} or null), pending,
// corne (percent or null)}. `layout`: {show, ok, error, layers, day}.
function tiles(view, status, heat, layout, num) {
  num = _num(num)
  var dead = status === "offline" || status === "blocked" || status === "loading"
  var blank = status === "loading" ? "\u2026" : "—"
  function tile(id, label, value, unit, delta, caption) {
    return { id: id, label: label, value: value, unit: unit,
             delta: delta ? delta.short : "", tone: delta ? delta.tone : "none",
             caption: caption || "", strong: "", tail: "" }
  }
  var list = [
    tile("habits", "HABITS", dead || view.nav.pct === null ? blank : view.nav.value + "%",
         "keyboard", dead ? null : view.nav.change, dead ? "" : view.nav.switches),
    tile("typing", "TYPING", dead || view.typing.avg === null ? blank : view.typing.value,
         "WPM", dead ? null : view.typing.change,
         dead || view.typing.avg === null ? "" : view.typing.bursts + " bursts"),
  ]
  var keys = tile("keys", "KEYS", "—", "presses", null, "")
  if (status === "offline" || status === "blocked") {
    keys.value = "—"
  } else if (heat.pending || status === "loading") {
    keys.value = "\u2026"
    keys.caption = "loading " + view.window.span
  } else if (heat.total > 0) {
    keys.value = compactCount(heat.total, num)
    keys.caption = heat.top ? "top key " + heat.top.label + " · " + heat.top.share : ""
  }
  list.push(keys)
  if (!layout.show) return list
  var layers = tile("layers", "LAYERS", "—", "layers", null, "")
  if (status === "offline") return list.concat([layers])
  if (layout.error) {
    layers.value = "!"
    layers.unit = "unreadable"
  } else if (layout.ok) {
    layers.value = num(layout.layers)
    layers.caption = "day " + num(layout.day) + " · "
    if (heat.corne !== null && heat.corne !== undefined && !heat.pending) {
      layers.strong = num(Math.round(heat.corne)) + "%"
      layers.tail = " on Corne"
    } else {
      layers.caption += heat.pending ? "Corne \u2026" : "Corne —"
    }
  }
  return list.concat([layers])
}

// The bar: the keyboard-navigation share with a trend arrow, a meter
// fraction, and a three-line tooltip.
function barLabel(connected, stats, num, layersHint) {
  num = _num(num)
  var status = panelStatus(connected, stats)
  var hint = "Click: panel" + (layersHint ? " · Right-click: Corne layers" : "")
  if (status === "offline") {
    return { status: status, text: GLYPH.keyboard, frac: -1,
             tooltip: "Adoption tracker: daemon offline\nClick for how to start it" }
  }
  if (status === "blocked") {
    return { status: status, text: GLYPH.keyboard, frac: -1,
             tooltip: "Adoption tracker: no input access\nClick for the fix" }
  }
  var view = statsView(stats, null, num)
  var title = _capital(view.window.span)
  if (view.nav.pct === null) {
    return { status: status, text: GLYPH.keyboard, frac: -1,
             tooltip: title + " · no window switches recorded yet\n" + hint }
  }
  var nav = view.nav.change
  var typing = view.typing.change
  var moved = nav.dir !== 0 ? " " + (nav.dir > 0 ? ARROW.up : ARROW.down) : ""
  var lines = [
    title + " · keyboard navigation " + view.nav.value + "%"
      + (nav.dir !== 0 ? "  " + nav.short + " pts vs " + view.window.prev : ""),
    "Typing " + view.typing.value + " WPM"
      + (typing.dir !== 0 ? "  " + typing.short + " vs " + view.window.prev : "")
      + " · cheatsheet " + view.cheatsheet.value,
    hint,
  ]
  return { status: status, text: GLYPH.keyboard + " " + view.nav.value + "%" + moved,
           frac: view.nav.pct / 100, tooltip: lines.join("\n") }
}

// ---------------------------------------------------------------- history

function historySeries(history) {
  return (history && Array.isArray(history.series)) ? history.series : []
}

// The keyboard share by day, only from `since` on (navigation before it was
// counted by an older model), at most the last 14 days. A day with no
// attributed switches has a null `frac`, so it never reads as 0% keyboard.
function trendView(history) {
  var since = history && history.since ? String(history.since) : ""
  var series = historySeries(history).filter(function(d) { return !since || d.day >= since })
  series = series.slice(-14)
  var n = series.length
  var days = []
  for (var i = 0; i < n; i++) {
    var d = series[i]
    var pct = _isNum(d.nav_keyboard_pct) ? Number(d.nav_keyboard_pct) : null
    var label = i === n - 1 ? "today"
      : n <= 7 || i === 0 || i === Math.floor(n / 2) ? shortDay(d.day) : ""
    days.push({ day: d.day, label: label, frac: pct === null ? null : pct / 100,
                value: pct === null ? "" : String(Math.round(pct)), low: pct !== null && pct < 50,
                cheatsheet: _count(d.cheatsheet) })
  }
  return {
    days: days,
    title: "KEYBOARD SHARE BY DAY" + (n >= 14 ? " · LAST 14 DAYS" : ""),
    note: since ? "counted since " + shortDay(since)
      + (n < 14 ? " · " + n + (n === 1 ? " day so far" : " days so far") : "") : "",
  }
}

// Daily WPM on a fixed zero floor with headroom above the best day, so a
// 60-to-61 wobble draws as the one-WPM change it is. Every day has a slot;
// `x` is the slot's centre, 0..1. `points` y is 0..1 (null breaks the
// line); `bursts` h is 0..1 of the busiest day.
function sparkline(history) {
  var series = historySeries(history)
  var low = null, high = null, present = 0, busiest = 0
  for (var i = 0; i < series.length; i++) {
    busiest = Math.max(busiest, _count(series[i].bursts))
    var v = series[i].wpm_avg
    if (!_isNum(v)) continue
    v = Number(v)
    present++
    if (low === null || v < low) low = v
    if (high === null || v > high) high = v
  }
  var empty = { points: [], bursts: [], low: low, high: high, ceiling: 0, first: "", days: series.length }
  if (present < 2) return empty

  var ceiling = Math.max(10, Math.ceil(high * 1.15 / 10) * 10)
  var points = [], bursts = []
  for (var j = 0; j < series.length; j++) {
    var x = (j + 0.5) / series.length
    var value = series[j].wpm_avg
    points.push({ x: x, y: _isNum(value) ? Number(value) / ceiling : null })
    bursts.push({ x: x, h: busiest > 0 ? _count(series[j].bursts) / busiest : 0 })
  }
  return { points: points, bursts: bursts, low: low, high: high, ceiling: ceiling,
           first: shortDay(series[0].day), days: series.length }
}

// ---------------------------------------------------------------- colour

function _channel(c) {
  return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4)
}

// WCAG relative luminance of a colour with r, g, b in 0..1 (a QML color).
function luminance(color) {
  return 0.2126 * _channel(color.r) + 0.7152 * _channel(color.g) + 0.0722 * _channel(color.b)
}

function contrastRatio(a, b) {
  var la = luminance(a), lb = luminance(b)
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05)
}

// The colour of structure (selected tab, hero numbers, bars, heat): the
// accent when it is saturated and reads on the card, else the "good" green.
function signalIsAccent(accent, card) {
  return accent.hslSaturation >= 0.25 && contrastRatio(accent, card) >= 3
}

// ------------------------------------------------------------ key heatmap

var KEY_FILTERS = [
  { value: "all", label: "All" },
  { value: "plain", label: "Plain" },
  { value: "shift", label: "Shift" },
  { value: "altgr", label: "AltGr" },
  { value: "ctrl", label: "Ctrl" },
  { value: "super", label: "Super" },
]

var DEFAULT_MOD_BITS = { shift: 1, ctrl: 2, alt: 4, altgr: 8, super: 16 }

var _boards = {}

function _board(layoutName) {
  var layout = Layouts.forXkb(layoutName)
  if (!_boards[layout.id]) {
    _boards[layout.id] = { layout: layout, cells: Layouts.cells(layout),
                           names: Layouts.listNames(layout) }
  }
  return _boards[layout.id]
}

function _keyFilterAdmits(filter, mods, modBits) {
  if (filter === "plain") return mods === 0
  var bit = (modBits && modBits[filter]) || DEFAULT_MOD_BITS[filter]
  if (!bit) return true
  return (mods & bit) !== 0
}

function formatKeyShare(share, num) {
  num = _num(num)
  var pct = 100 * (share || 0)
  if (pct <= 0) return "0%"
  if (pct < 0.1) return "<" + num(0.1, 1) + "%"
  return (pct < 10 ? num(pct, 1) : num(Math.round(pct))) + "%"
}

// Intensity is sqrt(count / busiest drawn key): Space alone can be a fifth
// of all presses, and a linear ramp left every letter near the floor. The
// board shades five levels of it; 0 is a key never pressed.
function keyHeatmapView(heatmap, filter, topCount, num) {
  num = _num(num)
  var board = _board(heatmap && heatmap.layout)
  var keys = heatmap && Array.isArray(heatmap.keys) ? heatmap.keys : []
  var modBits = heatmap && heatmap.mod_bits
  var counts = {}
  var total = 0
  for (var i = 0; i < keys.length; i++) {
    var entry = keys[i]
    var count = Number(entry.count) || 0
    if (count <= 0 || !_keyFilterAdmits(filter, Number(entry.mods) || 0, modBits)) continue
    counts[entry.name] = (counts[entry.name] || 0) + count
    total += count
  }

  function listName(name) {
    return board.names[name] || String(name || "").replace(/^KEY_/, "")
  }

  var busiest = 0
  for (var c = 0; c < board.cells.length; c++) {
    busiest = Math.max(busiest, counts[board.cells[c].key] || 0)
  }
  var cells = []
  for (var d = 0; d < board.cells.length; d++) {
    var cell = board.cells[d]
    var n = counts[cell.key] || 0
    var intensity = busiest > 0 ? Math.sqrt(n / busiest) : 0
    cells.push({
      key: cell.key, label: cell.label, x: cell.x, y: cell.y, w: cell.w,
      joinBelow: cell.joinBelow, count: n, intensity: intensity,
      level: n > 0 ? Math.max(1, Math.ceil(5 * intensity)) : 0,
      hover: listName(cell.key) + " · " + num(n) + (n === 1 ? " press" : " presses")
        + (total > 0 ? " · " + formatKeyShare(n / total, num) : ""),
    })
  }

  var names = Object.keys(counts)
  names.sort(function(a, b) { return counts[b] - counts[a] || (a < b ? -1 : a > b ? 1 : 0) })
  var top = []
  for (var k = 0; k < names.length && k < (topCount || 10); k++) {
    top.push({ name: names[k], label: listName(names[k]),
               share: formatKeyShare(counts[names[k]] / total, num),
               frac: counts[names[k]] / counts[names[0]] })
  }

  return { cells: cells, top: top, total: total,
           layoutName: board.layout.name,
           units: board.layout.units, rows: board.layout.rows.length }
}

// The Keys tab's headline: the count in bold, then what it counts.
function keyHeadline(total, filter, win, num, pending) {
  num = _num(num)
  if (pending) return { strong: "", rest: "loading " + win.span + "\u2026" }
  if (!(total > 0)) return { strong: "", rest: "No presses recorded " + win.span }
  var what = total === 1 ? " press" : " presses"
  if (filter === "plain") what += " with no modifier"
  for (var i = 0; i < KEY_FILTERS.length; i++) {
    if (KEY_FILTERS[i].value === filter && filter !== "all" && filter !== "plain") {
      what += " with " + KEY_FILTERS[i].label + " held"
    }
  }
  return { strong: num(total), rest: what + " · " + win.span }
}

// Every keyboard seen in the window, plus the selected one if this window
// has not seen it, so the selection can always be read and undone.
function keyDeviceOptions(heatmap, selected) {
  var options = [{ value: "", label: "All keyboards" }]
  var devices = heatmap && Array.isArray(heatmap.devices) ? heatmap.devices : []
  var seen = false
  for (var i = 0; i < devices.length; i++) {
    var name = String(devices[i].name || "")
    if (!name) continue
    if (name === selected) seen = true
    options.push({ value: name, label: name })
  }
  if (selected && !seen) options.push({ value: selected, label: selected })
  return options
}

function _deviceTotal(heatmap) {
  var devices = heatmap && Array.isArray(heatmap.devices) ? heatmap.devices : []
  var all = 0
  for (var i = 0; i < devices.length; i++) all += Number(devices[i].count) || 0
  return { devices: devices, all: all }
}

// The share of the window's presses typed on the Corne, in percent, or
// null. `devices` lists every keyboard even when the answer is for one,
// so the share divides by their sum, not by `total`. The keymap carries no
// keyboard name: the Corne is the device whose name contains "corne".
function corneShare(heatmap) {
  var t = _deviceTotal(heatmap)
  if (t.all <= 0) return null
  for (var i = 0; i < t.devices.length; i++) {
    if (/corne/i.test(String(t.devices[i].name || ""))) {
      return 100 * (Number(t.devices[i].count) || 0) / t.all
    }
  }
  return null
}

// Presses by keyboard: one segment per device (`tone` 0 for the largest, 1
// for the second, 2 for the rest) and a legend of the two largest plus the
// others. Empty when there is one device.
function keyboardSplit(heatmap, num) {
  num = _num(num)
  var t = _deviceTotal(heatmap)
  var devices = t.devices.slice().sort(function(a, b) { return b.count - a.count })
  if (devices.length < 2 || t.all <= 0) return { segments: [], rows: [] }
  var segments = [], rows = [], rest = 0
  for (var i = 0; i < devices.length; i++) {
    var count = Number(devices[i].count) || 0
    segments.push({ frac: count / t.all, tone: Math.min(i, 2) })
    if (i < 2) {
      rows.push({ label: String(devices[i].name || "").replace(/ keyboard$/i, ""),
                  share: formatKeyShare(count / t.all, num), tone: i })
    } else {
      rest += count
    }
  }
  if (devices.length > 2) {
    var others = devices.length - 2
    rows.push({ label: others + (others === 1 ? " other" : " others"),
                share: formatKeyShare(rest / t.all, num), tone: 2 })
  }
  return { segments: segments, rows: rows }
}

// ------------------------------------------------------ layer cheat sheet

// The hue of each layer role, in degrees; a role not listed, or a second
// layer with a role already drawn, takes the next spare hue. A hue is a
// number, or "fg" (the text colour), "muted", or "pointer" (muted, lighter).
var LAYER_HUES = { win: 175, nav: 25, sym: 280, num: 215, mouse: "muted" }
var SPARE_HUES = [330, 95, 50, 250, 140]

// What a key does, by its `kind`, coloured like the layer of that kind.
var KIND_HUES = { wm: 175, app: 175, nav: 25, edit: 25, sym: 280, num: 215, fn: 215,
                  mouse: "pointer" }

// Glyph, legend name, and the text compactChord draws for it.
var CHORD_GLYPHS = [
  ["\u25C6", "Super"], ["\u21E7", "Shift"], ["\u2303", "Ctrl"], ["Gr ", "AltGr"],
  ["\u23CE", "Enter"], ["\u21E5", "Tab"], ["\u2423", "Space"], ["1\u00d7", "one-shot"],
]

function _isChordLabel(label) {
  return /^(Ctrl|Alt|Shift|Super|AltGr)\+./.test(String(label || ""))
}

// A chord in one glyph per modifier: Super+Shift+Enter is ◆⇧⏎. Alt stays
// the word, as printed on the keys. Text without a "+" is drawn as it is.
function compactChord(text) {
  var s = String(text || "")
  if (s === "one-shot") return "1\u00d7"
  if (s.indexOf("+") < 0) return s
  return s.replace(/AltGr\+/g, "Gr ").replace(/Super\+/g, "\u25C6").replace(/Shift\+/g, "\u21E7")
    .replace(/Ctrl\+/g, "\u2303").replace(/Alt\+/g, "Alt")
    .replace(/Enter$/, "\u23CE").replace(/Tab$/, "\u21E5").replace(/Space$/, "\u2423")
}

// How a key legend fits `inner` px: the largest of `sizes` ([1-2 chars,
// then one line large to small]) that fits on one line, then two lines at
// the smallest size split between whole words, then elided. Never smaller
// than the last size, never a break inside a word. A monospace advance is
// 0.6 em.
function fitLegend(label, inner, sizes) {
  var steps = sizes || [16, 13, 11, 10]
  var text = String(label || "")
  var smallest = steps[steps.length - 1]
  function fits(t, size) { return Array.from(t).length * 0.6 * size <= inner }
  if (Array.from(text).length <= 2) return { size: steps[0], lines: [text], elided: false }
  for (var i = 1; i < steps.length; i++) {
    if (fits(text, steps[i])) return { size: steps[i], lines: [text], elided: false }
  }
  var words = text.split(" ")
  if (words.length > 1) {
    for (var j = 1; j < words.length; j++) {
      var a = words.slice(0, j).join(" "), b = words.slice(j).join(" ")
      if (fits(a, smallest) && fits(b, smallest)) return { size: smallest, lines: [a, b], elided: false }
    }
    return { size: smallest, lines: [words[0], words.slice(1).join(" ")], elided: true }
  }
  return { size: smallest, lines: [text], elided: true }
}

// Whole local days from `generated` (YYYY-MM-DD) to `today` (a Date), plus
// one: saved yesterday is day 2.
function layoutDay(generated, today) {
  var parts = String(generated || "").split("-")
  if (parts.length !== 3 || !today) return 0
  var saved = Date.UTC(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]))
  var now = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate())
  return Math.round((now - saved) / 86400000) + 1
}

function _spareHue(used) {
  for (var i = 0; i < SPARE_HUES.length; i++) if (!used[SPARE_HUES[i]]) return SPARE_HUES[i]
  return SPARE_HUES[0]
}

// The rotated key's half extents, in key units.
function _halfExtents(g) {
  var t = Math.abs(Number(g.r) || 0) * Math.PI / 180
  return { w: (g.w * Math.cos(t) + g.h * Math.sin(t)) / 2,
           h: (g.w * Math.sin(t) + g.h * Math.cos(t)) / 2 }
}

// The board's key positions with the gap between the halves capped at
// `maxGap` units, so the keys get the width the gap gave up.
function _closeGap(geometry, maxGap) {
  var xs = geometry.map(function(g) { return Number(g.x) })
    .filter(function(x, i, all) { return all.indexOf(x) === i })
    .sort(function(a, b) { return a - b })
  var widest = 0, at = 0
  for (var i = 1; i < xs.length; i++) {
    var gap = xs[i] - (xs[i - 1] + 1)
    if (gap > widest) { widest = gap; at = xs[i] }
  }
  var shift = widest > maxGap ? widest - maxGap : 0
  return geometry.map(function(g) {
    return { row: g.row, col: g.col, x: Number(g.x) - (Number(g.x) >= at ? shift : 0),
             y: Number(g.y), w: Number(g.w), h: Number(g.h), r: Number(g.r) || 0 }
  })
}

function _howHeld(layer) {
  if (layer.index === 0) return "default"
  var by = String(layer.held_by || "")
  if (!by) return ""
  return /thumb/.test(by) ? by : "hold " + by
}

function _glyphsOf(layer) {
  var text = ""
  for (var i = 0; i < layer.keys.length; i++) {
    var key = layer.keys[i]
    text += compactChord(key.detail) + "|" + (_isChordLabel(key.label) ? compactChord(key.label) : "") + "|"
  }
  return CHORD_GLYPHS.filter(function(g) { return text.indexOf(g[0]) >= 0 })
    .map(function(g) { return { glyph: g[0].trim(), name: g[1] } })
}

function _caps(detail) {
  var d = String(detail || "")
  if (d === "" || d.indexOf(":") >= 0) return []
  if (d === "one-shot") return ["one-shot modifier"]
  return d.split(/\+(?=.)/)
}

// The `keymap` result (docs/protocol.md) drawn one layer at a time.
// `layers`: one entry per layer in order, with its chip and line texts.
// `cells[index]`: every board position on that layer, with the state that
// decides how it is drawn (Table 6 of the design), its texts, and what the
// readout says about it. Positions are key units from the board's
// top-left corner, the gap between the halves capped at a quarter unit.
function keymapView(keymap) {
  var view = { ok: false, units: 1, rows: 1, layers: [], cells: {}, file: "", saved: "",
               legends: "", generated: "" }
  var layers = keymap && Array.isArray(keymap.layers) ? keymap.layers : []
  var geometry = keymap && Array.isArray(keymap.geometry) ? keymap.geometry : []
  if (layers.length === 0 || geometry.length === 0) return view
  var positions = _closeGap(geometry, 0.25)

  var minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity
  for (var g = 0; g < positions.length; g++) {
    var half = _halfExtents(positions[g])
    var cx = positions[g].x + positions[g].w / 2, cy = positions[g].y + positions[g].h / 2
    minX = Math.min(minX, cx - half.w); maxX = Math.max(maxX, cx + half.w)
    minY = Math.min(minY, cy - half.h); maxY = Math.max(maxY, cy + half.h)
  }

  var used = {}
  var byIndex = {}
  var base = null
  for (var i = 0; i < layers.length; i++) {
    var layer = layers[i]
    var keys = {}
    for (var k = 0; k < layer.keys.length; k++) {
      keys[layer.keys[k].row + ":" + layer.keys[k].col] = layer.keys[k]
    }
    var hue = "fg"
    if (layer.index !== 0) {
      var role = LAYER_HUES[layer.role]
      hue = role !== undefined && !used[role] ? role : _spareHue(used)
      used[hue] = true
    }
    var entry = { index: layer.index, name: layer.name, hue: hue, how: _howHeld(layer),
                  count: layer.keys.length, keys: keys, glyphs: _glyphsOf(layer), line: "" }
    byIndex[layer.index] = entry
    if (layer.index === 0) base = entry
    view.layers.push(entry)
  }

  for (var n = 0; n < view.layers.length; n++) {
    var shown = view.layers[n]
    if (shown.index === 0) continue
    var holder = null
    for (var at in (base ? base.keys : {})) {
      if (base.keys[at].holds === shown.index) holder = base.keys[at]
    }
    var thumb = /thumb/.test(shown.how) ? " (" + shown.how + ")" : ""
    shown.line = (holder ? "hold " + holder.label + thumb
                  : shown.how ? shown.how : "no key holds it")
      + " · " + shown.count + (shown.count === 1 ? " key" : " keys")
  }

  for (var c = 0; c < positions.length; c++) {
    var pos = positions[c]
    var key = pos.row + ":" + pos.col
    var baseKey = base ? base.keys[key] : undefined
    var holds = baseKey && baseKey.holds !== undefined ? byIndex[baseKey.holds] : undefined
    var place = { x: pos.x - minX, y: pos.y - minY, w: pos.w, h: pos.h, r: pos.r }
    for (var l = 0; l < view.layers.length; l++) {
      var own = view.layers[l]
      var list = view.cells[own.index] || (view.cells[own.index] = [])
      list.push(_cell(place, own, own.keys[key], baseKey, holds, view.layers, key))
    }
  }

  view.ok = true
  view.units = maxX - minX
  view.rows = maxY - minY
  view.file = String(keymap.source || "").replace(/^.*\//, "")
  view.generated = String(keymap.generated || "")
  view.saved = shortDay(keymap.generated)
  view.legends = keymap.layout === "latam" ? "Latin American" : "US"
  return view
}

function _cell(place, layer, own, baseKey, holds, layers, at) {
  var cell = { x: place.x, y: place.y, w: place.w, h: place.h, r: place.r,
               state: "empty", label: "", sub: "", ghost: "", hue: "fg", opens: -1,
               badge: layer.name.toUpperCase(), badgeHue: layer.hue, desc: "", caps: [], every: [] }
  for (var i = 0; i < layers.length; i++) {
    var other = layers[i].keys[at]
    if (layers[i].index !== layer.index && other) {
      cell.every.push({ name: layers[i].name, hue: layers[i].hue, label: other.label })
    }
  }
  var onBase = layer.index === 0
  if (holds && (holds.index === layer.index || onBase || !own)) {
    cell.hue = holds.hue
    if (holds.index === layer.index) {
      cell.state = "held"
      cell.label = baseKey.label
      cell.sub = "held"
      cell.desc = "Held: " + layer.name + " is on while " + baseKey.label + " is down"
    } else {
      cell.state = onBase ? "opens" : "door"
      cell.opens = holds.index
      cell.label = onBase ? baseKey.label : holds.name
      cell.sub = baseKey.label === holds.name ? "hold" : onBase ? holds.name : baseKey.label
      cell.desc = "Hold " + baseKey.label + " for " + holds.name + " · click to open it"
    }
    return cell
  }
  var show = onBase ? baseKey : own
  if (!show) {
    if (baseKey) {
      cell.state = "thru"
      cell.label = baseKey.label
      cell.desc = (baseKey.description || baseKey.label) + " (falls through to Base)"
    }
    return cell
  }
  cell.label = _isChordLabel(show.label) ? compactChord(show.label) : show.label
  cell.sub = compactChord(show.detail)
  cell.desc = show.description || show.label
  cell.caps = _caps(show.detail)
  var same = !onBase && baseKey && baseKey.label === show.label
  cell.state = same ? "same" : "key"
  var kindHue = KIND_HUES[show.kind]
  cell.hue = kindHue === undefined ? "fg" : kindHue
  if (!onBase && baseKey && !same && Array.from(baseKey.label).length <= 2) {
    cell.ghost = baseKey.label
  }
  return cell
}
