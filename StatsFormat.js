.pragma library

// Pure formatting helpers, no state. Shared by BarWidget.qml and StatsPanel.qml.

// Input-access health, straight off the daemon's `input_health` block.
// Without membership of the `input` group most /dev/input/event* nodes are
// EACCES: the daemon runs fine and measures absolutely nothing, which reads
// downstream as an empty widget rather than a permissions problem. These two
// helpers are what turn that into something the user can act on.
function inputBlocked(stats) {
  var health = stats && stats.input_health
  if (!health) return false
  return Number(health.keyboards || 0) === 0 && Number(health.blocked || 0) > 0
}

function formatInputWarning(health) {
  if (!health) return ""
  var blocked = Number(health.blocked || 0)
  var total = Number(health.total || 0)
  return "Can't read your keyboard: " + blocked + " of " + total
    + " input devices are permission-denied, so nothing is being measured."
}

function formatCompactLabel(connected, hasData, wpmAvg, navKeyboardPct, inputBlockedFlag) {
  if (!connected) return "Adoption: offline"
  if (inputBlockedFlag) return "⚠ no input access"
  if (!hasData) return "No data yet"
  var wpm = Math.round(wpmAvg || 0)
  var navPart = "—"
  if (navKeyboardPct !== null && navKeyboardPct !== undefined) {
    navPart = Math.round(navKeyboardPct) + "% kbd"
  }
  return navPart + " · " + wpm + "wpm"
}

function _shortDay(day) {
  if (!day) return ""
  var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
  var parts = String(day).split("-")
  if (parts.length !== 3) return String(day)
  return months[Number(parts[1]) - 1] + " " + Number(parts[2])
}

function recordCards(records) {
  if (!records) return []
  var cards = []
  if (records.fastest_burst_wpm) {
    cards.push({
      icon: "⚡",
      label: "Fastest typing burst",
      value: Math.round(records.fastest_burst_wpm.value) + " WPM",
      day: _shortDay(records.fastest_burst_wpm.day),
    })
  }
  if (records.busiest_keystroke_day) {
    cards.push({
      icon: "🔥",
      label: "Busiest day",
      value: Number(records.busiest_keystroke_day.value).toLocaleString() + " keys",
      day: _shortDay(records.busiest_keystroke_day.day),
    })
  }
  if (records.best_keyboard_day) {
    cards.push({
      icon: "⌨",
      label: "Most keyboard-driven day",
      value: Math.round(records.best_keyboard_day.value) + "% kbd",
      day: _shortDay(records.best_keyboard_day.day),
    })
  }
  if (records.best_keybind_launch_day) {
    cards.push({
      icon: "🎯",
      label: "Most keybind-driven launch day",
      value: Math.round(records.best_keybind_launch_day.value) + "% via keybind",
      day: _shortDay(records.best_keybind_launch_day.day),
    })
  }
  return cards
}

function formatNavCaption(navKeyboardCount, navMouseCount, mouseWeight) {
  var total = (navKeyboardCount || 0) + (navMouseCount || 0)
  if (total === 0) return "No navigation recorded yet"
  var caption = (navKeyboardCount || 0) + " keys · " + (navMouseCount || 0) + " clicks"
  if (mouseWeight && mouseWeight !== 1) {
    caption += " · mouse ×" + Number(mouseWeight).toFixed(1).replace(/\.0$/, "")
  }
  return caption
}

function formatCheatsheetCount(count) {
  count = count || 0
  return count + " " + (count === 1 ? "time" : "times")
}

function historySeries(history) {
  return (history && Array.isArray(history.series)) ? history.series : []
}

function hasWpmTrend(history) {
  var series = historySeries(history)
  var count = 0
  for (var i = 0; i < series.length; i++) {
    if (series[i].wpm_avg !== null && series[i].wpm_avg !== undefined) count++
  }
  return count >= 2
}

function wpmSparkPoints(history) {
  var series = historySeries(history)
  if (series.length === 0) return []

  var min = null, max = null
  for (var i = 0; i < series.length; i++) {
    var v = series[i].wpm_avg
    if (v === null || v === undefined) continue
    if (min === null || v < min) min = v
    if (max === null || v > max) max = v
  }

  var points = []
  var denom = Math.max(1, series.length - 1)
  for (var j = 0; j < series.length; j++) {
    var value = series[j].wpm_avg
    var x = j / denom
    var y
    if (value === null || value === undefined) {
      y = null
    } else if (min === max) {
      y = 0.5
    } else {
      y = (value - min) / (max - min)
    }
    points.push({ x: x, y: y })
  }
  return points
}

