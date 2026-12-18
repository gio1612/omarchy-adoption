import QtQuick
import qs.Commons
import qs.Commons as Commons

import "StatsFormat.js" as Fmt

// The panel's colours and font in one place, handed to every section.
// Roles come from Commons.Color; hues are derived with one saturation and
// lightness taken from the theme (the urgent colour's saturation, a
// lightness that reads on the card), so they follow light and dark themes.
QtObject {
  id: root

  property color foreground: Commons.Color.foreground
  property string fontFamily: Style.font.family

  readonly property color card: Commons.Color.popups.background
  readonly property bool darkCard: Fmt.luminance(card) < 0.25
  readonly property real saturation: Math.max(0.45, Math.min(0.75, Commons.Color.urgent.hslSaturation))
  readonly property real lightness: darkCard ? 0.7 : 0.38

  // Improvement, and the keyboard side of a split.
  readonly property color good: Qt.hsla(140 / 360, saturation, lightness, 1)
  // Structure: the selected tab, hero numbers, bars, the heat ramp.
  readonly property color signal: Fmt.signalIsAccent(Commons.Color.accent, card) ? Commons.Color.accent : good
  readonly property color bad: Commons.Color.urgent
  readonly property color caution: Commons.Color.warning
  readonly property color neutral: Commons.Color.muted
  readonly property color secondary: Qt.darker(foreground, 1.3)
  readonly property color dim: Qt.darker(foreground, 1.5)
  readonly property color fill: Style.normalFill

  // A hue from StatsFormat: degrees, or "fg", "muted", "pointer".
  function hue(h) {
    if (typeof h === "number") return Qt.hsla(h / 360, saturation, lightness, 1)
    if (h === "muted") return Commons.Color.muted
    if (h === "pointer") return Qt.lighter(Commons.Color.muted, 1.35)
    return foreground
  }

  // A change's tone from StatsFormat.change.
  function tone(t) {
    return t === "good" ? good : t === "bad" ? bad : t === "caution" ? caution : secondary
  }

  // Whichever of the card's text and background colours reads better on a fill.
  function onFill(fill) {
    var text = Commons.Color.popups.text
    return Fmt.contrastRatio(text, fill) >= Fmt.contrastRatio(card, fill) ? text : card
  }
}
