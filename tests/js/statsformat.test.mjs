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

const records = {
  fastest_burst_wpm: { value: 100.3, day: "2026-11-25" },
  best_keyboard_day: { value: 64.8, day: "2026-12-17" },
  best_keybind_launch_day: { value: 100.0, day: "2026-12-17" },
}

function day(d, fields = {}) {
  return { day: d, nav_keyboard: 10, nav_mouse: 5, nav_unattributed: 0, nav_keyboard_pct: 66.7,
           launch_keybind: 1, launch_panel: 1, cheatsheet: 0, wpm_avg: 50, bursts: 3, ...fields }
}

// ------------------------------------------------------------------ stats

test("statsView formats the headline numbers of a week", () => {
  const v = Fmt.statsView(weekStats, records)
  assert.equal(v.window.key, "week")
  assert.equal(v.nav.value, "81")
  assert.equal(v.launch.value, "82%")
  assert.equal(v.typing.value, "55")
  assert.equal(v.cheatsheet.value, "6×")
  assert.equal(v.cheatsheet.prev, "9× week before")
})

test("statsView names switches, launches and the unattributed count", () => {
  const v = Fmt.statsView(weekStats, records)
  assert.equal(v.nav.switches, "412 of 508 switches")
  assert.equal(v.nav.keyboard, "412 keyboard")
  assert.equal(v.nav.caption, "window switches this week · 7 unattributed, left out")
  assert.equal(v.launch.counts, "41 keybind · 9 panel")
  assert.equal(v.nav.record, "Best day 64.8% · Dec 17")
  assert.equal(v.launch.record, "Best day 100% · Dec 17")
})

test("changes compare with the previous period from prev_* fields", () => {
  const v = Fmt.statsView(weekStats)
  same({ ...v.nav.change }, { dir: 1, tone: "good", short: "↑4", line: "↑ 4 pts vs the week before" })
  same({ ...v.typing.change }, { dir: 1, tone: "good", short: "↑2", line: "↑ 2 WPM vs the week before" })
  // Fewer cheatsheet opens is better.
  same({ ...v.cheatsheet.change }, { dir: -1, tone: "good", short: "↓3", line: "↓ 3 vs the week before" })
})

test("a drop is bad, a rise in cheatsheet opens is a caution, zero is flat", () => {
  const stats = { ...weekStats, window: "today",
                  nav: { ...weekStats.nav, keyboard_pct: 70, prev_keyboard_pct: 75.4 },
                  cheatsheet: { count: 4, prev_count: 1 },
                  typing: { ...weekStats.typing, wpm_avg: 55.1, prev_wpm_avg: 55.3 } }
  const v = Fmt.statsView(stats)
  assert.equal(v.nav.change.tone, "bad")
  assert.equal(v.nav.change.line, "↓ 5 pts vs yesterday")
  assert.equal(v.cheatsheet.change.tone, "caution")
  same({ ...v.typing.change }, { dir: 0, tone: "flat", short: "→", line: "→ no change vs yesterday" })
})

test("all-time and missing previous periods say there is nothing to compare", () => {
  const all = Fmt.statsView({ ...weekStats, window: "all" })
  same({ ...all.nav.change }, { dir: 0, tone: "none", short: "", line: "" })
  assert.equal(all.cheatsheet.prev, "")
  const noPrev = Fmt.statsView({ ...weekStats, nav: { ...weekStats.nav, prev_keyboard_pct: null } })
  assert.equal(noPrev.nav.change.line, "no week before to compare")
})

test("a null share is shown as absent, never 0%", () => {
  const v = Fmt.statsView({ ...weekStats, window: "today",
                            nav: { keyboard: 0, mouse: 0, unattributed: 0,
                                   keyboard_pct: null, prev_keyboard_pct: null },
                            launch: { keybind: 0, panel: 0, keybind_pct: null, prev_keybind_pct: 100 } })
  assert.equal(v.nav.value, "—")
  assert.equal(v.nav.switches, "")
  assert.equal(v.launch.value, "—")
  assert.equal(v.launch.counts, "no app launches today")
  assert.equal(v.launch.change.line, "100% yesterday")
})

