.pragma library
.import "KeyboardLayouts.js" as Layouts

// Every number the widget shows is derived here, from protocol v2 results
// (docs/protocol.md). No state. `num(value, decimals)` formats a number for
// display; the QML passes Commons.I18n.formatNumber, tests pass nothing.

var GLYPH = {
  keyboard: "\u{F030C}",
  lightning: "\u{F140B}",
  rocket: "\u{F14DE}",
  up: "\u{F19B2}",
  down: "\u{F19B3}",
  alert: "\u{F0026}",
  unplugged: "\u{F06A6}",
  hourglass: "\u{F051F}",
  expand: "\u{F0140}",
  collapse: "\u{F0142}",
}

// The four windows the daemon answers for. `label` is also the value the
// manifest's enum setting stores. `prev` is how the previous period of the
// same length reads after "vs"; `all` has none.
var WINDOWS = [
  { key: "today", label: "Today", title: "Today", inSpan: "today", prev: "yesterday" },
  { key: "week", label: "Week", title: "Last 7 days", inSpan: "in the last 7 days",
    prev: "the previous 7 days" },
  { key: "month", label: "Month", title: "Last 30 days", inSpan: "in the last 30 days",
    prev: "the previous 30 days" },
  { key: "all", label: "All", title: "All time", inSpan: "yet", prev: "" },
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

function plainNumber(value, decimals) {
  return decimals === undefined ? String(value) : Number(value).toFixed(decimals)
}

function _num(num) {
  return typeof num === "function" ? num : plainNumber
}

function _isNum(value) {
  return value !== null && value !== undefined && value !== "" && isFinite(Number(value))
}

function compactCount(count, num) {
  num = _num(num)
  var n = Math.max(0, Math.round(Number(count) || 0))
  if (n < 10000) return num(n)
  if (n < 100000) return num(n / 1000, 1) + "k"
  if (n < 1000000) return num(Math.round(n / 1000)) + "k"
  return num(n / 1000000, 1) + "M"
}

function shortDay(day) {
  if (!day) return ""
  var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
  var parts = String(day).split("-")
  if (parts.length !== 3) return String(day)
  return months[Number(parts[1]) - 1] + " " + Number(parts[2])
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
  if (inputBlocked(stats)) return "blocked"
  if (!stats || !stats.has_data) return "empty"
  return "ready"
}

function inputWarning(health, num) {
  num = _num(num)
  if (!health) return ""
  return "Can't read your keyboard: " + num(Number(health.blocked || 0)) + " of "
    + num(Number(health.total || 0))
    + " input devices are permission-denied, so nothing is being measured."
}

function inputHealthLine(health, num) {
  num = _num(num)
  if (!health) return ""
  var keyboards = Number(health.keyboards || 0)
  return "Reading " + num(Number(health.readable || 0)) + " of " + num(Number(health.total || 0))
    + " input devices · " + num(keyboards) + (keyboards === 1 ? " keyboard" : " keyboards")
}

// ------------------------------------------------------------------ stats

function _pctText(value, num) {
  return _isNum(value) ? num(Math.round(Number(value))) + "%" : "—"
}

// Change against the previous period of the same length, in whole `unit`s.
// null when either side is missing: `all` has no previous period.
function delta(current, previous, unit, num) {
  num = _num(num)
  if (!_isNum(current) || !_isNum(previous)) return null
  var diff = Math.round(Number(current) - Number(previous))
  if (diff === 0) return { dir: 0, text: "no change" }
  return { dir: diff > 0 ? 1 : -1,
           text: (diff > 0 ? "+" : "\u2212") + num(Math.abs(diff)) + " " + unit }
}

function _versus(d, win) {
  if (!d || !win.prev) return null
  return { dir: d.dir, text: d.text + " vs " + win.prev }
}

function _count(value) {
  return Math.max(0, Math.round(Number(value) || 0))
}

function _navCaption(nav, mouseWeight, num) {
  var k = _count(nav.keyboard), m = _count(nav.mouse), u = _count(nav.unattributed)
  if (k + m + u === 0) return "No window switches yet"
  var caption = num(k) + " keyboard · " + num(m) + " mouse switches"
  if (_isNum(mouseWeight) && Number(mouseWeight) !== 1) {
    caption += " · mouse ×" + num(Number(mouseWeight), 1)
  }
  return caption + "\n" + num(u) + " unattributed, not in the share"
}

function _launchCaption(launch, num) {
  var k = _count(launch.keybind), p = _count(launch.panel)
  if (k + p === 0) return "No app launches yet"
  return num(k) + " keybind · " + num(p) + " panel launches"
}

function _cheatsheetLine(cheat, win, num) {
  var count = _count(cheat.count)
  var text = "SUPER+K cheatsheet opened " + num(count) + "×"
  if (win.prev && _isNum(cheat.prev_count)) {
    text += " · " + num(_count(cheat.prev_count)) + "× " + win.prev
  }
  return text
}

function _typingCaption(typing, num) {
  var bursts = _count(typing.bursts)
  if (bursts === 0) return "No typing bursts yet"
  var caption = num(bursts) + (bursts === 1 ? " burst" : " bursts")
  if (_isNum(typing.wpm_last)) caption += " · last burst " + num(Math.round(typing.wpm_last)) + " WPM"
  return caption
}

// Every scalar the panel shows for one `stats` result, already formatted.
function statsView(stats, num) {
  num = _num(num)
  var s = stats || {}
  var win = windowFor(s.window)
  var nav = s.nav || {}
  var launch = s.launch || {}
  var typing = s.typing || {}
  return {
    window: win,
    since: shortDay(s.since),
    nav: {
      value: _pctText(nav.keyboard_pct, num),
      delta: _versus(delta(nav.keyboard_pct, nav.prev_keyboard_pct, "pts", num), win),
      caption: _navCaption(nav, s.mouse_weight, num),
    },
    launch: {
      value: _pctText(launch.keybind_pct, num),
      delta: _versus(delta(launch.keybind_pct, launch.prev_keybind_pct, "pts", num), win),
      caption: _launchCaption(launch, num),
    },
    cheatsheet: _cheatsheetLine(s.cheatsheet || {}, win, num),
    typing: {
      value: _isNum(typing.wpm_avg) ? num(Math.round(Number(typing.wpm_avg))) : "—",
      delta: _versus(delta(typing.wpm_avg, typing.prev_wpm_avg, "WPM", num), win),
      caption: _typingCaption(typing, num),
    },
  }
}

// The bar shows the keyboard-navigation share and nothing else; the
// tooltip carries the rest and the window it covers.
function barLabel(connected, stats, num) {
  num = _num(num)
  var status = panelStatus(connected, stats)
  if (status === "offline") {
    return { status: status, text: GLYPH.keyboard, tooltip: "Adoption tracker: daemon offline" }
  }
  if (status === "blocked") {
    return { status: status, text: GLYPH.keyboard, tooltip: "Adoption tracker: no input access" }
  }
  var view = statsView(stats, num)
  var pct = stats && stats.nav ? stats.nav.keyboard_pct : null
  if (!_isNum(pct)) {
    return { status: status, text: GLYPH.keyboard,
             tooltip: "No window switches recorded " + view.window.inSpan }
  }
  return {
    status: status,
    text: GLYPH.keyboard + " " + view.nav.value,
    tooltip: view.window.title + ": keyboard navigation " + view.nav.value
      + " · keybind launches " + view.launch.value + " · " + view.typing.value + " WPM",
  }
}

// ---------------------------------------------------------------- history

function historySeries(history) {
  return (history && Array.isArray(history.series)) ? history.series : []
}

// One bar per day. `absent` is a day before the navigation series started
// (its nav fields are null): nothing is drawn for it. `frac` is null on a
// day inside the series with no attributed switches.
function trendBars(history) {
  var series = historySeries(history)
  var bars = []
  for (var i = 0; i < series.length; i++) {
    var day = series[i]
    var absent = day.nav_keyboard === null || day.nav_keyboard === undefined
    bars.push({
      day: day.day,
      absent: absent,
      frac: !absent && _isNum(day.nav_keyboard_pct) ? Number(day.nav_keyboard_pct) / 100 : null,
    })
  }
  return bars
}

// Daily WPM on a fixed zero floor with headroom above the best day, so a
// 60-to-61 wobble draws as the one-WPM change it is. `points` y is 0..1
// (null breaks the line); low/high/ceiling label the chart.
function sparkline(history) {
  var series = historySeries(history)
  var low = null, high = null, present = 0
  for (var i = 0; i < series.length; i++) {
    var v = series[i].wpm_avg
    if (!_isNum(v)) continue
    v = Number(v)
    present++
    if (low === null || v < low) low = v
    if (high === null || v > high) high = v
  }
  if (present < 2) return { points: [], low: low, high: high, ceiling: 0 }

  var ceiling = Math.max(10, Math.ceil(high * 1.15 / 10) * 10)
  var points = []
  var denom = Math.max(1, series.length - 1)
  for (var j = 0; j < series.length; j++) {
    var value = series[j].wpm_avg
    points.push({ x: j / denom, y: _isNum(value) ? Number(value) / ceiling : null })
  }
  return { points: points, low: low, high: high, ceiling: ceiling }
}

// ---------------------------------------------------------------- records

function recordCards(records, num) {
  num = _num(num)
  if (!records) return []
  var defs = [
    ["fastest_burst_wpm", GLYPH.lightning, "Fastest typing burst", " WPM"],
    ["best_keyboard_day", GLYPH.keyboard, "Best keyboard navigation day", "% keyboard"],
    ["best_keybind_launch_day", GLYPH.rocket, "Best keybind launch day", "% keybind"],
  ]
  var cards = []
  for (var i = 0; i < defs.length; i++) {
    var rec = records[defs[i][0]]
    if (!rec || !_isNum(rec.value)) continue
    cards.push({ icon: defs[i][1], label: defs[i][2],
                 value: num(Math.round(Number(rec.value))) + defs[i][3],
                 day: shortDay(rec.day) })
  }
  return cards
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

// The hot end of the heatmap ramp: the accent, unless the theme's accent
// barely separates from the card, where the text colour is used instead.
function heatHotColor(accent, foreground, background) {
  return contrastRatio(accent, background) >= 3 ? accent : foreground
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
// legend inverts it, so each of its five steps names the count it shades.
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
    cells.push({
      key: cell.key, label: cell.label, x: cell.x, y: cell.y, w: cell.w,
      joinBelow: cell.joinBelow, count: n,
      intensity: busiest > 0 ? Math.sqrt(n / busiest) : 0,
      hover: listName(cell.key) + " · " + num(n) + (n === 1 ? " press" : " presses")
        + (total > 0 ? " · " + formatKeyShare(n / total, num) : ""),
    })
  }

  var legend = []
  if (busiest > 0) {
    for (var s = 0; s <= 4; s++) {
      var t = s / 4
      legend.push({ intensity: t,
                    label: compactCount(Math.max(1, Math.round(busiest * t * t)), num) })
    }
  }

  var names = Object.keys(counts)
  names.sort(function(a, b) { return counts[b] - counts[a] || (a < b ? -1 : a > b ? 1 : 0) })
  var top = []
  for (var k = 0; k < names.length && k < (topCount || 10); k++) {
    top.push({ name: names[k], label: listName(names[k]),
               share: formatKeyShare(counts[names[k]] / total, num) })
  }

  return { cells: cells, top: top, total: total, legend: legend,
           layoutName: board.layout.name,
           units: board.layout.units, rows: board.layout.rows.length }
}

function formatKeyTotal(total, filter, num) {
  num = _num(num)
  var presses = total > 0
    ? num(total) + (total === 1 ? " press" : " presses")
    : "No presses"
  if (filter === "plain") return presses + " without modifiers"
  for (var i = 0; i < KEY_FILTERS.length; i++) {
    if (KEY_FILTERS[i].value === filter && filter !== "all") {
      return presses + " with " + KEY_FILTERS[i].label
    }
  }
  return total > 0 ? presses : "No key presses recorded yet"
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

// ------------------------------------------------------ layer cheat sheet

// How each layer role is drawn: its hue in degrees (-1 is the theme's muted
// grey) and, for the roles whose line sits above the base legend in the
// all-layers picture, their order there. A role not listed, or a second
// layer with a role already drawn, takes the next spare hue and goes below.
var LAYER_ROLES = {
  win: { hue: 175, above: 0 },
  nav: { hue: 25, above: 1 },
  sym: { hue: 280 },
  num: { hue: 215 },
  mouse: { hue: -1 },
}
var SPARE_HUES = [330, 95, 50, 250, 140]

function _keyHover(layerName, key) {
  return layerName + ": " + (key.description || key.label)
    + (key.detail ? " (" + key.detail + ")" : "")
}

function _wrappable(chord) {
  return String(chord).replace(/\+(?=.)/g, "+\u200b")
}

function _spareHue(used) {
  for (var i = 0; i < SPARE_HUES.length; i++) if (!used[SPARE_HUES[i]]) return SPARE_HUES[i]
  return SPARE_HUES[0]
}

// One line per layer for the key at `at`: what that layer puts there, blank
// where it puts nothing, the base legend again, or the key holds a layer.
function _layerLines(layers, at, baseKey, held) {
  var lines = []
  for (var i = 0; i < layers.length; i++) {
    var key = layers[i].keys[at]
    var show = !held && key && !(baseKey && key.label === baseKey.label)
    lines.push({ text: show ? key.label : "", hue: layers[i].hue })
  }
  return lines
}

// The rotated key's half extents, in key units.
function _halfExtents(g) {
  var t = Math.abs(Number(g.r) || 0) * Math.PI / 180
  return { w: (g.w * Math.cos(t) + g.h * Math.sin(t)) / 2,
           h: (g.w * Math.sin(t) + g.h * Math.cos(t)) / 2 }
}

// The `keymap` result (docs/protocol.md) drawn two ways. `allCells`: one cell
// per key with the base legend, one line per layer (`top` above it, `bottom`
// below, the same layers in the same order on every key) and, on a key that
// holds a layer, that layer's hue. `layerCells[index]`: the keys of one
// layer. Positions are key units from the board's top-left corner.
function keymapView(keymap) {
  var view = { ok: false, units: 1, rows: 1, options: [], legend: [], layers: {},
               allCells: [], layerCells: {}, source: "" }
  var layers = keymap && Array.isArray(keymap.layers) ? keymap.layers : []
  var geometry = keymap && Array.isArray(keymap.geometry) ? keymap.geometry : []
  if (layers.length === 0 || geometry.length === 0) return view

  var minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity
  for (var g = 0; g < geometry.length; g++) {
    var half = _halfExtents(geometry[g])
    var cx = geometry[g].x + geometry[g].w / 2, cy = geometry[g].y + geometry[g].h / 2
    minX = Math.min(minX, cx - half.w); maxX = Math.max(maxX, cx + half.w)
    minY = Math.min(minY, cy - half.h); maxY = Math.max(maxY, cy + half.h)
  }

  var usedHues = {}
  var drawn = []
  var base = null
  for (var i = 0; i < layers.length; i++) {
    var layer = layers[i]
    var keys = {}
    for (var k = 0; k < layer.keys.length; k++) {
      keys[layer.keys[k].row + ":" + layer.keys[k].col] = layer.keys[k]
    }
    var entry = { index: layer.index, name: layer.name, heldBy: layer.held_by || "",
                  keys: keys, hue: -1, above: -1 }
    if (layer.index === 0) {
      base = entry
    } else {
      var role = LAYER_ROLES[layer.role]
      if (role && !usedHues[role.hue]) {
        entry.hue = role.hue
        entry.above = role.above === undefined ? -1 : role.above
      } else {
        entry.hue = _spareHue(usedHues)
      }
      usedHues[entry.hue] = true
    }
    view.layers[layer.index] = entry
    view.options.push({ value: String(layer.index), label: layer.name })
    if (layer.index !== 0) {
      drawn.push(entry)
      view.legend.push({ hue: entry.hue,
                         text: entry.name + (entry.heldBy ? " · " + entry.heldBy : "") })
    }
  }
  view.options.unshift({ value: "all", label: "All" })
  var above = drawn.filter(function(l) { return l.above >= 0 })
                   .sort(function(a, b) { return a.above - b.above })
  var below = drawn.filter(function(l) { return l.above < 0 })

  for (var c = 0; c < geometry.length; c++) {
    var pos = geometry[c]
    var at = pos.row + ":" + pos.col
    var baseKey = base ? base.keys[at] : undefined
    var held = baseKey && baseKey.holds !== undefined ? view.layers[baseKey.holds] : undefined
    var place = { x: pos.x - minX, y: pos.y - minY, w: pos.w, h: pos.h, r: Number(pos.r) || 0 }
    var hover = []
    for (var h = 0; h < layers.length; h++) {
      var shown = view.layers[layers[h].index]
      if (shown.keys[at]) hover.push(_keyHover(shown.name, shown.keys[at]))
    }
    view.allCells.push({
      x: place.x, y: place.y, w: place.w, h: place.h, r: place.r,
      base: baseKey ? baseKey.label : "",
      held: !!held, heldHue: held ? held.hue : -1,
      heldText: !held ? "" : baseKey.label === held.name ? "hold" : held.name,
      top: _layerLines(above, at, baseKey, held), bottom: _layerLines(below, at, baseKey, held),
      hover: hover.join(" · "),
    })
    for (var n = 0; n < layers.length; n++) {
      var own = view.layers[layers[n].index]
      var key = own.keys[at]
      var cells = view.layerCells[own.index] || (view.layerCells[own.index] = [])
      var holding = !!held && held.index === own.index
      cells.push({
        x: place.x, y: place.y, w: place.w, h: place.h, r: place.r,
        // A chord may wrap after any "+" on a narrow key.
        label: key ? _wrappable(key.label) : holding ? baseKey.label : "",
        detail: key ? _wrappable(key.detail) : holding ? "held" : "",
        holding: holding, hue: own.hue,
        hover: key ? _keyHover(own.name, key) : holding ? "Hold " + baseKey.label : "",
      })
    }
  }

  view.ok = true
  view.units = maxX - minX
  view.rows = maxY - minY
  view.above = above.length
  view.below = below.length
  view.source = String(keymap.source || "").replace(/^.*\//, "")
    + (keymap.generated ? " · " + keymap.generated : "")
  return view
}
