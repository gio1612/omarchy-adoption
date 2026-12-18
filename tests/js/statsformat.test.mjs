// StatsFormat.js against protocol v2 shapes (docs/protocol.md).
// Run with `node --test tests/js/`.
import { test } from "node:test"
import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import vm from "node:vm"

const root = new URL("../../", import.meta.url)

// QML JS files open with `.pragma library` and `.import` lines, which are
// not JavaScript. Strip them and hand imports in as context globals.
function loadQmlJs(file, globals = {}) {
  const source = readFileSync(new URL(file, root), "utf8")
    .replace(/^\.pragma .*$/m, "")
    .replace(/^\.import .*$/gm, "")
  const context = vm.createContext({ ...globals })
  vm.runInContext(source, context, { filename: file })
  return context
}

// Objects built inside the vm context carry its own Array/Object prototypes,
// which deepStrictEqual rejects; compare their JSON instead.
function same(actual, expected) {
  assert.deepEqual(JSON.parse(JSON.stringify(actual)), expected)
}

const Layouts = loadQmlJs("KeyboardLayouts.js")
const Fmt = loadQmlJs("StatsFormat.js", { Layouts })

const weekStats = {
  window: "week",
  has_data: true,
  since: "2026-12-18",
  mouse_weight: 1.0,
  nav: { keyboard: 412, mouse: 96, unattributed: 7, keyboard_pct: 81.1, prev_keyboard_pct: 77.0 },
  launch: { keybind: 41, panel: 9, keybind_pct: 82.0, prev_keybind_pct: 80.5 },
  cheatsheet: { count: 6, prev_count: 9 },
  typing: { wpm_avg: 54.8, wpm_last: 61.2, bursts: 120, keystrokes: 9100, prev_wpm_avg: 53.1 },
  logging_enabled: false,
  input_health: { readable: 21, blocked: 0, total: 26, keyboards: 3 },
}

function day(d, fields = {}) {
  return { day: d, nav_keyboard: 10, nav_mouse: 5, nav_unattributed: 0, nav_keyboard_pct: 66.7,
           launch_keybind: 1, launch_panel: 1, cheatsheet: 0, wpm_avg: 50, bursts: 3, ...fields }
}

test("statsView formats the headline numbers of a week", () => {
  const v = Fmt.statsView(weekStats)
  assert.equal(v.window.key, "week")
  assert.equal(v.nav.value, "81%")
  assert.equal(v.launch.value, "82%")
  assert.equal(v.typing.value, "55")
  assert.equal(v.since, "Dec 18")
})

test("statsView names switches and the unattributed count", () => {
  const v = Fmt.statsView(weekStats)
  assert.equal(v.nav.caption,
               "412 keyboard · 96 mouse switches\n7 unattributed, not in the share")
  assert.equal(v.launch.caption, "41 keybind · 9 panel launches")
  assert.equal(v.typing.caption, "120 bursts · last burst 61 WPM")
})

test("deltas compare with the previous period from prev_* fields", () => {
  const v = Fmt.statsView(weekStats)
  same({ ...v.nav.delta }, { dir: 1, text: "+4 pts vs the previous 7 days" })
  same({ ...v.launch.delta }, { dir: 1, text: "+2 pts vs the previous 7 days" })
  same({ ...v.typing.delta }, { dir: 1, text: "+2 WPM vs the previous 7 days" })
  assert.equal(v.cheatsheet, "SUPER+K cheatsheet opened 6× · 9× the previous 7 days")
})

test("a drop reads with a minus sign and today compares with yesterday", () => {
  const stats = { ...weekStats, window: "today",
                  nav: { ...weekStats.nav, keyboard_pct: 70, prev_keyboard_pct: 75.4 } }
  const v = Fmt.statsView(stats)
  assert.equal(v.nav.delta.dir, -1)
  assert.equal(v.nav.delta.text, "\u22125 pts vs yesterday")
})

test("all-time and missing previous periods have no delta", () => {
  const all = Fmt.statsView({ ...weekStats, window: "all" })
  assert.equal(all.nav.delta, null)
  assert.equal(all.cheatsheet, "SUPER+K cheatsheet opened 6×")
  const noPrev = Fmt.statsView({ ...weekStats,
                                 nav: { ...weekStats.nav, prev_keyboard_pct: null } })
  assert.equal(noPrev.nav.delta, null)
})