test("statsView uses the injected number formatter", () => {
  const comma = (value, decimals) =>
    (decimals === undefined ? String(value) : Number(value).toFixed(decimals)).replace(".", ",")
  assert.equal(Fmt.statsView(weekStats, records, comma).nav.record, "Best day 64,8% · Dec 17")
})

test("the best burst card compares the window's average with the record", () => {
  const b = Fmt.bestBurst(records, { ...weekStats, typing: { wpm_avg: 55.1, wpm_last: 32 } })
  assert.equal(b.value, "100.3")
  assert.equal(b.day, "Nov 25")
  assert.equal(b.share, "this week's average is 55% of it")
  assert.ok(Math.abs(b.avgFrac - 55.1 / 100.3) < 1e-9)
  assert.equal(b.lastText, "white tick = last burst (32)")
  assert.equal(Fmt.bestBurst({}, weekStats), null)
})

test("panelStatus ranks offline, loading, blocked, empty, ready", () => {
  assert.equal(Fmt.panelStatus(false, weekStats), "offline")
  assert.equal(Fmt.panelStatus(true, null), "loading")
  const blocked = { ...weekStats, input_health: { readable: 0, blocked: 20, total: 26, keyboards: 0 } }
  assert.equal(Fmt.panelStatus(true, blocked), "blocked")
  assert.equal(Fmt.panelStatus(true, { ...weekStats, has_data: false }), "empty")
  assert.equal(Fmt.panelStatus(true, weekStats), "ready")
})

test("the footer reads the input health with a dot tone", () => {
  same({ ...Fmt.footerView("ready", weekStats.input_health) },
       { tone: "good", text: "3 keyboards · 21 of 26 input devices readable · 0 blocked" })
  same({ ...Fmt.footerView("blocked", { readable: 0, blocked: 24, total: 24, keyboards: 0 }) },
       { tone: "bad", text: "0 of 24 input devices readable · 24 blocked" })
  assert.equal(Fmt.footerView("offline", null).text, "Daemon offline")
})

// ------------------------------------------------------------------ tiles

const heat = { total: 10428, top: { label: "Space", share: "13%" }, pending: false, corne: 39.9 }
const layout = { show: true, ok: true, error: false, layers: 6, day: 2 }

test("tiles carry value, unit, change and caption", () => {
  const t = Fmt.tiles(Fmt.statsView(weekStats), "ready", heat, layout)
  same(t.map(x => [x.id, x.value, x.unit, x.delta, x.caption + x.strong + x.tail]), [
    ["habits", "81%", "keyboard", "↑4", "412 of 508 switches"],
    ["typing", "55", "WPM", "↑2", "120 bursts"],
    ["keys", "10.4k", "presses", "", "top key Space · 13%"],
    ["layers", "6", "layers", "", "day 2 · 40% on Corne"],
  ])
  assert.equal(t[3].strong, "40%")
})

test("tiles show loading, offline, unreadable and no-layout states", () => {
  const view = Fmt.statsView(weekStats)
  const pending = Fmt.tiles(view, "ready", { ...heat, pending: true }, layout)
  assert.equal(pending[2].value, "…")
  assert.equal(pending[2].caption, "loading this week")
  assert.equal(pending[3].caption, "day 2 · Corne …")
  const offline = Fmt.tiles(view, "offline", heat, layout)
  same(offline.map(x => [x.value, x.caption]), [["—", ""], ["—", ""], ["—", ""], ["—", ""]])
  const broken = Fmt.tiles(view, "ready", heat, { ...layout, ok: false, error: true })
  same([broken[3].value, broken[3].unit, broken[3].caption], ["!", "unreadable", ""])
  assert.equal(Fmt.tiles(view, "ready", heat, { ...layout, show: false }).length, 3)
  const noCorne = Fmt.tiles(view, "blocked", { ...heat, corne: null }, layout)
  same(noCorne.map(x => x.value), ["—", "—", "—", "6"])
  assert.equal(noCorne[3].caption, "day 2 · Corne —")
})

