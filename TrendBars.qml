import QtQuick
import qs.Commons
import qs.Commons as Commons

// Per-day keyboard share, one bar per day, with a line at 50%.
//
// `bars` is [{day, absent, frac}] from StatsFormat.trendBars. An absent day
// predates the navigation series and draws nothing. A null frac is a day
// with no attributed switches: a short flat tick, so "no data" never reads
// as "0% keyboard".
Column {
  id: root

  property var bars: []
  property string title: ""
  property string oldestLabel: ""
  property string newestLabel: "today"
  property color foreground: Commons.Color.foreground
  property string fontFamily: Style.font.family
  property int barHeight: Style.space(36)
  property bool animated: true

  spacing: Style.spacing.sm
  visible: !!bars && bars.length > 0

  Text {
    width: parent.width
    textFormat: Text.PlainText
    text: root.title
    elide: Text.ElideRight
    color: Qt.darker(root.foreground, 1.3)
    font.family: root.fontFamily
    font.pixelSize: Style.font.caption
  }

  Item {
    width: parent.width
    height: root.barHeight

    Row {
      id: barRow
      anchors.fill: parent
      spacing: Style.spacing.sm

      readonly property int slotWidth: {
        var count = root.bars ? root.bars.length : 0
        if (count <= 0) return 0
        return Math.max(Style.space(4), Math.floor((width - spacing * (count - 1)) / count))
      }

      Repeater {
        model: root.bars

        Rectangle {
          id: slot
          required property var modelData

          readonly property bool hasShare: modelData.frac !== null && modelData.frac !== undefined

          width: barRow.slotWidth
          height: barRow.height
          radius: Style.space(2)
          color: modelData.absent ? "transparent" : Style.normalFill
          clip: true

          Rectangle {
            visible: !slot.modelData.absent && !slot.hasShare
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: Style.space(2)
            width: parent.width - Style.space(4)
            height: Style.space(2)
            radius: height / 2
            color: Util.alpha(root.foreground, 0.3)
          }

          Rectangle {
            visible: slot.hasShare
            anchors.fill: parent
            color: Util.alpha(root.foreground, 0.1)
          }

          Rectangle {
            visible: slot.hasShare
            anchors.bottom: parent.bottom
            width: parent.width
            height: slot.height * (slot.modelData.frac || 0)
            color: Commons.Color.accent
            Behavior on height {
              enabled: root.animated
              NumberAnimation { duration: Style.duration(150); easing.type: Easing.OutCubic }
            }
          }
        }
      }
    }

    // 50% guide, drawn over the bars.
    Rectangle {
      width: parent.width
      height: Math.max(1, Style.space(1))
      y: Math.round(parent.height / 2 - height / 2)
      color: Util.alpha(root.foreground, 0.55)
    }
  }

  Item {
    width: parent.width
    height: oldest.implicitHeight

    Text {
      id: oldest
      anchors.left: parent.left
      textFormat: Text.PlainText
      text: root.oldestLabel
      color: Qt.darker(root.foreground, 1.5)
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
    }

    Text {
      anchors.horizontalCenter: parent.horizontalCenter
      textFormat: Text.PlainText
      text: "line = 50% keyboard"
      color: Qt.darker(root.foreground, 1.5)
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
    }

    Text {
      anchors.right: parent.right
      textFormat: Text.PlainText
      text: root.newestLabel
      color: Qt.darker(root.foreground, 1.5)
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
    }
  }
}