test("a null share is shown as absent, never 0%", () => {
  const v = Fmt.statsView({ ...weekStats, nav: { keyboard: 0, mouse: 0, unattributed: 0,
                                                 keyboard_pct: null, prev_keyboard_pct: null } })
  assert.equal(v.nav.value, "—")
  assert.equal(v.nav.caption, "No window switches yet")
})

test("statsView uses the injected number formatter", () => {
  const comma = (value, decimals) =>
    (decimals === undefined ? String(value) : Number(value).toFixed(decimals)).replace(".", ",")
  const v = Fmt.statsView({ ...weekStats, mouse_weight: 1.5 }, comma)
  assert.match(v.nav.caption, /mouse ×1,5\n/)
})

test("panelStatus ranks offline, blocked, empty, ready", () => {
  assert.equal(Fmt.panelStatus(false, weekStats), "offline")
  const blocked = { ...weekStats, input_health: { readable: 0, blocked: 20, total: 26, keyboards: 0 } }
  assert.equal(Fmt.panelStatus(true, blocked), "blocked")
  assert.equal(Fmt.panelStatus(true, { ...weekStats, has_data: false }), "empty")
  assert.equal(Fmt.panelStatus(true, null), "empty")
  assert.equal(Fmt.panelStatus(true, weekStats), "ready")
})

test("bar label is the keyboard glyph plus one number", () => {
  const ready = Fmt.barLabel(true, weekStats)
  assert.equal(ready.text, Fmt.GLYPH.keyboard + " 81%")
  assert.match(ready.tooltip, /^Last 7 days: keyboard navigation 81%/)
  assert.equal(Fmt.barLabel(false, weekStats).text, Fmt.GLYPH.keyboard)
  assert.equal(Fmt.barLabel(false, weekStats).status, "offline")
  const empty = Fmt.barLabel(true, { ...weekStats, window: "today", nav: { keyboard_pct: null } })
  assert.equal(empty.text, Fmt.GLYPH.keyboard)
  assert.equal(empty.tooltip, "No window switches recorded today")
})

test("windowFor reads setting labels and keys, defaulting to today", () => {
  assert.equal(Fmt.windowFor("Month").key, "month")
  assert.equal(Fmt.windowFor("all").key, "all")
  assert.equal(Fmt.windowFor("This week").key, "today")
  assert.equal(Fmt.windowFor(undefined).key, "today")
})

test("sparkline keeps a zero floor so a 1 WPM change stays small", () => {
  const s = Fmt.sparkline({ series: [day("2026-12-18", { wpm_avg: 60 }), day("2026-12-19", { wpm_avg: 61 })] })
  assert.equal(s.low, 60)
  assert.equal(s.high, 61)
  assert.ok(s.ceiling > 61)
  assert.ok(Math.abs(s.points[1].y - s.points[0].y) < 0.05)
  assert.ok(s.points[1].y < 1)
})

test("sparkline breaks on untyped days and needs two typed days", () => {
  const s = Fmt.sparkline({ series: [day("a", { wpm_avg: 40 }), day("b", { wpm_avg: null }),
                                     day("c", { wpm_avg: 50 })] })
  assert.equal(s.points[1].y, null)
  same([...Fmt.sparkline({ series: [day("a")] }).points], [])
})

test("trend bars mark days before `since` as absent", () => {
  const bars = Fmt.trendBars({ since: "2026-12-18", series: [
    day("2026-12-17", { nav_keyboard: null, nav_mouse: null, nav_unattributed: null,
                        nav_keyboard_pct: null }),
    day("2026-12-18", { nav_keyboard: 0, nav_mouse: 0, nav_keyboard_pct: null }),
    day("2026-12-19", { nav_keyboard_pct: 75 }),
  ] })
  same(bars.map(b => [b.absent, b.frac]), [[true, null], [false, null], [false, 0.75]])
})