test("bar label is the share with a trend arrow and a three-line tooltip", () => {
  const today = { ...weekStats, window: "today",
                  nav: { ...weekStats.nav, keyboard_pct: 61.3, prev_keyboard_pct: 64.8 },
                  typing: { ...weekStats.typing, wpm_avg: 41.7, prev_wpm_avg: 52.6 },
                  cheatsheet: { count: 0, prev_count: 3 } }
  const ready = Fmt.barLabel(true, today, undefined, true)
  assert.equal(ready.text, Fmt.GLYPH.keyboard + " 61% ↓")
  assert.ok(Math.abs(ready.frac - 0.613) < 1e-9)
  assert.equal(ready.tooltip, "Today · keyboard navigation 61%  ↓3 pts vs yesterday\n"
    + "Typing 42 WPM  ↓11 vs yesterday · cheatsheet 0×\n"
    + "Click: panel · Right-click: Corne layers")
  const flat = Fmt.barLabel(true, { ...weekStats, nav: { ...weekStats.nav, prev_keyboard_pct: null } })
  assert.equal(flat.text, Fmt.GLYPH.keyboard + " 81%")
  assert.match(flat.tooltip, /\nClick: panel$/)
  assert.equal(Fmt.barLabel(false, weekStats).text, Fmt.GLYPH.keyboard)
  assert.equal(Fmt.barLabel(false, weekStats).status, "offline")
  const empty = Fmt.barLabel(true, { ...weekStats, window: "today", nav: { keyboard_pct: null } })
  assert.equal(empty.text, Fmt.GLYPH.keyboard)
  assert.equal(empty.frac, -1)
  assert.equal(empty.tooltip, "Today · no window switches recorded yet\nClick: panel")
})

test("windowFor reads setting labels and keys, defaulting to today", () => {
  assert.equal(Fmt.windowFor("Month").key, "month")
  assert.equal(Fmt.windowFor("all").key, "all")
  assert.equal(Fmt.windowFor("This week").key, "today")
  assert.equal(Fmt.windowFor(undefined).key, "today")
  assert.equal(Fmt.cycleWindow("all", 1), "today")
  assert.equal(Fmt.cycleWindow("today", -1), "all")
})

// ---------------------------------------------------------------- history

test("sparkline keeps a zero floor so a 1 WPM change stays small", () => {
  const s = Fmt.sparkline({ series: [day("2026-12-18", { wpm_avg: 60 }), day("2026-12-19", { wpm_avg: 61 })] })
  assert.equal(s.low, 60)
  assert.equal(s.high, 61)
  assert.ok(s.ceiling > 61)
  assert.ok(Math.abs(s.points[1].y - s.points[0].y) < 0.05)
  assert.ok(s.points[1].y < 1)
  same(s.points.map(p => p.x), [0.25, 0.75])
  assert.equal(s.first, "Dec 18")
})

test("sparkline breaks on untyped days, needs two typed days, and scales bursts", () => {
  const s = Fmt.sparkline({ series: [day("a", { wpm_avg: 40, bursts: 10 }),
                                     day("b", { wpm_avg: null, bursts: 0 }),
                                     day("c", { wpm_avg: 50, bursts: 5 })] })
  assert.equal(s.points[1].y, null)
  same(s.bursts.map(b => b.h), [1, 0, 0.5])
  same([...Fmt.sparkline({ series: [day("a")] }).points], [])
})

test("the trend draws only days since `since`, with SUPER+K opens and labels", () => {
  const t = Fmt.trendView({ since: "2026-12-17", series: [
    day("2026-12-16", { nav_keyboard: null, nav_keyboard_pct: null }),
    day("2026-12-17", { nav_keyboard_pct: 64.8, cheatsheet: 3 }),
    day("2026-12-18", { nav_keyboard_pct: 41 }),
  ] })
  same(t.days.map(d => [d.label, d.value, d.low, d.cheatsheet]),
       [["Dec 17", "65", false, 3], ["today", "41", true, 0]])
  assert.equal(t.title, "KEYBOARD SHARE BY DAY")
  assert.equal(t.note, "counted since Dec 17 · 2 days so far")
  const many = Fmt.trendView({ since: "", series: Array.from({ length: 14 },
    (_, i) => day(`2026-12-${String(i + 1).padStart(2, "0")}`)) })
  same(many.days.filter(d => d.label).map(d => d.label), ["Dec 1", "Dec 8", "today"])
  assert.equal(many.title, "KEYBOARD SHARE BY DAY · LAST 14 DAYS")
})

