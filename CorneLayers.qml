import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

import "StatsFormat.js" as Fmt

// The layer cheat sheet: the configured Vial layout drawn on the board's
// real key positions. "All" puts every layer on one picture, the base
// legend large and one coloured line per layer around it; a layer button
// shows that layer alone with each key's chord.
//
// `view` is StatsFormat.keymapView(): positions in key units, so this file
// only turns units into pixels and hues into theme colours. The board is
// stretched vertically to give each key room for its lines.
Column {
  id: root

  property var view: null
  property string error: ""
  property color foreground: Commons.Color.foreground
  property string fontFamily: Style.font.family

  property string selected: "all"
  property string hoverText: ""

  readonly property bool ok: !!view && view.ok
  readonly property bool allLayers: selected === "all" || !ok || !view.layers[selected]
  readonly property var shownLayer: allLayers ? null : view.layers[selected]
  readonly property var allCells: ok && allLayers ? view.allCells : []
  readonly property var layerCells: allLayers ? [] : (view.layerCells[selected] || [])
  readonly property int lineCount: ok ? view.above + view.below : 0

  readonly property real unit: ok && view.units > 0 ? width / view.units : 0
  readonly property int keyGap: Math.max(1, Style.space(2))
  readonly property int keyPad: Math.max(1, Style.space(2))
  readonly property int lineHeight: Math.ceil(lineMetrics.height)
  // What a long legend shrinks to before it is elided: above the key
  // heatmap's floor (caption less 4).
  readonly property int smallestText: Math.max(7, Style.font.caption - Style.space(3))
  readonly property int legendHeight: Math.ceil(legendMetrics.height)
  // Key height over key width, for each view.
  readonly property real stretch: unit <= 0 ? 1 : allLayers
    ? Math.max(1, (lineCount * lineHeight + legendHeight + 2 * keyPad + keyGap) / unit)
    : Math.max(1, (4 * lineHeight + 2 * keyPad + keyGap) / unit)

  // Layer colours share one saturation and lightness, taken from the theme
  // (the urgent colour's saturation, a lightness that reads on the card),
  // and differ in hue. Hue -1 is the theme's muted grey.
  readonly property color card: Commons.Color.popups.background
  readonly property bool darkCard: Fmt.luminance(card) < 0.25
  readonly property real layerSaturation: Math.max(0.45, Math.min(0.75,
                                                    Commons.Color.urgent.hslSaturation))
  readonly property real layerLightness: darkCard ? 0.7 : 0.38

  function hueColor(hue) {
    return hue < 0 ? Commons.Color.muted : Qt.hsla(hue / 360, layerSaturation, layerLightness, 1)
  }

  // Whichever of the card's text and background colours reads better on a fill.
  function onFill(fill) {
    var text = Commons.Color.popups.text
    return Fmt.contrastRatio(text, fill) >= Fmt.contrastRatio(card, fill) ? text : card
  }

  // A key rotated by `degrees` on the board, drawn on the stretched board:
  // its sides lean by the angle they have once stretched.
  function drawnRotation(degrees) {
    return Math.atan(Math.tan(degrees * Math.PI / 180) / stretch) * 180 / Math.PI
  }

  // Only the first unit of a key's height is stretched: a 1.5u thumb is
  // half a key taller, not half a stretched key.
  function keyHeight(h) {
    return (h - 1) * unit + unit * stretch - keyGap
  }

  // The lowest point any key reaches once drawn, rotation included.
  function boardHeight(cells) {
    let bottom = 0
    for (const c of cells) {
      const w = c.w * unit - keyGap
      const h = keyHeight(c.h)
      const t = Math.abs(drawnRotation(c.r)) * Math.PI / 180
      bottom = Math.max(bottom, c.y * unit * stretch + h / 2 + (w * Math.sin(t) + h * Math.cos(t)) / 2)
    }
    return Math.ceil(bottom)
  }

  function setHover(text, inside) {
    if (inside) hoverText = text
    else if (hoverText === text) hoverText = ""
  }

  spacing: Style.spacing.md

  FontMetrics {
    id: lineMetrics
    font.family: root.fontFamily
    font.pixelSize: Style.font.caption
  }

  FontMetrics {
    id: legendMetrics
    font.family: root.fontFamily
    font.pixelSize: Style.font.body
    font.bold: true
  }

  Text {
    width: parent.width
    visible: root.error !== ""
    textFormat: Text.PlainText
    text: root.error
    elide: Text.ElideMiddle
    color: Qt.darker(root.foreground, 1.4)
    font.family: root.fontFamily
    font.pixelSize: Style.font.caption
  }

  ButtonGroup {
    visible: root.ok
    spacing: Style.spacing.sm
    options: root.ok ? root.view.options : []
    value: root.allLayers ? "all" : root.selected
    foreground: root.foreground
    fontFamily: root.fontFamily
    fontSize: Style.font.caption
    focusable: false
    onChanged: function(value) { root.selected = value }
  }

  // Which colour is which layer, and what holds it.
  Flow {
    width: parent.width
    visible: root.ok && root.allLayers
    spacing: Style.spacing.lg

    Repeater {
      model: root.ok ? root.view.legend : []

      Row {
        required property var modelData
        spacing: Style.spacing.xs

        Rectangle {
          anchors.verticalCenter: parent.verticalCenter
          width: Style.space(10)
          height: Style.space(10)
          radius: Style.cornerRadius > 0 ? Style.space(2) : 0
          color: root.hueColor(parent.modelData.hue)
        }

        Text {
          anchors.verticalCenter: parent.verticalCenter
          textFormat: Text.PlainText
          text: parent.modelData.text
          color: Qt.darker(root.foreground, 1.2)
          font.family: root.fontFamily
          font.pixelSize: Style.font.caption
        }
      }
    }
  }

  Text {
    width: parent.width
    visible: !!root.shownLayer
    textFormat: Text.PlainText
    text: root.shownLayer ? root.shownLayer.name
      + (root.shownLayer.heldBy ? " · hold " + root.shownLayer.heldBy : "") : ""
    elide: Text.ElideRight
    color: root.shownLayer ? root.hueColor(root.shownLayer.hue) : root.foreground
    font.family: root.fontFamily
    font.pixelSize: Style.font.caption
    font.bold: true
  }

  Item {
    id: board
    width: parent.width
    visible: root.ok
    height: root.boardHeight(root.allLayers ? root.allCells : root.layerCells)

    // All layers: legend in the middle, a line per layer around it.
    Repeater {
      model: root.allCells

      Rectangle {
        id: cell
        required property var modelData

        x: modelData.x * root.unit
        y: modelData.y * root.unit * root.stretch
        width: modelData.w * root.unit - root.keyGap
        height: root.keyHeight(modelData.h)
        rotation: root.drawnRotation(modelData.r)
        radius: Style.cornerRadius > 0 ? Style.space(3) : 0
        color: modelData.held ? root.hueColor(modelData.heldHue) : Style.normalFill
        border.width: modelData.held ? 0 : Style.normalBorderWidth
        border.color: Util.alpha(root.foreground, 0.12)

        readonly property color legendColor: modelData.held ? root.onFill(color) : root.foreground

        Column {
          anchors.fill: parent
          anchors.topMargin: root.keyPad
          anchors.bottomMargin: root.keyPad
          anchors.leftMargin: 1
          anchors.rightMargin: 1

          Repeater {
            model: cell.modelData.top

            LayerLine {
              required property var modelData
              text: modelData.text
              color: root.hueColor(modelData.hue)
            }
          }

          Text {
            width: parent.width
            height: parent.height - root.lineCount * root.lineHeight
            textFormat: Text.PlainText
            text: cell.modelData.base
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
            fontSizeMode: Text.HorizontalFit
            minimumPixelSize: Style.font.caption
            color: cell.legendColor
            font.family: root.fontFamily
            font.pixelSize: Style.font.body
            font.bold: true
          }

          Repeater {
            model: cell.modelData.bottom

            LayerLine {
              required property var modelData
              required property int index
              text: cell.modelData.held && index === 0 ? cell.modelData.heldText : modelData.text
              color: cell.modelData.held ? cell.legendColor : root.hueColor(modelData.hue)
            }
          }
        }

        MouseArea {
          anchors.fill: parent
          hoverEnabled: true
          onContainsMouseChanged: root.setHover(cell.modelData.hover, containsMouse)
        }
      }
    }

    // One layer: each key's legend, and the chord it sends underneath.
    Repeater {
      model: root.layerCells

      Rectangle {
        id: layerKey
        required property var modelData

        x: modelData.x * root.unit
        y: modelData.y * root.unit * root.stretch
        width: modelData.w * root.unit - root.keyGap
        height: root.keyHeight(modelData.h)
        rotation: root.drawnRotation(modelData.r)
        radius: Style.cornerRadius > 0 ? Style.space(3) : 0
        color: modelData.holding ? root.hueColor(modelData.hue)
          : modelData.label !== "" ? Style.normalFill : "transparent"
        border.width: modelData.holding ? 0 : Style.normalBorderWidth
        border.color: Util.alpha(root.foreground, modelData.label !== "" ? 0.12 : 0.06)

        readonly property color legendColor: modelData.holding ? root.onFill(color) : root.foreground

        Column {
          anchors.fill: parent
          anchors.topMargin: root.keyPad
          anchors.bottomMargin: root.keyPad
          anchors.leftMargin: 1
          anchors.rightMargin: 1

          KeyText {
            height: parent.height - 2 * root.lineHeight
            text: layerKey.modelData.label
            color: layerKey.legendColor
            font.bold: true
          }

          KeyText {
            height: 2 * root.lineHeight
            verticalAlignment: Text.AlignTop
            text: layerKey.modelData.detail
            color: Qt.darker(layerKey.legendColor, 1.4)
          }
        }

        MouseArea {
          anchors.fill: parent
          hoverEnabled: true
          onContainsMouseChanged: root.setHover(layerKey.modelData.hover, containsMouse)
        }
      }
    }
  }

  Text {
    width: parent.width
    visible: root.ok
    textFormat: Text.PlainText
    text: root.hoverText !== "" ? root.hoverText : root.view ? root.view.source : ""
    elide: Text.ElideRight
    color: Qt.darker(root.foreground, 1.3)
    font.family: root.fontFamily
    font.pixelSize: Style.font.caption
  }

  // Up to two lines, broken between words, shrunk a little before eliding.
  // Fit only shrinks a wrapped text to fit its height, so a single word is
  // not wrapped, which lets it shrink to fit the key's width.
  component KeyText: Text {
    width: parent ? parent.width : 0
    textFormat: Text.PlainText
    horizontalAlignment: Text.AlignHCenter
    verticalAlignment: Text.AlignVCenter
    wrapMode: /[ \u200b]/.test(text) ? Text.WordWrap : Text.NoWrap
    maximumLineCount: 2
    elide: Text.ElideRight
    fontSizeMode: Text.Fit
    minimumPixelSize: root.smallestText
    font.family: root.fontFamily
    font.pixelSize: Style.font.caption
  }

  component LayerLine: Text {
    width: parent ? parent.width : 0
    height: root.lineHeight
    textFormat: Text.PlainText
    horizontalAlignment: Text.AlignHCenter
    verticalAlignment: Text.AlignVCenter
    elide: Text.ElideRight
    fontSizeMode: Text.HorizontalFit
    minimumPixelSize: root.smallestText
    font.family: root.fontFamily
    font.pixelSize: Style.font.caption
  }
}