test("record cards cover the three personal bests", () => {
  const cards = Fmt.recordCards({
    fastest_burst_wpm: { value: 92.4, day: "2026-12-20" },
    best_keyboard_day: { value: 88.0, day: "2026-12-19" },
  })
  same(cards.map(c => [c.label, c.value, c.day]), [
    ["Fastest typing burst", "92 WPM", "Dec 20"],
    ["Best keyboard navigation day", "88% keyboard", "Dec 19"],
  ])
})

const heatmap = (layout, keys) => ({ window: "all", device: null, devices: [], total: 0, layout,
  keys, mod_bits: { shift: 1, ctrl: 2, alt: 4, altgr: 8, super: 16 } })

test("heatmap intensity is sqrt of the share of the busiest key", () => {
  const view = Fmt.keyHeatmapView(heatmap("us", [
    { code: 57, name: "KEY_SPACE", mods: 0, count: 400 },
    { code: 18, name: "KEY_E", mods: 0, count: 100 },
    { code: 18, name: "KEY_E", mods: 1, count: 0 },
  ]), "all", 10)
  const byKey = Object.fromEntries(view.cells.map(c => [c.key, c]))
  assert.equal(byKey.KEY_SPACE.intensity, 1)
  assert.equal(byKey.KEY_E.intensity, 0.5)
  assert.equal(byKey.KEY_Z.intensity, 0)
  assert.equal(view.total, 500)
})

test("heatmap legend has five steps naming the counts they shade", () => {
  const view = Fmt.keyHeatmapView(heatmap("us", [{ code: 57, name: "KEY_SPACE", mods: 0, count: 1600 }]),
                                  "all", 10)
  same(view.legend.map(s => [s.intensity, s.label]),
                   [[0, "1"], [0.25, "100"], [0.5, "400"], [0.75, "900"], [1, "1600"]])
  same([...Fmt.keyHeatmapView(heatmap("us", []), "all", 10).legend], [])
})

test("heatmap modifier filter admits only presses with that modifier", () => {
  const view = Fmt.keyHeatmapView(heatmap("us", [
    { code: 30, name: "KEY_A", mods: 0, count: 5 },
    { code: 30, name: "KEY_A", mods: 1, count: 3 },
  ]), "shift", 10)
  assert.equal(view.total, 3)
  assert.equal(Fmt.formatKeyTotal(view.total, "shift"), "3 presses with Shift")
})

test("the layout field picks the board, US ANSI by default", () => {
  const latam = Fmt.keyHeatmapView(heatmap("latam", []), "all", 10)
  const us = Fmt.keyHeatmapView(heatmap("us", []), "all", 10)
  const unknown = Fmt.keyHeatmapView(heatmap(null, []), "all", 10)
  const legend = (view, key) => view.cells.find(c => c.key === key)
  assert.equal(latam.layoutName, "Latin American ISO")
  assert.equal(legend(latam, "KEY_SEMICOLON").label, "Ñ")
  assert.ok(legend(latam, "KEY_102ND"))
  assert.equal(us.layoutName, "US ANSI")
  assert.equal(legend(us, "KEY_SEMICOLON").label, ";")
  assert.equal(legend(us, "KEY_102ND"), undefined)
  assert.equal(unknown.layoutName, "US ANSI")
})

test("every board row is exactly as wide as the board", () => {
  for (const layout of [Layouts.US_ANSI, Layouts.LATAM_ISO]) {
    for (const row of layout.rows) {
      const width = row.reduce((sum, k) => sum + (k[2] || 1), 0)
      assert.equal(width, layout.units, `${layout.id} row ${row[0][0]}`)
    }
  }
})

test("top keys list the busiest first with shares", () => {
  const view = Fmt.keyHeatmapView(heatmap("us", [
    { code: 18, name: "KEY_E", mods: 0, count: 25 },
    { code: 57, name: "KEY_SPACE", mods: 0, count: 75 },
    { code: 42, name: "KEY_LEFTSHIFT", mods: 0, count: 0 },
  ]), "all", 10)
  same(view.top.map(t => [t.label, t.share]), [["Space", "75%"], ["E", "25%"]])
})

test("the heatmap's hot end falls back to the text colour on a low-contrast accent", () => {
  const black = { r: 0, g: 0, b: 0 }, white = { r: 1, g: 1, b: 1 }
  const darkGrey = { r: 0.2, g: 0.2, b: 0.2 }, yellow = { r: 1, g: 0.85, b: 0.2 }
  assert.equal(Math.round(Fmt.contrastRatio(black, white)), 21)
  assert.equal(Fmt.heatHotColor(yellow, white, black), yellow)
  assert.equal(Fmt.heatHotColor(darkGrey, white, black), white)
})