function keyboardTrendBars(history) {
  if (!history) return []
  var series = historySeries(history)
  var bars = []
  for (var i = 0; i < series.length; i++) {
    var day = series[i]
    bars.push({
      day: day.day,
      kbFrac: (day.nav_keyboard_pct !== null && day.nav_keyboard_pct !== undefined)
        ? day.nav_keyboard_pct / 100 : null,
    })
  }
  return bars
}

function cheatsheetTrend(history) {
  var series = historySeries(history)
  if (series.length < 4) return null

  var mid = Math.floor(series.length / 2)
  var older = series.slice(0, mid)
  var recent = series.slice(mid)

  var olderSum = 0
  for (var i = 0; i < older.length; i++) olderSum += (older[i].cheatsheet_count || 0)
  var recentSum = 0
  for (var j = 0; j < recent.length; j++) recentSum += (recent[j].cheatsheet_count || 0)

  if (olderSum === 0 && recentSum === 0) return null

  var direction = "flat"
  if (recentSum <= olderSum - 1 && recentSum < olderSum * 0.9) {
    direction = "down"
  } else if (recentSum >= olderSum + 1 && recentSum > olderSum * 1.1) {
    direction = "up"
  }

  return { direction: direction, olderSum: olderSum, recentSum: recentSum }
}

function formatCheatsheetTrendCaption(trend) {
  if (trend === null || trend === undefined) return ""
  if (trend.direction === "down") {
    return "↓ leaning on it less (" + trend.olderSum + " → " + trend.recentSum + ")"
  }
  if (trend.direction === "up") {
    return "↑ using it more (" + trend.olderSum + " → " + trend.recentSum + ")"
  }
  return "steady (" + trend.recentSum + " this period)"
}

function formatAppLaunchCaption(keybindCount, panelCount) {
  var total = (keybindCount || 0) + (panelCount || 0)
  if (total === 0) return "No app launches recorded yet"
  return (keybindCount || 0) + " via keybind · " + (panelCount || 0) + " via panel"
}

function appLaunchTrend(history) {
  var series = historySeries(history)
  if (series.length < 4) return null

  var mid = Math.floor(series.length / 2)
  var older = series.slice(0, mid)
  var recent = series.slice(mid)

  function halfPct(half) {
    var kb = 0, total = 0
    for (var i = 0; i < half.length; i++) {
      kb += (half[i].app_launch_keybind || 0)
      total += (half[i].app_launch_keybind || 0) + (half[i].app_launch_panel || 0)
    }
    return total > 0 ? (100 * kb / total) : null
  }

  var olderPct = halfPct(older)
  var recentPct = halfPct(recent)
  if (olderPct === null || recentPct === null) return null

  var delta = recentPct - olderPct
  var direction = "flat"
  if (delta >= 5) direction = "up"
  else if (delta <= -5) direction = "down"
  return { direction: direction, olderPct: olderPct, recentPct: recentPct }
}

function formatAppLaunchTrendCaption(trend) {
  if (trend === null || trend === undefined) return ""
  var o = Math.round(trend.olderPct), r = Math.round(trend.recentPct)
  if (trend.direction === "up") return "↑ leaning on shortcuts more (" + o + "% → " + r + "%)"
  if (trend.direction === "down") return "↓ leaning on shortcuts less (" + o + "% → " + r + "%)"
  return "steady (~" + r + "% via shortcut)"
}

// ---------------------------------------------------------------- key heatmap

