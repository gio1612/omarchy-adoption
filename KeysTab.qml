import QtQuick
import qs.Commons
import qs.Ui

import "StatsFormat.js" as Fmt

// Key usage, the input for the Corne layout: a keyboard selector and a
// modifier filter, the heatmap board, the top ten keys, and the presses by
// keyboard. The modifier filter reshapes the last answer; the keyboard is
// a new request, made by the panel.
Column {
  id: root

  required property Tokens tokens
  property var view: null
  property var headline: ({ strong: "", rest: "" })
  property var deviceOptions: []
  property string device: ""
  property string filter: "all"
  property var split: ({ segments: [], rows: [] })

  signal filterSelected(string value)
  signal deviceSelected(string value)

  readonly property var topKeys: view ? view.top : []
  readonly property var splitColors: [tokens.signal, tokens.foreground, tokens.neutral]

  spacing: Style.space(10)

  Item {
    width: parent.width
    height: Math.max(deviceDropdown.height, filterButtons.implicitHeight)

    Dropdown {
      id: deviceDropdown
      width: Style.space(214)
      anchors.verticalCenter: parent.verticalCenter
      showLabel: false
      options: root.deviceOptions
      value: root.device
      fontFamily: root.tokens.fontFamily
      onChanged: function(value) { root.deviceSelected(value) }
    }

    ButtonGroup {
      id: filterButtons
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      spacing: Style.spacing.sm
      options: Fmt.KEY_FILTERS
      value: root.filter
      foreground: root.tokens.foreground
      fontFamily: root.tokens.fontFamily
      fontSize: Style.font.caption
      focusable: false
      onChanged: function(value) { root.filterSelected(value) }
    }
  }

  Item {
    width: parent.width
    height: Math.max(headlineRow.implicitHeight, ramp.implicitHeight)

    Row {
      id: headlineRow
      width: parent.width - ramp.width - Style.space(12)
      visible: board.hoverText === ""

      PanelText {
        tokens: root.tokens
        text: root.headline.strong
        font.pixelSize: Style.font.body
        font.bold: true
      }

      PanelText {
        width: Math.min(implicitWidth, headlineRow.width)
        tokens: root.tokens
        text: root.headline.rest
        elide: Text.ElideRight
        color: root.tokens.secondary
        font.pixelSize: Style.font.body
      }
    }

    PanelText {
      width: headlineRow.width
      visible: board.hoverText !== ""
      anchors.verticalCenter: parent.verticalCenter
      tokens: root.tokens
      text: board.hoverText
      elide: Text.ElideRight
      font.pixelSize: Style.font.body
    }

    Row {
      id: ramp
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      spacing: Style.space(3)

      PanelText {
        tokens: root.tokens
        text: "fewer "
        color: root.tokens.secondary
      }

      Repeater {
        model: 5

        Rectangle {
          required property int index
          anchors.verticalCenter: parent.verticalCenter
          width: Style.space(10)
          height: width
          radius: Style.cornerRadius > 0 ? Style.space(2) : 0
          color: board.levelColor(index + 1)
        }
      }

      PanelText {
        tokens: root.tokens
        text: " more · " + (root.view ? root.view.layoutName : "")
        color: root.tokens.secondary
      }
    }
  }

  KeyHeatmap {
    id: board
    width: parent.width
    tokens: root.tokens
    view: root.view
  }

  Row {
    width: parent.width
    spacing: Style.space(20)
    visible: root.topKeys.length > 0

    Column {
      id: topColumn
      width: parent.width - (byKeyboard.visible ? byKeyboard.width + parent.spacing : 0)
      spacing: Style.space(6)

      PanelText {
        tokens: root.tokens
        text: "TOP KEYS"
        color: root.tokens.dim
        font.letterSpacing: Style.space(1)
      }

      // Two columns of five, top to bottom.
      Grid {
        id: topGrid
        width: parent.width
        columns: 2
        columnSpacing: Style.space(16)
        rowSpacing: Style.space(4)
        flow: Grid.TopToBottom
        rows: Math.ceil(root.topKeys.length / 2)

        Repeater {
          model: root.topKeys

          Item {
            id: topKey
            required property var modelData
            required property int index
            width: (topGrid.width - topGrid.columnSpacing) / 2
            height: rank.implicitHeight

            PanelText {
              id: rank
              width: Style.space(18)
              tokens: root.tokens
              text: String(topKey.index + 1)
              horizontalAlignment: Text.AlignRight
              color: root.tokens.secondary
            }

            PanelText {
              x: Style.space(26)
              width: Style.space(70)
              tokens: root.tokens
              text: topKey.modelData.label
              elide: Text.ElideRight
            }

            Rectangle {
              id: track
              x: Style.space(100)
              anchors.verticalCenter: parent.verticalCenter
              width: parent.width - x - share.width - Style.space(10)
              height: Style.space(6)
              radius: height / 2
              color: Util.alpha(root.tokens.neutral, 0.3)

              Rectangle {
                width: Math.max(Style.space(2), parent.width * topKey.modelData.frac)
                height: parent.height
                radius: height / 2
                color: root.tokens.signal
              }
            }

            PanelText {
              id: share
              anchors.right: parent.right
              width: Style.space(36)
              horizontalAlignment: Text.AlignRight
              tokens: root.tokens
              text: topKey.modelData.share
              color: root.tokens.secondary
            }
          }
        }
      }
    }

    Column {
      id: byKeyboard
      width: Style.space(200)
      visible: root.device === "" && root.split.rows.length > 0
      spacing: Style.space(6)

      PanelText {
        tokens: root.tokens
        text: "BY KEYBOARD"
        color: root.tokens.dim
        font.letterSpacing: Style.space(1)
      }

      Row {
        id: splitBar
        width: parent.width
        height: Style.space(10)
        spacing: Style.space(1)

        Repeater {
          model: root.split.segments

          Rectangle {
            required property var modelData
            width: Math.max(Style.space(2), (splitBar.width - splitBar.spacing * (root.split.segments.length - 1))
                                             * modelData.frac)
            height: splitBar.height
            radius: Style.space(2)
            color: root.splitColors[modelData.tone]
          }
        }
      }

      Repeater {
        model: root.split.rows

        Item {
          id: deviceRow
          required property var modelData
          width: byKeyboard.width
          height: deviceName.implicitHeight

          Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            width: Style.space(8)
            height: width
            radius: Style.space(2)
            color: root.splitColors[deviceRow.modelData.tone]
          }

          PanelText {
            id: deviceName
            x: Style.space(14)
            width: parent.width - x - deviceShare.implicitWidth - Style.space(8)
            tokens: root.tokens
            text: deviceRow.modelData.label
            elide: Text.ElideRight
          }

          PanelText {
            id: deviceShare
            anchors.right: parent.right
            tokens: root.tokens
            text: deviceRow.modelData.share
            color: root.tokens.secondary
          }
        }
      }
    }
  }
}