test("large counts are compacted", () => {
  assert.equal(Fmt.compactCount(9999), "9999")
  assert.equal(Fmt.compactCount(12345), "12.3k")
  assert.equal(Fmt.compactCount(345678), "346k")
  assert.equal(Fmt.compactCount(2500000), "2.5M")
})

// ------------------------------------------------------ layer cheat sheet

const key = (row, col, label, extra = {}) => ({ row, col, label, detail: "", kind: "alpha", ...extra })
const keymap = {
  source: "/home/me/layouts/board.vil", generated: "2026-12-17", layout: "latam",
  geometry: [
    { row: 0, col: 1, x: 1.5, y: 1.375, w: 1, h: 1, r: 0 },
    { row: 3, col: 4, x: 5.1, y: 4.42, w: 1, h: 1, r: 15 },
  ],
  layers: [
    { index: 0, name: "Base", role: "base", held_by: null, keys: [
      key(0, 1, "Q"), key(3, 4, "Space", { detail: "hold: Nav", kind: "layer", holds: 1 })] },
    { index: 1, name: "Nav", role: "nav", held_by: "Space", keys: [key(0, 1, "New tab")] },
    { index: 2, name: "Sym", role: "sym", held_by: "right thumb", keys: [key(0, 1, "Q")] },
    { index: 4, name: "Win", role: "win", held_by: "left thumb", keys: [
      key(0, 1, "WS 1", { detail: "Super+1", description: "Switch to workspace 1" })] },
    { index: 5, name: "Nav 5", role: "nav", held_by: null, keys: [key(0, 1, "Home")] },
  ],
}

test("the all-layers cell puts window and nav lines above the legend, the rest below", () => {
  const view = Fmt.keymapView(keymap)
  const q = view.allCells[0]
  assert.equal(q.base, "Q")
  same(q.top, [{ text: "WS 1", hue: 175 }, { text: "New tab", hue: 25 }])
  // Sym repeats the base legend there, so its line stays blank.
  same(q.bottom, [{ text: "", hue: 280 }, { text: "Home", hue: 330 }])
  assert.equal(q.hover, "Base: Q · Nav: New tab · Sym: Q · "
    + "Win: Switch to workspace 1 (Super+1) · Nav 5: Home")
})

test("a key that holds a layer takes its colour and says so", () => {
  const space = Fmt.keymapView(keymap).allCells[1]
  same({ held: space.held, heldHue: space.heldHue, heldText: space.heldText },
       { held: true, heldHue: 25, heldText: "Nav" })
  assert.ok(space.top.every(line => line.text === ""))
})

test("one layer at a time marks the key that holds it", () => {
  const view = Fmt.keymapView(keymap)
  same(view.layerCells[1].map(c => [c.label, c.detail, c.holding]),
       [["New tab", "", false], ["Space", "held", true]])
  same(view.layerCells[4].map(c => [c.label, c.detail]), [["WS 1", "Super+\u200b1"], ["", ""]])
  same(view.options.map(o => o.value), ["all", "0", "1", "2", "4", "5"])
  same(view.legend.map(l => l.text),
       ["Nav · Space", "Sym · right thumb", "Win · left thumb", "Nav 5"])
  assert.equal(view.source, "board.vil · 2026-12-17")
})

test("the board spans the keys, rotated thumbs included", () => {
  const view = Fmt.keymapView(keymap)
  const t = 15 * Math.PI / 180
  const half = (Math.cos(t) + Math.sin(t)) / 2
  assert.ok(Math.abs(view.allCells[0].x - 0) < 1e-9)
  assert.ok(Math.abs(view.units - (5.6 + half - 1.5)) < 1e-9)
  assert.ok(Math.abs(view.rows - (4.92 + half - 1.375)) < 1e-9)
})

test("no keymap is an empty view", () => {
  assert.equal(Fmt.keymapView(null).ok, false)
  same(Fmt.keymapView({ layers: [], geometry: [] }).allCells, [])
})
