import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

import "StatsFormat.js" as Fmt

// Per-key press heatmap: the board for the reported layout, each key shaded
// by how often it was pressed, with a modifier filter, a keyboard selector,
// a five-step legend, and the most-pressed keys underneath.
//
// `view` is StatsFormat.keyHeatmapView(): {cells, top, total, legend, units,
// rows}. Each cell carries its position in key units and an intensity 0..1,
// so this file only turns units into pixels and intensity into colour.
Column {
  id: root

  property var view: null
  property var filters: []
  property string filter: "all"
  property var deviceOptions: []
  property string device: ""
  property string caption: ""
  property color foreground: Commons.Color.foreground
  property string fontFamily: Style.font.family

  signal filterSelected(string value)
  signal deviceSelected(string value)

  readonly property var cells: view ? view.cells : []
  readonly property var topKeys: view ? view.top : []
  readonly property var legend: view ? view.legend : []
  readonly property real unit: view && view.units > 0 ? width / view.units : 0
  readonly property int keyGap: Math.max(1, Style.space(2))
  property string hoverText: ""

  // One ramp from just above the card's background up to the hot colour, so
  // the coldest pressed key still reads as a key. The hot end is the accent
  // unless the theme's accent is too close to the card to read. A key never
  // pressed stays at the panel's neutral fill.
  readonly property color hotColor: Fmt.heatHotColor(
    Commons.Color.accent, Commons.Color.popups.text, Commons.Color.popups.background)
  readonly property color coldColor: Util.mix(Commons.Color.popups.background, hotColor, 0.14)

  function rampColor(intensity) {
    return Util.mix(coldColor, hotColor, intensity)
  }

  // Whichever of the card's text and background colours contrasts more with
  // the key, so its legend stays readable at both ends of the ramp.
  function legendColor(fill) {
    var text = Commons.Color.popups.text
    var back = Commons.Color.popups.background
    return Fmt.contrastRatio(text, fill) >= Fmt.contrastRatio(back, fill) ? text : back
  }

  spacing: Style.spacing.md

  Dropdown {
    width: parent.width
    visible: root.deviceOptions.length > 1
    showLabel: false
    options: root.deviceOptions
    value: root.device
    fontFamily: root.fontFamily
    onChanged: function(value) { root.deviceSelected(value) }
  }

  Row {
    id: filterRow
    width: parent.width
    spacing: Style.spacing.sm

    Repeater {
      model: root.filters

      Button {
        required property var modelData
        width: Math.floor((filterRow.width - filterRow.spacing * (root.filters.length - 1))
                          / root.filters.length)
        text: modelData.label
        selected: modelData.value === root.filter
        bordered: true
        horizontalPadding: Style.spacing.sm
        verticalPadding: Style.spacing.xs
        fontSize: Style.font.caption
        fontFamily: root.fontFamily
        foreground: root.foreground
        onClicked: root.filterSelected(modelData.value)
      }
    }
  }

  Item {
    id: board
    width: parent.width
    height: root.view ? root.view.rows * root.unit - root.keyGap : 0

    Repeater {
      model: root.cells

      Rectangle {
        id: key
        required property var modelData

        x: modelData.x * root.unit
        y: modelData.y * root.unit
        width: modelData.w * root.unit - root.keyGap
        height: root.unit - (modelData.joinBelow ? 0 : root.keyGap)
        radius: Style.cornerRadius > 0 ? Style.space(2) : 0
        color: modelData.count > 0 ? root.rampColor(modelData.intensity) : Style.normalFill

        Text {
          anchors.fill: parent
          anchors.leftMargin: 1
          anchors.rightMargin: 1
          horizontalAlignment: Text.AlignHCenter
          verticalAlignment: Text.AlignVCenter
          textFormat: Text.PlainText
          text: key.modelData.label
          color: key.modelData.count > 0
            ? root.legendColor(key.color) : Util.alpha(root.foreground, 0.4)
          font.family: root.fontFamily
          font.pixelSize: Style.font.caption
          fontSizeMode: Text.HorizontalFit
          minimumPixelSize: Math.max(6, Style.font.caption - Style.space(4))
        }

        MouseArea {
          anchors.fill: parent
          hoverEnabled: true
          onContainsMouseChanged: {
            if (containsMouse) root.hoverText = key.modelData.hover
            else if (root.hoverText === key.modelData.hover) root.hoverText = ""
          }
        }
      }
    }
  }

  Item {
    width: parent.width
    height: Math.max(captionText.implicitHeight, legendRow.height)

    Text {
      id: captionText
      anchors.left: parent.left
      anchors.right: legendRow.left
      anchors.rightMargin: Style.spacing.lg
      anchors.verticalCenter: parent.verticalCenter
      textFormat: Text.PlainText
      text: root.hoverText !== "" ? root.hoverText : root.caption
      elide: Text.ElideRight
      color: Qt.darker(root.foreground, 1.3)
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
    }

    // Presses per key that each shade stands for.
    Row {
      id: legendRow
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      spacing: Style.spacing.md
      visible: root.legend.length > 0

      Repeater {
        model: root.legend

        Row {
          required property var modelData
          spacing: Style.spacing.xs

          Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            width: Style.space(10)
            height: Style.space(10)
            radius: Style.cornerRadius > 0 ? Style.space(2) : 0
            color: root.rampColor(parent.modelData.intensity)
          }

          Text {
            anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            text: parent.modelData.label
            color: Qt.darker(root.foreground, 1.3)
            font.family: root.fontFamily
            font.pixelSize: Style.font.caption
          }
        }
      }
    }
  }

  // Most-pressed keys under the filter, keys off the drawing included
  // (numpad, media keys), in two columns of five. Share only: the count
  // is one hover away, and a count column squeezed out the names.
  Grid {
    id: topGrid
    width: parent.width
    visible: root.topKeys.length > 0
    columns: 2
    columnSpacing: Style.spacing.xl
    rowSpacing: Style.spacing.xs
    flow: Grid.TopToBottom
    rows: Math.ceil(root.topKeys.length / 2)

    Repeater {
      model: root.topKeys

      Item {
        required property var modelData
        required property int index
        width: (topGrid.width - topGrid.columnSpacing) / 2
        height: name.implicitHeight

        Text {
          id: name
          anchors.left: parent.left
          anchors.right: figures.left
          anchors.rightMargin: Style.spacing.sm
          textFormat: Text.PlainText
          text: (parent.index + 1) + ". " + parent.modelData.label
          elide: Text.ElideRight
          color: root.foreground
          font.family: root.fontFamily
          font.pixelSize: Style.font.caption
        }

        Text {
          id: figures
          anchors.right: parent.right
          textFormat: Text.PlainText
          text: parent.modelData.share
          color: Qt.darker(root.foreground, 1.4)
          font.family: root.fontFamily
          font.pixelSize: Style.font.caption
        }
      }
    }
  }
}