test("a day with no attributed switches has no share", () => {
  const t = Fmt.trendView({ since: "2026-12-18", series: [day("2026-12-18", { nav_keyboard_pct: null })] })
  assert.equal(t.days[0].frac, null)
})

// ------------------------------------------------------------ key heatmap

const heatmap = (layout, keys, devices = []) => ({ window: "all", device: null, devices, total: 0,
  layout, keys, mod_bits: { shift: 1, ctrl: 2, alt: 4, altgr: 8, super: 16 } })

test("heatmap intensity is sqrt of the share of the busiest key, in five levels", () => {
  const view = Fmt.keyHeatmapView(heatmap("us", [
    { code: 57, name: "KEY_SPACE", mods: 0, count: 400 },
    { code: 18, name: "KEY_E", mods: 0, count: 100 },
    { code: 18, name: "KEY_E", mods: 1, count: 0 },
    { code: 30, name: "KEY_A", mods: 0, count: 1 },
  ]), "all", 10)
  const byKey = Object.fromEntries(view.cells.map(c => [c.key, c]))
  assert.equal(byKey.KEY_SPACE.intensity, 1)
  assert.equal(byKey.KEY_E.intensity, 0.5)
  same([byKey.KEY_SPACE.level, byKey.KEY_E.level, byKey.KEY_A.level, byKey.KEY_Z.level], [5, 3, 1, 0])
  assert.equal(view.total, 501)
})