// The board the heatmap draws: a 75% ISO keyboard with the Spanish
// Latin-American legends this machine types with. Each row lists its keys
// left to right as [evdev name, legend, width in key units, list name]. The
// list name is how the key reads in the top-keys list where the legend is
// ambiguous (two Shifts) or abbreviated. ISO Enter spans two rows, so it is
// in both; its upper half carries no legend. Every row is 16 units wide.
var KEYBOARD_UNITS = 16
var KEYBOARD_ROWS = [
  [["KEY_ESC", "Esc", 1, "Escape"], ["KEY_F1", "F1"], ["KEY_F2", "F2"], ["KEY_F3", "F3"],
   ["KEY_F4", "F4"], ["KEY_F5", "F5"], ["KEY_F6", "F6"], ["KEY_F7", "F7"], ["KEY_F8", "F8"],
   ["KEY_F9", "F9"], ["KEY_F10", "F10"], ["KEY_F11", "F11"], ["KEY_F12", "F12"],
   ["KEY_SYSRQ", "Prt", 1, "Print Screen"], ["KEY_INSERT", "Ins", 1, "Insert"],
   ["KEY_DELETE", "Del", 1, "Delete"]],
  [["KEY_GRAVE", "|"], ["KEY_1", "1"], ["KEY_2", "2"], ["KEY_3", "3"], ["KEY_4", "4"],
   ["KEY_5", "5"], ["KEY_6", "6"], ["KEY_7", "7"], ["KEY_8", "8"], ["KEY_9", "9"],
   ["KEY_0", "0"], ["KEY_MINUS", "'"], ["KEY_EQUAL", "¿"],
   ["KEY_BACKSPACE", "Bksp", 2, "Backspace"], ["KEY_HOME", "Home"]],
  [["KEY_TAB", "Tab", 1.5], ["KEY_Q", "Q"], ["KEY_W", "W"], ["KEY_E", "E"], ["KEY_R", "R"],
   ["KEY_T", "T"], ["KEY_Y", "Y"], ["KEY_U", "U"], ["KEY_I", "I"], ["KEY_O", "O"],
   ["KEY_P", "P"], ["KEY_LEFTBRACE", "´"], ["KEY_RIGHTBRACE", "+"],
   ["KEY_ENTER", "", 1.5], ["KEY_PAGEUP", "PgUp", 1, "Page Up"]],
  [["KEY_CAPSLOCK", "Caps", 1.75, "Caps Lock"], ["KEY_A", "A"], ["KEY_S", "S"], ["KEY_D", "D"],
   ["KEY_F", "F"], ["KEY_G", "G"], ["KEY_H", "H"], ["KEY_J", "J"], ["KEY_K", "K"],
   ["KEY_L", "L"], ["KEY_SEMICOLON", "Ñ"], ["KEY_APOSTROPHE", "{"], ["KEY_BACKSLASH", "}"],
   ["KEY_ENTER", "Enter", 1.25], ["KEY_PAGEDOWN", "PgDn", 1, "Page Down"]],
  [["KEY_LEFTSHIFT", "Shift", 1.25, "Left Shift"], ["KEY_102ND", "<"], ["KEY_Z", "Z"],
   ["KEY_X", "X"], ["KEY_C", "C"], ["KEY_V", "V"], ["KEY_B", "B"], ["KEY_N", "N"],
   ["KEY_M", "M"], ["KEY_COMMA", ","], ["KEY_DOT", "."], ["KEY_SLASH", "-"],
   ["KEY_RIGHTSHIFT", "Shift", 1.75, "Right Shift"], ["KEY_UP", "↑", 1, "Up"],
   ["KEY_END", "End"]],
  [["KEY_LEFTCTRL", "Ctrl", 1.25, "Left Ctrl"], ["KEY_LEFTMETA", "Super", 1.25],
   ["KEY_LEFTALT", "Alt", 1.25], ["KEY_SPACE", "Space", 6.25], ["KEY_RIGHTALT", "AltGr"],
   ["KEY_COMPOSE", "Menu"], ["KEY_RIGHTCTRL", "Ctrl", 1, "Right Ctrl"],
   ["KEY_LEFT", "←", 1, "Left"], ["KEY_DOWN", "↓", 1, "Down"], ["KEY_RIGHT", "→", 1, "Right"]],
]

// One cell per drawn key, positioned in key units. `joinBelow` marks a cell
// whose key continues in the next row (ISO Enter), so it is drawn reaching
// down into the gap and the two halves read as one key.
var KEYBOARD_CELLS = (function() {
  var cells = []
  for (var r = 0; r < KEYBOARD_ROWS.length; r++) {
    var below = {}
    var next = KEYBOARD_ROWS[r + 1] || []
    for (var n = 0; n < next.length; n++) below[next[n][0]] = true
    var x = 0
    for (var i = 0; i < KEYBOARD_ROWS[r].length; i++) {
      var k = KEYBOARD_ROWS[r][i]
      var w = k[2] || 1
      cells.push({ key: k[0], label: k[1], x: x, y: r, w: w, joinBelow: !!below[k[0]] })
      x += w
    }
  }
  return cells
})()

