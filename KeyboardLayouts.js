.pragma library

// Keyboards the heatmap can draw. Each row lists its keys left to right as
// [evdev name, legend, width in key units, list name]; the list name is how
// the key reads in the top-keys list where the legend is ambiguous (two
// Shifts) or abbreviated. Every row is `units` wide. ISO Enter spans two
// rows, so it is listed in both; its upper half carries no legend.

var US_ANSI = {
  id: "us",
  name: "US ANSI",
  units: 16,
  rows: [
    [["KEY_ESC", "Esc", 1, "Escape"], ["KEY_F1", "F1"], ["KEY_F2", "F2"], ["KEY_F3", "F3"],
     ["KEY_F4", "F4"], ["KEY_F5", "F5"], ["KEY_F6", "F6"], ["KEY_F7", "F7"], ["KEY_F8", "F8"],
     ["KEY_F9", "F9"], ["KEY_F10", "F10"], ["KEY_F11", "F11"], ["KEY_F12", "F12"],
     ["KEY_SYSRQ", "Prt", 1, "Print Screen"], ["KEY_INSERT", "Ins", 1, "Insert"],
     ["KEY_DELETE", "Del", 1, "Delete"]],
    [["KEY_GRAVE", "`"], ["KEY_1", "1"], ["KEY_2", "2"], ["KEY_3", "3"], ["KEY_4", "4"],
     ["KEY_5", "5"], ["KEY_6", "6"], ["KEY_7", "7"], ["KEY_8", "8"], ["KEY_9", "9"],
     ["KEY_0", "0"], ["KEY_MINUS", "-"], ["KEY_EQUAL", "="],
     ["KEY_BACKSPACE", "Bksp", 2, "Backspace"], ["KEY_HOME", "Home"]],
    [["KEY_TAB", "Tab", 1.5], ["KEY_Q", "Q"], ["KEY_W", "W"], ["KEY_E", "E"], ["KEY_R", "R"],
     ["KEY_T", "T"], ["KEY_Y", "Y"], ["KEY_U", "U"], ["KEY_I", "I"], ["KEY_O", "O"],
     ["KEY_P", "P"], ["KEY_LEFTBRACE", "["], ["KEY_RIGHTBRACE", "]"],
     ["KEY_BACKSLASH", "\\", 1.5], ["KEY_PAGEUP", "PgUp", 1, "Page Up"]],
    [["KEY_CAPSLOCK", "Caps", 1.75, "Caps Lock"], ["KEY_A", "A"], ["KEY_S", "S"], ["KEY_D", "D"],
     ["KEY_F", "F"], ["KEY_G", "G"], ["KEY_H", "H"], ["KEY_J", "J"], ["KEY_K", "K"],
     ["KEY_L", "L"], ["KEY_SEMICOLON", ";"], ["KEY_APOSTROPHE", "'"],
     ["KEY_ENTER", "Enter", 2.25], ["KEY_PAGEDOWN", "PgDn", 1, "Page Down"]],
    [["KEY_LEFTSHIFT", "Shift", 2.25, "Left Shift"], ["KEY_Z", "Z"], ["KEY_X", "X"],
     ["KEY_C", "C"], ["KEY_V", "V"], ["KEY_B", "B"], ["KEY_N", "N"], ["KEY_M", "M"],
     ["KEY_COMMA", ","], ["KEY_DOT", "."], ["KEY_SLASH", "/"],
     ["KEY_RIGHTSHIFT", "Shift", 1.75, "Right Shift"], ["KEY_UP", "↑", 1, "Up"],
     ["KEY_END", "End"]],
    [["KEY_LEFTCTRL", "Ctrl", 1.25, "Left Ctrl"], ["KEY_LEFTMETA", "Super", 1.25],
     ["KEY_LEFTALT", "Alt", 1.25], ["KEY_SPACE", "Space", 6.25],
     ["KEY_RIGHTALT", "Alt", 1, "Right Alt"], ["KEY_COMPOSE", "Menu"],
     ["KEY_RIGHTCTRL", "Ctrl", 1, "Right Ctrl"], ["KEY_LEFT", "←", 1, "Left"],
     ["KEY_DOWN", "↓", 1, "Down"], ["KEY_RIGHT", "→", 1, "Right"]],
  ],
}

// Spanish (Latin American), ISO.
var LATAM_ISO = {
  id: "latam",
  name: "Latin American ISO",
  units: 16,
  rows: [
    US_ANSI.rows[0],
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
  ],
}

// xkb layout name, as the daemon reports it, to the board drawn for it.
// Anything unknown, or no layout at all, draws the US board.
var BY_XKB = { us: US_ANSI, latam: LATAM_ISO }

function forXkb(name) {
  var key = String(name || "").toLowerCase().split(/[,(\s]/)[0]
  return BY_XKB[key] || US_ANSI
}

// One cell per drawn key, positioned in key units. `joinBelow` marks a cell
// whose key continues in the next row (ISO Enter), so the two halves are
// drawn as one key.
function cells(layout) {
  var out = []
  var rows = layout.rows
  for (var r = 0; r < rows.length; r++) {
    var below = {}
    var next = rows[r + 1] || []
    for (var n = 0; n < next.length; n++) below[next[n][0]] = true
    var x = 0
    for (var i = 0; i < rows[r].length; i++) {
      var k = rows[r][i]
      var w = k[2] || 1
      out.push({ key: k[0], label: k[1], x: x, y: r, w: w, joinBelow: !!below[k[0]] })
      x += w
    }
  }
  return out
}

function listNames(layout) {
  var names = {}
  for (var r = 0; r < layout.rows.length; r++) {
    for (var i = 0; i < layout.rows[r].length; i++) {
      var k = layout.rows[r][i]
      var name = k[3] || k[1]
      if (name) names[k[0]] = name
    }
  }
  return names
}