test("heatmap modifier filter admits only presses with that modifier", () => {
  const view = Fmt.keyHeatmapView(heatmap("us", [
    { code: 30, name: "KEY_A", mods: 0, count: 5 },
    { code: 30, name: "KEY_A", mods: 1, count: 3 },
  ]), "shift", 10)
  assert.equal(view.total, 3)
  const week = Fmt.windowFor("week")
  same({ ...Fmt.keyHeadline(view.total, "shift", week) },
       { strong: "3", rest: " presses with Shift held · this week" })
  same({ ...Fmt.keyHeadline(0, "all", week) }, { strong: "", rest: "No presses recorded this week" })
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

test("top keys list the busiest first with shares and bars relative to the first", () => {
  const view = Fmt.keyHeatmapView(heatmap("us", [
    { code: 18, name: "KEY_E", mods: 0, count: 25 },
    { code: 57, name: "KEY_SPACE", mods: 0, count: 75 },
    { code: 42, name: "KEY_LEFTSHIFT", mods: 0, count: 0 },
  ]), "all", 10)
  same(view.top.map(t => [t.label, t.share, t.frac]), [["Space", "75%", 1], ["E", "25%", 1 / 3]])
})

const devices = [{ name: "Keychron K3 Pro Keyboard", count: 6217 }, { name: "DH747 W-CORNE", count: 4163 },
                 { name: "AT Translated Set 2 keyboard", count: 43 }, { name: "Video Bus", count: 5 }]

test("the Corne share divides by every keyboard's presses", () => {
  assert.ok(Math.abs(Fmt.corneShare(heatmap("us", [], devices)) - 100 * 4163 / 10428) < 1e-9)
  assert.equal(Fmt.corneShare(heatmap("us", [], devices.slice(0, 1))), null)
  assert.equal(Fmt.corneShare(null), null)
})

test("presses by keyboard name the two largest and count the rest", () => {
  const split = Fmt.keyboardSplit(heatmap("us", [], devices))
  same(split.rows.map(r => [r.label, r.share, r.tone]),
       [["Keychron K3 Pro", "60%", 0], ["DH747 W-CORNE", "40%", 1], ["2 others", "0.5%", 2]])
  same(split.segments.map(s => s.tone), [0, 1, 2, 2])
  same([...Fmt.keyboardSplit(heatmap("us", [], devices.slice(0, 1))).rows], [])
})

test("the signal colour is the accent only when it is saturated and reads on the card", () => {
  const card = { r: 0.06, g: 0.07, b: 0.08 }
  assert.equal(Fmt.signalIsAccent({ r: 0.47, g: 0.5, b: 0.52, hslSaturation: 0.05 }, card), false)
  assert.equal(Fmt.signalIsAccent({ r: 1, g: 0.85, b: 0.2, hslSaturation: 1 }, card), true)
  assert.equal(Fmt.signalIsAccent({ r: 0.2, g: 0.05, b: 0.05, hslSaturation: 0.6 }, card), false)
})

test("large counts are compacted", () => {
  assert.equal(Fmt.compactCount(9999), "9999")
  assert.equal(Fmt.compactCount(12345), "12.3k")
  assert.equal(Fmt.compactCount(345678), "346k")
  assert.equal(Fmt.compactCount(2500000), "2.5M")
})

// ------------------------------------------------------ layer cheat sheet

test("a chord draws one glyph per modifier, Alt stays the word", () => {
  assert.equal(Fmt.compactChord("Super+Shift+Enter"), "◆⇧⏎")
  assert.equal(Fmt.compactChord("Ctrl+Alt+←"), "⌃Alt←")
  assert.equal(Fmt.compactChord("AltGr+Q"), "Gr Q")
  assert.equal(Fmt.compactChord("Alt+Space"), "Alt␣")
  assert.equal(Fmt.compactChord("Alt+Tab"), "Alt⇥")
  assert.equal(Fmt.compactChord("one-shot"), "1×")
  assert.equal(Fmt.compactChord("PrtSc"), "PrtSc")
  assert.equal(Fmt.compactChord(""), "")
})

test("a legend takes the largest size that fits, then two whole-word lines, then elides", () => {
  same({ ...Fmt.fitLegend("J", 36) }, { size: 16, lines: ["J"], elided: false })
  same({ ...Fmt.fitLegend("Home", 36) }, { size: 13, lines: ["Home"], elided: false })
  same({ ...Fmt.fitLegend("PgDown", 36) }, { size: 10, lines: ["PgDown"], elided: false })
  same({ ...Fmt.fitLegend("Next tab", 36) }, { size: 10, lines: ["Next", "tab"], elided: false })
  same({ ...Fmt.fitLegend("Quake console", 36) }, { size: 10, lines: ["Quake", "console"], elided: true })
  same({ ...Fmt.fitLegend("Screenshot", 36) }, { size: 10, lines: ["Screenshot"], elided: true })
  // Never a break inside a word: a split is only ever at a space.
  for (const label of ["Next window", "Full screen", "Focus left window", "Terminal"]) {
    const fit = Fmt.fitLegend(label, 36)
    assert.equal(fit.lines.join(" "), label)
    assert.ok(fit.size >= 10)
  }
})

test("the layout's age counts the save day as day 1", () => {
  assert.equal(Fmt.layoutDay("2026-12-17", new Date(2026, 11, 18, 7, 0)), 2)
  assert.equal(Fmt.layoutDay("2026-12-18", new Date(2026, 11, 18, 23, 59)), 1)
  assert.equal(Fmt.layoutDay("", new Date()), 0)
})

const key = (row, col, label, extra = {}) => ({ row, col, label, detail: "", kind: "alpha", ...extra })
const keymap = {
  source: "/home/me/layouts/board.vil", generated: "2026-12-17", layout: "latam",
  geometry: [
    { row: 0, col: 1, x: 1.5, y: 1.375, w: 1, h: 1, r: 0 },
    { row: 0, col: 7, x: 9.5, y: 1.375, w: 1, h: 1, r: 0 },
    { row: 3, col: 4, x: 5.1, y: 4.42, w: 1, h: 1, r: 15 },
  ],
  layers: [
    { index: 0, name: "Base", role: "base", held_by: null, keys: [
      key(0, 1, "Q"), key(0, 7, "J"), key(3, 4, "Space", { detail: "hold: Nav", kind: "layer", holds: 1 })] },
    { index: 1, name: "Nav", role: "nav", held_by: "Space", keys: [
      key(0, 1, "New tab", { detail: "Ctrl+T", kind: "edit" }), key(0, 7, "↓", { kind: "nav" })] },
    { index: 2, name: "Sym", role: "sym", held_by: "right thumb", keys: [key(0, 1, "Q")] },
    { index: 4, name: "Win", role: "win", held_by: "left thumb", keys: [
      key(0, 1, "WS 1", { detail: "Super+1", kind: "wm", description: "Switch to workspace 1" }),
      key(0, 7, "Focus ↓", { detail: "Super+↓", kind: "wm", description: "Focus on below window" })] },
    { index: 5, name: "Nav 5", role: "nav", held_by: null, keys: [key(0, 1, "Home")] },
  ],
}

test("layers get chips, hues and a line naming the key that holds them", () => {
  const view = Fmt.keymapView(keymap)
  same(view.layers.map(l => [l.index, l.name, l.hue, l.how]), [
    [0, "Base", "fg", "default"], [1, "Nav", 25, "hold Space"], [2, "Sym", 280, "right thumb"],
    [4, "Win", 175, "left thumb"], [5, "Nav 5", 330, ""]])
  assert.equal(view.layers[1].line, "hold Space · 2 keys")
  assert.equal(view.layers[2].line, "right thumb · 1 key")
  same(view.layers[4 - 1].glyphs.map(g => g.glyph), ["◆"])
  same(view.layers[1].glyphs.map(g => g.name), ["Ctrl"])
  same([view.file, view.saved, view.legends], ["board.vil", "Dec 17", "Latin American"])
})

test("each position has a state: key, same as Base, falls through, held, door", () => {
  const view = Fmt.keymapView(keymap)
  const states = index => view.cells[index].map(c => [c.state, c.label, c.sub])
  same(states(1), [["key", "New tab", "⌃T"], ["key", "↓", ""], ["held", "Space", "held"]])
  same(states(2), [["same", "Q", ""], ["thru", "J", ""], ["door", "Nav", "Space"]])
  same(states(0), [["key", "Q", ""], ["key", "J", ""], ["opens", "Space", "Nav"]])
  assert.equal(view.cells[2][2].opens, 1)
  assert.equal(view.cells[0][2].hue, 25)
  assert.equal(view.cells[1][0].hue, 25)
})

test("a short Base legend rides in the corner of a different key", () => {
  const view = Fmt.keymapView(keymap)
  same(view.cells[4].map(c => c.ghost), ["Q", "J", ""])
  same(view.cells[2].map(c => c.ghost), ["", "", ""])
})

test("the readout names the key, its chord as keycaps, and every other layer", () => {
  const j = Fmt.keymapView(keymap).cells[4][1]
  same([j.badge, j.badgeHue, j.desc, [...j.caps]], ["WIN", 175, "Focus on below window", ["Super", "↓"]])
  same(j.every.map(e => [e.name, e.hue, e.label]), [["Base", "fg", "J"], ["Nav", 25, "↓"]])
})

test("the gap between the halves is capped at a quarter unit", () => {
  const view = Fmt.keymapView(keymap)
  const xs = view.cells[0].map(c => c.x)
  // The widest gap is between the thumb (x 5.1) and J (x 9.5): J now
  // starts a quarter unit after the thumb's unit.
  assert.ok(Math.abs(xs[1] - (xs[2] + 1.25)) < 1e-9)
  const t = 15 * Math.PI / 180
  const half = (Math.cos(t) + Math.sin(t)) / 2
  assert.ok(Math.abs(view.rows - (4.92 + half - 1.375)) < 1e-9)
})

test("no keymap is an empty view", () => {
  assert.equal(Fmt.keymapView(null).ok, false)
  same([...Fmt.keymapView({ layers: [], geometry: [] }).layers], [])
})