var KEY_LIST_NAMES = (function() {
  var names = {}
  for (var r = 0; r < KEYBOARD_ROWS.length; r++) {
    for (var i = 0; i < KEYBOARD_ROWS[r].length; i++) {
      var k = KEYBOARD_ROWS[r][i]
      var name = k[3] || k[1]
      if (name) names[k[0]] = name
    }
  }
  return names
})()

// The modifier filter. A key press counts under a modifier when that
// modifier was held; "plain" is no modifier at all.
var KEY_FILTERS = [
  { value: "all", label: "All" },
  { value: "plain", label: "Plain" },
  { value: "shift", label: "Shift" },
  { value: "altgr", label: "AltGr" },
  { value: "ctrl", label: "Ctrl" },
  { value: "super", label: "Super" },
]

var DEFAULT_MOD_BITS = { shift: 1, ctrl: 2, alt: 4, altgr: 8, super: 16 }

function keyListName(name) {
  return KEY_LIST_NAMES[name] || String(name || "").replace(/^KEY_/, "")
}

function _keyFilterAdmits(filter, mods, modBits) {
  if (filter === "plain") return mods === 0
  var bit = (modBits && modBits[filter]) || DEFAULT_MOD_BITS[filter]
  if (!bit) return true  // "all", or a filter this table does not know
  return (mods & bit) !== 0
}

// Everything the heatmap section draws, for one key_heatmap response and one
// modifier filter: the board's cells, the top keys (drawn or not), and the
// total under the filter.
//
// A cell's intensity is sqrt(count / busiest drawn key). Space alone can be a
// fifth of all presses: a linear ramp left every letter near the floor, and a
// log ramp flattened the letters into one shade. sqrt keeps E and Z apart
// with Space still on the same scale.
function keyHeatmapView(heatmap, filter, topCount) {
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

  var busiest = 0
  for (var c = 0; c < KEYBOARD_CELLS.length; c++) {
    busiest = Math.max(busiest, counts[KEYBOARD_CELLS[c].key] || 0)
  }
  var cells = []
  for (var d = 0; d < KEYBOARD_CELLS.length; d++) {
    var cell = KEYBOARD_CELLS[d]
    var n = counts[cell.key] || 0
    cells.push({
      key: cell.key, label: cell.label, x: cell.x, y: cell.y, w: cell.w,
      joinBelow: cell.joinBelow, count: n,
      intensity: busiest > 0 ? Math.sqrt(n / busiest) : 0,
      hover: keyListName(cell.key) + " · " + formatKeyCount(n)
        + (total > 0 ? " · " + formatKeyShare(n / total) : ""),
    })
  }

  var names = Object.keys(counts)
  names.sort(function(a, b) { return counts[b] - counts[a] || (a < b ? -1 : a > b ? 1 : 0) })
  var top = []
  for (var t = 0; t < names.length && t < (topCount || 10); t++) {
    top.push({
      name: names[t],
      label: keyListName(names[t]),
      share: formatKeyShare(counts[names[t]] / total),
    })
  }

  return { cells: cells, top: top, total: total,
           units: KEYBOARD_UNITS, rows: KEYBOARD_ROWS.length }
}

function formatKeyCount(count) {
  return Number(count || 0).toLocaleString()
}

function formatKeyShare(share) {
  var pct = 100 * (share || 0)
  if (pct <= 0) return "0%"
  if (pct < 0.1) return "<0.1%"
  return (pct < 10 ? pct.toFixed(1) : String(Math.round(pct))) + "%"
}

function formatKeyTotal(total, filter) {
  var presses = total > 0
    ? formatKeyCount(total) + (total === 1 ? " press" : " presses")
    : "No presses"
  if (filter === "plain") return presses + " without modifiers"
  for (var i = 0; i < KEY_FILTERS.length; i++) {
    if (KEY_FILTERS[i].value === filter && filter !== "all") {
      return presses + " with " + KEY_FILTERS[i].label
    }
  }
  return total > 0 ? presses : "No key presses recorded yet"
}

// Dropdown options for the keyboard filter: every keyboard seen in the
// window, plus the selected one if this window has not seen it, so the
// selection can always be read and undone.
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
