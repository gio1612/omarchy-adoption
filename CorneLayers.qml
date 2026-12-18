import QtQuick
import qs.Commons
import qs.Ui

import "StatsFormat.js" as Fmt

// The layer cheat sheet: the configured Vial layout drawn on the board's
// real key positions, one layer at a time. A key's label is coloured by
// what it does, the line under it is the chord it sends, and a key that
// holds another layer is a door to it. The readout under the board names
// the pointed key in full, its chord, and what it is on every layer.
//
// `view` is StatsFormat.keymapView(): positions in key units and one state
// per position and layer, so this file only turns units into pixels and
// states into fills.
Column {
  id: root

  required property Tokens tokens
  property var view: null
  property string error: ""
  property string path: ""

  property int selected: 0
  property var hovered: null

  readonly property bool ok: !!view && view.ok && error === ""
  readonly property var shownLayer: {
    if (!ok) return null
    for (let i = 0; i < view.layers.length; i++) if (view.layers[i].index === selected) return view.layers[i]
    return view.layers[0]
  }
  readonly property var cells: shownLayer ? view.cells[shownLayer.index] : []
  readonly property var sizes: [Style.font.heading, Style.font.subtitle, Style.font.bodySmall, Style.font.caption]

  readonly property real unit: ok && view.units > 0 ? width / view.units : 0
  readonly property int keyHeight: Style.space(52)
  readonly property real stretch: unit > 0 ? keyHeight / unit : 1
  readonly property int keyGap: Math.max(1, Style.space(2))
  // Room a legend leaves inside its key. Unrounded: a rounded 4 px costs
  // the sixth character of a line on a scaled font.
  readonly property real textInset: Style.spaceReal(3)

  // The next or previous layer, wrapping around.
  function cycle(step) {
    if (!ok) return
    var at = view.layers.indexOf(shownLayer)
    selected = view.layers[(at + step + view.layers.length) % view.layers.length].index
  }

  // A key rotated by `degrees` on the board, drawn on the stretched board:
  // its sides lean by the angle they have once stretched.
  function drawnRotation(degrees) {
    return Math.atan(Math.tan(degrees * Math.PI / 180) / stretch) * 180 / Math.PI
  }

  // Only the first unit of a key's height is stretched: a 1.5u thumb is
  // half a key taller, not half a stretched key.
  function capHeight(h) {
    return (h - 1) * unit + keyHeight - keyGap
  }

  // The lowest point any key reaches once drawn, rotation included.
  function boardHeight(list) {
    var bottom = 0
    for (var i = 0; i < list.length; i++) {
      var c = list[i]
      var w = c.w * unit - keyGap
      var h = capHeight(c.h)
      var t = Math.abs(drawnRotation(c.r)) * Math.PI / 180
      bottom = Math.max(bottom, c.y * keyHeight + h / 2 + (w * Math.sin(t) + h * Math.cos(t)) / 2)
    }
    return Math.ceil(bottom)
  }

  function setHover(cell, inside) {
    if (inside) hovered = cell
    else if (hovered === cell) hovered = null
  }

  spacing: Style.space(12)

  onSelectedChanged: hovered = null

  // The layout file can't be read.
  BorderSurface {
    width: parent.width
    visible: root.error !== ""
    height: errorColumn.implicitHeight + 2 * Style.spacing.xl
    radius: Style.cornerRadius
    color: root.tokens.fill

    PanelText {
      id: errorIcon
      x: Style.spacing.xl
      y: Style.spacing.xl
      tokens: root.tokens
      text: Fmt.GLYPH.alert
      color: root.tokens.secondary
      font.pixelSize: Style.font.heading
    }

    Column {
      id: errorColumn
      anchors.left: errorIcon.right
      anchors.leftMargin: Style.spacing.xl
      anchors.right: parent.right
      anchors.rightMargin: Style.spacing.xl
      y: Style.spacing.xl
      spacing: Style.spacing.sm

      PanelText {
        width: parent.width
        tokens: root.tokens
        text: "Can't read the layout file"
        font.pixelSize: Style.font.body
        font.bold: true
      }

      PanelText {
        width: parent.width
        tokens: root.tokens
        text: root.error
        wrapMode: Text.WordWrap
        color: Qt.darker(root.tokens.foreground, 1.2)
        font.pixelSize: Style.font.bodySmall
      }

      PanelText {
        width: parent.width
        tokens: root.tokens
        text: root.path
        wrapMode: Text.WrapAnywhere
        font.family: "monospace"
      }

      PanelText {
        width: parent.width
        tokens: root.tokens
        text: "Set \u201cVial layout file (.vil)\u201d in the widget's settings. "
          + "The file is read again every 10 s while this tab is open."
        wrapMode: Text.WordWrap
        color: Qt.darker(root.tokens.foreground, 1.2)
        font.pixelSize: Style.font.bodySmall
      }
    }
  }

  // Layer chips: name and what holds it.
  Row {
    id: chips
    width: parent.width
    visible: root.ok
    spacing: Style.space(6)

    Repeater {
      model: root.ok ? root.view.layers : []

      BorderSurface {
        id: chip
        required property var modelData
        readonly property bool current: root.shownLayer === modelData

        width: (chips.width - chips.spacing * (root.view.layers.length - 1)) / root.view.layers.length
        height: Style.space(40)
        radius: Style.cornerRadius
        color: current ? Util.alpha(root.tokens.foreground, 2 * Style.hoverFillAlpha)
          : chipMouse.containsMouse ? Util.alpha(root.tokens.foreground, Style.hoverFillAlpha)
          : root.tokens.fill

        Column {
          x: Style.space(8)
          anchors.verticalCenter: parent.verticalCenter
          width: parent.width - 2 * x
          spacing: Style.space(1)

          Row {
            spacing: Style.space(5)

            Rectangle {
              anchors.verticalCenter: parent.verticalCenter
              width: Style.space(8)
              height: width
              radius: Style.cornerRadius > 0 ? Style.space(2) : 0
              color: root.tokens.hue(chip.modelData.hue)
            }

            PanelText {
              tokens: root.tokens
              text: chip.modelData.name
              font.pixelSize: Style.font.bodySmall
              font.bold: true
            }
          }

          PanelText {
            width: parent.width
            tokens: root.tokens
            text: chip.modelData.how
            elide: Text.ElideRight
            color: root.tokens.secondary
          }
        }

        MouseArea {
          id: chipMouse
          anchors.fill: parent
          hoverEnabled: true
          cursorShape: Qt.PointingHandCursor
          onClicked: root.selected = chip.modelData.index
        }
      }
    }
  }

  // The selected layer and the chord glyphs it uses.
  Item {
    width: parent.width
    height: layerLine.implicitHeight
    visible: root.ok

    Row {
      id: layerLine
      width: parent.width - glyphLegend.implicitWidth - Style.space(12)
      spacing: Style.space(6)

      Rectangle {
        visible: !!root.shownLayer && root.shownLayer.index !== 0
        anchors.verticalCenter: parent.verticalCenter
        width: Style.space(8)
        height: width
        radius: Style.cornerRadius > 0 ? Style.space(2) : 0
        color: root.shownLayer ? root.tokens.hue(root.shownLayer.hue) : "transparent"
      }

      PanelText {
        id: layerName
        tokens: root.tokens
        text: root.shownLayer ? root.shownLayer.name : ""
        color: root.shownLayer ? root.tokens.hue(root.shownLayer.hue) : root.tokens.foreground
        font.bold: true
      }

      PanelText {
        width: Math.min(implicitWidth, layerLine.width - layerName.implicitWidth - 2 * layerLine.spacing
                        - Style.space(8))
        tokens: root.tokens
        text: !root.shownLayer ? "" : root.shownLayer.index === 0
          ? "· a filled key holds a layer: tap for its legend, hold for the layer"
          : "· " + root.shownLayer.line
        elide: Text.ElideRight
        color: root.tokens.secondary
      }
    }

    Row {
      id: glyphLegend
      anchors.right: parent.right
      spacing: Style.space(10)

      Repeater {
        model: root.shownLayer ? root.shownLayer.glyphs : []

        Row {
          id: glyphEntry
          required property var modelData
          spacing: Style.space(4)

          PanelText {
            tokens: root.tokens
            text: glyphEntry.modelData.glyph
          }

          PanelText {
            tokens: root.tokens
            text: glyphEntry.modelData.name
            color: root.tokens.secondary
          }
        }
      }
    }
  }

  Item {
    id: board
    width: parent.width
    visible: root.ok
    height: root.boardHeight(root.cells)

    Repeater {
      model: root.cells

      Rectangle {
        id: keyCap
        required property var modelData

        readonly property var cell: modelData
        readonly property color hue: root.tokens.hue(cell.hue)
        readonly property bool filled: cell.state === "held" || cell.state === "opens"
        readonly property bool door: cell.state === "door"
        readonly property bool defined: cell.state === "key" || cell.state === "same"
        readonly property var fit: defined || cell.state === "thru"
          ? Fmt.fitLegend(cell.label, width - root.textInset, root.sizes) : null
        readonly property bool ghost: cell.ghost !== "" && !!fit && fit.lines.length === 1
        readonly property color legendColor: cell.state === "same" ? root.tokens.secondary
          : cell.state === "thru" ? root.tokens.neutral : hue
        readonly property color fillText: root.tokens.onFill(hue)

        x: cell.x * root.unit
        y: cell.y * root.keyHeight
        width: cell.w * root.unit - root.keyGap
        height: root.capHeight(cell.h)
        rotation: root.drawnRotation(cell.r)
        radius: Style.cornerRadius > 0 ? Style.space(4) : 0
        color: filled ? hue : door ? Util.alpha(hue, 0.16) : defined ? root.tokens.fill : "transparent"
        border.width: filled ? 0 : Style.normalBorderWidth
        border.color: door ? Util.alpha(hue, 0.55)
          : Util.alpha(root.tokens.foreground, defined ? 0.12 : 0.07)

        PanelText {
          visible: keyCap.ghost
          x: Style.space(3)
          y: Style.space(1)
          tokens: root.tokens
          text: keyCap.cell.ghost
          color: root.tokens.neutral
        }

        Column {
          anchors.centerIn: parent
          anchors.verticalCenterOffset: keyCap.ghost ? Style.space(3) : 0
          width: parent.width - root.textInset
          spacing: 0

          PanelText {
            width: parent.width
            visible: !!keyCap.fit
            tokens: root.tokens
            text: keyCap.fit ? keyCap.fit.lines[0] : ""
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight
            color: keyCap.legendColor
            font.pixelSize: keyCap.fit ? keyCap.fit.size : Style.font.caption
            font.bold: keyCap.defined
          }

          PanelText {
            width: parent.width
            visible: !!keyCap.fit && keyCap.fit.lines.length > 1
            tokens: root.tokens
            text: visible ? keyCap.fit.lines[1] : ""
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight
            color: keyCap.legendColor
            font.pixelSize: keyCap.fit ? keyCap.fit.size : Style.font.caption
            font.bold: keyCap.defined
          }

          PanelText {
            width: parent.width
            visible: keyCap.defined && keyCap.cell.sub !== ""
            topPadding: Style.space(2)
            tokens: root.tokens
            text: keyCap.cell.sub
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight
            color: root.tokens.secondary
          }

          PanelText {
            width: parent.width
            visible: keyCap.filled || keyCap.door
            tokens: root.tokens
            text: keyCap.cell.label
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight
            color: keyCap.filled ? keyCap.fillText : keyCap.hue
            font.pixelSize: Style.font.bodySmall
            font.bold: true
          }

          PanelText {
            width: parent.width
            visible: keyCap.filled || keyCap.door
            tokens: root.tokens
            text: keyCap.cell.sub
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight
            color: keyCap.filled ? keyCap.fillText : root.tokens.secondary
          }
        }

        Rectangle {
          anchors.fill: parent
          visible: keyMouse.containsMouse
          radius: parent.radius
          color: "transparent"
          border.width: Style.space(2)
          border.color: root.tokens.foreground
        }

        MouseArea {
          id: keyMouse
          anchors.fill: parent
          hoverEnabled: true
          cursorShape: keyCap.cell.opens >= 0 ? Qt.PointingHandCursor : Qt.ArrowCursor
          onContainsMouseChanged: root.setHover(keyCap.cell, containsMouse)
          onClicked: if (keyCap.cell.opens >= 0) root.selected = keyCap.cell.opens
        }
      }
    }
  }

  // What each label colour means.
  Item {
    width: parent.width
    height: kinds.implicitHeight
    visible: root.ok

    Row {
      id: kinds
      spacing: Style.space(12)

      Repeater {
        model: [
          { hue: 175, text: "windows, apps" },
          { hue: 25, text: "move, edit" },
          { hue: 280, text: "symbols" },
          { hue: 215, text: "numbers, F-keys" },
          { hue: "pointer", text: "pointer" },
        ]

        Row {
          id: kind
          required property var modelData
          spacing: Style.space(4)

          Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            width: Style.space(8)
            height: width
            radius: Style.cornerRadius > 0 ? Style.space(2) : 0
            color: root.tokens.hue(kind.modelData.hue)
          }

          PanelText {
            tokens: root.tokens
            text: kind.modelData.text
            color: root.tokens.secondary
          }
        }
      }
    }

    PanelText {
      anchors.right: parent.right
      tokens: root.tokens
      text: root.shownLayer && root.shownLayer.index === 0 ? "filled = holds a layer" : "corner letter = Base key"
      color: root.tokens.dim
    }
  }

  // Two lines, always reserved, so the board never moves.
  BorderSurface {
    id: readout
    width: parent.width
    visible: root.ok
    height: Style.space(50)
    radius: Style.cornerRadius
    color: root.tokens.fill

    readonly property var cell: root.hovered
    readonly property int padX: Style.space(12)

    Column {
      x: readout.padX
      width: parent.width - 2 * readout.padX
      anchors.verticalCenter: parent.verticalCenter
      spacing: Style.space(4)

      Item {
        width: parent.width
        height: Math.max(idleLine.implicitHeight, badge.height, caps.implicitHeight)

        PanelText {
          id: idleLine
          visible: !readout.cell
          width: parent.width
          anchors.verticalCenter: parent.verticalCenter
          tokens: root.tokens
          text: "Point at a key for its full name, its chord and what it is on every layer."
          elide: Text.ElideRight
          color: root.tokens.secondary
          font.pixelSize: Style.font.bodySmall
        }

        Rectangle {
          id: badge
          visible: !!readout.cell
          anchors.verticalCenter: parent.verticalCenter
          width: badgeText.implicitWidth + Style.space(10)
          height: badgeText.implicitHeight + Style.space(2)
          radius: Style.cornerRadius > 0 ? Style.space(3) : 0
          color: readout.cell ? root.tokens.hue(readout.cell.badgeHue) : "transparent"

          PanelText {
            id: badgeText
            anchors.centerIn: parent
            tokens: root.tokens
            text: readout.cell ? readout.cell.badge : ""
            color: root.tokens.onFill(badge.color)
            font.bold: true
          }
        }

        PanelText {
          visible: !!readout.cell
          anchors.left: badge.right
          anchors.leftMargin: Style.space(8)
          anchors.right: caps.left
          anchors.rightMargin: Style.space(8)
          anchors.verticalCenter: parent.verticalCenter
          tokens: root.tokens
          text: readout.cell ? readout.cell.desc : ""
          elide: Text.ElideRight
          font.pixelSize: Style.font.bodySmall
        }

        // The chord as keycaps: [Super] + [↓].
        Row {
          id: caps
          visible: !!readout.cell
          anchors.right: parent.right
          anchors.verticalCenter: parent.verticalCenter
          spacing: Style.space(4)

          Repeater {
            model: readout.cell ? readout.cell.caps : []

            Row {
              id: capItem
              required property var modelData
              required property int index
              spacing: Style.space(4)

              PanelText {
                visible: capItem.index > 0
                anchors.verticalCenter: parent.verticalCenter
                tokens: root.tokens
                text: "+"
                color: root.tokens.secondary
              }

              Rectangle {
                readonly property bool word: capItem.modelData === "one-shot modifier"
                width: capText.implicitWidth + (word ? 0 : Style.space(10))
                height: capText.implicitHeight + Style.space(2)
                radius: Style.cornerRadius > 0 ? Style.space(3) : 0
                color: "transparent"
                border.width: word ? 0 : Style.normalBorderWidth
                border.color: Util.alpha(root.tokens.foreground, 0.4)

                PanelText {
                  id: capText
                  anchors.centerIn: parent
                  tokens: root.tokens
                  text: capItem.modelData
                  color: parent.word ? root.tokens.secondary : root.tokens.foreground
                  font.pixelSize: Style.font.bodySmall
                  font.bold: !parent.word
                }
              }
            }
          }
        }
      }

      PanelText {
        visible: !readout.cell
        width: parent.width
        tokens: root.tokens
        text: root.ok ? "Click a coloured key to open the layer it holds · saved " + root.view.saved
          + " · " + root.view.legends + " legends" : ""
        elide: Text.ElideRight
        color: root.tokens.dim
      }

      // The same position on every other layer that defines it.
      Item {
        visible: !!readout.cell
        width: parent.width
        height: every.implicitHeight
        clip: true

        Row {
          id: every
          spacing: 0

          Repeater {
            model: readout.cell ? readout.cell.every : []

            Row {
              id: other
              required property var modelData
              required property int index
              spacing: Style.space(4)

              PanelText {
                visible: other.index > 0
                tokens: root.tokens
                text: " · "
                color: root.tokens.dim
              }

              PanelText {
                tokens: root.tokens
                text: other.modelData.name
                color: root.tokens.hue(other.modelData.hue)
                font.bold: true
              }

              PanelText {
                tokens: root.tokens
                text: other.modelData.label
                color: root.tokens.secondary
              }
            }
          }
        }
      }
    }
  }
}
